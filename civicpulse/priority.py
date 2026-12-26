"""Explainable, rule-based complaint priority scoring engine (0–100 scale).

This module implements deterministic academic decision-support scoring — NOT a
trained machine-learning model. Every active complaint receives transparent
factor contributions totaling at most 100 points:

1. Complaint age        (max 25 pts)
2. Overdue duration     (max 25 pts)
3. Category urgency     (max 25 pts)
4. Negative feedback    (max 10 pts — 0 when no feedback exists)
5. Similar complaints   (max 15 pts — other active complaints in same ward &
                         category within the recent 30-day window)

Priority bands:
- 0–29:  Low
- 30–59: Medium
- 60–79: High
- 80–100: Critical
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd

from civicpulse.config import (
    ACTIVE_STATUSES,
    CATEGORY_URGENCY_SCORES,
    DEFAULT_CATEGORY_URGENCY,
    PRIORITY_WEIGHTS,
    RESOLUTION_TARGET_DAYS,
    SIMILAR_COMPLAINT_WINDOW_DAYS,
)
from civicpulse.utils import now_local


def get_priority_band(score: float) -> str:
    """Map a 0–100 priority score to its categorical band."""
    if score >= 80:
        return "Critical"
    if score >= 60:
        return "High"
    if score >= 30:
        return "Medium"
    return "Low"


def _age_points(age_days: float) -> int:
    """Award 0–25 points based on total unresolved complaint age."""
    if age_days >= 30:
        return 25
    if age_days >= 14:
        return 20
    if age_days >= 7:
        return 14
    if age_days >= 3:
        return 8
    if age_days >= 1:
        return 4
    return 1


def _overdue_points(days_overdue: float) -> int:
    """Award 0–25 points based on how far a complaint exceeds the target SLA."""
    if days_overdue <= 0:
        return 0
    if days_overdue >= 21:
        return 25
    if days_overdue >= 14:
        return 20
    if days_overdue >= 7:
        return 15
    if days_overdue >= 3:
        return 10
    return 5


def _similar_points(similar_count: int) -> int:
    """Award 0–15 points for recurring active complaints in the same ward & category."""
    if similar_count >= 5:
        return 15
    if similar_count >= 3:
        return 12
    if similar_count == 2:
        return 8
    if similar_count == 1:
        return 4
    return 0


def score_active_complaints(
    df: pd.DataFrame,
    *,
    reference_date: datetime | None = None,
    resolution_target_days: int = RESOLUTION_TARGET_DAYS,
    similar_window_days: int = SIMILAR_COMPLAINT_WINDOW_DAYS,
) -> pd.DataFrame:
    """Score every active (Open / In Progress) complaint on a 0–100 scale.

    Resolved and Closed complaints are strictly excluded from the active queue.
    Returns a DataFrame sorted descending by ``priority_score``.
    """
    columns = [
        "complaint_reference",
        "department",
        "ward",
        "category",
        "status",
        "age_days",
        "days_overdue",
        "age_score",
        "overdue_score",
        "urgency_score",
        "feedback_score",
        "similar_score",
        "similar_count",
        "priority_score",
        "priority_band",
        "reasons",
    ]
    if df.empty:
        return pd.DataFrame(columns=columns)

    ref_ts = pd.Timestamp(reference_date or now_local())
    window_start = ref_ts - timedelta(days=similar_window_days)

    active = df[df["status"].isin(ACTIVE_STATUSES)].copy()
    if active.empty:
        return pd.DataFrame(columns=columns)

    active["submitted_at"] = pd.to_datetime(active["submitted_at"], errors="coerce")
    active = active.dropna(subset=["submitted_at"]).reset_index(drop=True)
    if active.empty:
        return pd.DataFrame(columns=columns)

    # Pre-count active complaints by (ward, category) within the recent window.
    # For each complaint itself, we subtract 1 if it falls inside the same window.
    recent_mask = active["submitted_at"] >= window_start
    recent_counts: dict[tuple[str, str], int] = (
        active.loc[recent_mask].groupby(["ward", "category"]).size().to_dict()
    )

    rows = []
    for idx in range(len(active)):
        row = active.iloc[idx]
        age_days = max(0.0, (ref_ts - row["submitted_at"]).total_seconds() / 86400.0)
        days_overdue = max(0.0, age_days - resolution_target_days)

        age_pts = min(PRIORITY_WEIGHTS["age"], _age_points(age_days))
        overdue_pts = min(PRIORITY_WEIGHTS["overdue"], _overdue_points(days_overdue))
        urgency_pts = min(
            PRIORITY_WEIGHTS["urgency"],
            int(CATEGORY_URGENCY_SCORES.get(str(row["category"]), DEFAULT_CATEGORY_URGENCY)),
        )

        # Negative feedback check (0 points when feedback is absent)
        sentiment_label = str(row.get("sentiment_label") or "").strip()
        sentiment_polarity = row.get("sentiment_polarity")
        if sentiment_label == "Negative":
            feedback_pts = PRIORITY_WEIGHTS["negative_feedback"]
        elif sentiment_label == "Neutral" and sentiment_polarity is not None and pd.notna(sentiment_polarity):
            feedback_pts = 0
        else:
            feedback_pts = 0

        # Similar active complaints in same ward & category (excluding self)
        key = (str(row["ward"]), str(row["category"]))
        total_in_group = int(recent_counts.get(key, 0))
        is_self_in_window = bool(row["submitted_at"] >= window_start)
        similar_count = max(0, total_in_group - (1 if is_self_in_window else 0))
        similar_pts = min(PRIORITY_WEIGHTS["similar_complaints"], _similar_points(similar_count))

        total_score = int(min(100, age_pts + overdue_pts + urgency_pts + feedback_pts + similar_pts))
        band = get_priority_band(total_score)

        # Build concise human-readable explanations
        reasons: list[str] = []
        if age_days >= 14:
            reasons.append(f"Long pending duration ({age_days:.1f} days)")
        elif age_days >= 7:
            reasons.append(f"Pending for {age_days:.1f} days")

        if days_overdue > 0:
            reasons.append(f"Resolution target exceeded by {days_overdue:.1f} days")

        if urgency_pts >= 20:
            reasons.append(f"High-urgency category ({row['category']})")
        elif urgency_pts >= 15:
            reasons.append(f"Medium-high urgency category ({row['category']})")

        if feedback_pts > 0:
            reasons.append("Negative citizen feedback recorded")

        if similar_count >= 2:
            reasons.append(f"{similar_count} similar active complaints in {row['ward']} ({similar_window_days}d)")
        elif similar_count == 1:
            reasons.append(f"1 similar active complaint in {row['ward']} ({similar_window_days}d)")

        if not reasons:
            reasons.append("Recently submitted standard-urgency complaint")

        rows.append(
            {
                "complaint_reference": row["complaint_reference"],
                "department": row["department"],
                "ward": row["ward"],
                "category": row["category"],
                "status": row["status"],
                "age_days": round(age_days, 1),
                "days_overdue": round(days_overdue, 1),
                "age_score": age_pts,
                "overdue_score": overdue_pts,
                "urgency_score": urgency_pts,
                "feedback_score": feedback_pts,
                "similar_score": similar_pts,
                "similar_count": similar_count,
                "priority_score": total_score,
                "priority_band": band,
                "reasons": "; ".join(reasons),
            }
        )

    return (
        pd.DataFrame(rows, columns=columns)
        .sort_values(["priority_score", "days_overdue", "age_days"], ascending=[False, False, False])
        .reset_index(drop=True)
    )
