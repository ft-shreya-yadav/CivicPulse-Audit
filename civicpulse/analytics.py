"""Statistical audit and performance analytics engine using Pandas and NumPy.

All calculations are derived strictly from stored database records — never
hardcoded. Active complaints never receive a zero resolution time; their age
is calculated separately against ``reference_date``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

from civicpulse.config import (
    ACTIVE_STATUSES,
    IQR_MULTIPLIER,
    RESOLUTION_TARGET_DAYS,
    RESOLVED_STATUSES,
    ROLLING_WINDOW_MONTHS,
    SPIKE_MIN_COUNT,
    SPIKE_MULTIPLIER,
    ZSCORE_THRESHOLD,
)
from civicpulse.utils import now_local, safe_round


def enrich_complaints_dataframe(
    df: pd.DataFrame,
    *,
    reference_date: datetime | None = None,
    resolution_target_days: int = RESOLUTION_TARGET_DAYS,
) -> pd.DataFrame:
    """Add computed duration, age, overdue, and calendar columns to a complaints DF."""
    ref_ts = pd.Timestamp(reference_date or now_local())

    enriched = df.copy()
    if enriched.empty:
        for col in (
            "resolution_time_days",
            "age_days",
            "is_active",
            "is_resolved",
            "is_overdue",
            "days_overdue",
            "year",
            "month_period",
        ):
            enriched[col] = pd.Series(dtype="object")
        return enriched

    enriched["submitted_at"] = pd.to_datetime(enriched["submitted_at"], errors="coerce")
    enriched["resolved_at"] = pd.to_datetime(enriched["resolved_at"], errors="coerce")

    enriched["is_active"] = enriched["status"].isin(ACTIVE_STATUSES)
    enriched["is_resolved"] = enriched["status"].isin(RESOLVED_STATUSES)

    # Resolution time in days (strictly NaN for unresolved complaints!)
    res_delta = (enriched["resolved_at"] - enriched["submitted_at"]).dt.total_seconds() / 86400.0
    enriched["resolution_time_days"] = np.where(
        enriched["is_resolved"] & enriched["resolved_at"].notna() & (res_delta >= 0),
        res_delta,
        np.nan,
    )

    # Age in days: current duration for active complaints; resolution time for resolved ones
    active_age = ((ref_ts - enriched["submitted_at"]).dt.total_seconds() / 86400.0).clip(lower=0.0)
    enriched["age_days"] = np.where(
        enriched["is_active"],
        active_age,
        enriched["resolution_time_days"],
    )

    # Overdue flags apply ONLY to active complaints exceeding the target
    enriched["is_overdue"] = enriched["is_active"] & (enriched["age_days"] > resolution_target_days)
    enriched["days_overdue"] = np.where(
        enriched["is_overdue"],
        (enriched["age_days"] - resolution_target_days).clip(lower=0.0),
        0.0,
    )

    enriched["year"] = enriched["submitted_at"].dt.year
    enriched["month_period"] = enriched["submitted_at"].dt.to_period("M").astype(str)
    return enriched


def compute_kpis(
    df: pd.DataFrame,
    *,
    reference_date: datetime | None = None,
    resolution_target_days: int = RESOLUTION_TARGET_DAYS,
) -> dict[str, Any]:
    """Compute core dashboard KPI metrics and resolution performance statistics."""
    enriched = enrich_complaints_dataframe(
        df, reference_date=reference_date, resolution_target_days=resolution_target_days
    )
    total = int(len(enriched))
    if total == 0:
        return {
            "total_complaints": 0,
            "active_complaints": 0,
            "resolved_complaints": 0,
            "resolution_rate": 0.0,
            "avg_resolution_days": None,
            "median_resolution_days": None,
            "min_resolution_days": None,
            "max_resolution_days": None,
            "overdue_complaints": 0,
            "avg_unresolved_age_days": None,
            "resolution_target_days": int(resolution_target_days),
        }

    active = int(enriched["is_active"].sum())
    resolved = int(enriched["is_resolved"].sum())
    overdue = int(enriched["is_overdue"].sum())
    resolution_rate = round((resolved / total) * 100.0, 1) if total > 0 else 0.0

    res_times = pd.to_numeric(enriched["resolution_time_days"], errors="coerce").dropna()
    active_ages = pd.to_numeric(
        enriched.loc[enriched["is_active"], "age_days"], errors="coerce"
    ).dropna()

    return {
        "total_complaints": total,
        "active_complaints": active,
        "resolved_complaints": resolved,
        "resolution_rate": resolution_rate,
        "avg_resolution_days": safe_round(res_times.mean(), 2) if not res_times.empty else None,
        "median_resolution_days": safe_round(res_times.median(), 2) if not res_times.empty else None,
        "min_resolution_days": safe_round(res_times.min(), 2) if not res_times.empty else None,
        "max_resolution_days": safe_round(res_times.max(), 2) if not res_times.empty else None,
        "overdue_complaints": overdue,
        "avg_unresolved_age_days": safe_round(active_ages.mean(), 2)
        if not active_ages.empty
        else None,
        "resolution_target_days": int(resolution_target_days),
    }


def compute_volume_breakdowns(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Compute complaint volume summaries by department, category, ward, status, month, and year."""
    if df.empty:
        return {
            "by_department": pd.DataFrame(columns=["department", "count"]),
            "by_category": pd.DataFrame(columns=["category", "count"]),
            "by_ward": pd.DataFrame(columns=["ward", "count"]),
            "by_status": pd.DataFrame(columns=["status", "count"]),
            "monthly_trend": pd.DataFrame(columns=["month", "count"]),
            "yearly_trend": pd.DataFrame(columns=["year", "count"]),
        }

    work = df.copy()
    work["submitted_at"] = pd.to_datetime(work["submitted_at"], errors="coerce")
    work = work.dropna(subset=["submitted_at"])

    by_dept = (
        work.groupby("department", as_index=False)
        .size()
        .rename(columns={"size": "count"})
        .sort_values("count", ascending=False)
        .reset_index(drop=True)
    )
    by_cat = (
        work.groupby("category", as_index=False)
        .size()
        .rename(columns={"size": "count"})
        .sort_values("count", ascending=False)
        .reset_index(drop=True)
    )
    by_ward = (
        work.groupby("ward", as_index=False)
        .size()
        .rename(columns={"size": "count"})
        .sort_values("count", ascending=False)
        .reset_index(drop=True)
    )
    by_status = (
        work.groupby("status", as_index=False)
        .size()
        .rename(columns={"size": "count"})
        .sort_values("count", ascending=False)
        .reset_index(drop=True)
    )

    if work.empty:
        monthly = pd.DataFrame(columns=["month", "count"])
        yearly = pd.DataFrame(columns=["year", "count"])
    else:
        min_period = work["submitted_at"].min().to_period("M")
        max_period = work["submitted_at"].max().to_period("M")
        all_months = pd.period_range(min_period, max_period, freq="M")
        month_counts = (
            work["submitted_at"].dt.to_period("M").value_counts().reindex(all_months, fill_value=0)
        )
        monthly = pd.DataFrame(
            {"month": month_counts.index.astype(str), "count": month_counts.values.astype(int)}
        )

        yearly = (
            work.assign(year=work["submitted_at"].dt.year)
            .groupby("year", as_index=False)
            .size()
            .rename(columns={"size": "count"})
            .sort_values("year")
            .reset_index(drop=True)
        )

    return {
        "by_department": by_dept,
        "by_category": by_cat,
        "by_ward": by_ward,
        "by_status": by_status,
        "monthly_trend": monthly,
        "yearly_trend": yearly,
    }


def detect_iqr_outliers(
    df: pd.DataFrame,
    *,
    multiplier: float = IQR_MULTIPLIER,
    reference_date: datetime | None = None,
) -> dict[str, Any]:
    """Identify unusually long resolution times using the Interquartile Range (IQR) method.

    Rule for edge cases:
    - Requires at least 4 resolved complaints to compute stable quartiles.
    - If ``IQR == 0`` (all middle 50% share identical times), falls back cleanly
      with ``note`` explaining why no upper outlier threshold separates them.
    """
    enriched = enrich_complaints_dataframe(df, reference_date=reference_date)
    resolved = enriched.dropna(subset=["resolution_time_days"]).copy()
    resolved["resolution_time_days"] = pd.to_numeric(resolved["resolution_time_days"], errors="coerce")
    resolved = resolved.dropna(subset=["resolution_time_days"])

    empty_cols = [
        "complaint_reference",
        "department",
        "category",
        "ward",
        "status",
        "submitted_at",
        "resolved_at",
        "resolution_time_days",
    ]
    if len(resolved) < 4:
        return {
            "sufficient_data": False,
            "resolved_count": int(len(resolved)),
            "q1": None,
            "q3": None,
            "iqr": None,
            "upper_threshold": None,
            "multiplier": float(multiplier),
            "outlier_count": 0,
            "outliers": pd.DataFrame(columns=empty_cols),
            "note": "At least 4 resolved complaints are required for IQR outlier detection.",
        }

    values = resolved["resolution_time_days"].to_numpy(dtype=float)
    q1 = float(np.percentile(values, 25))
    q3 = float(np.percentile(values, 75))
    iqr = q3 - q1
    upper_threshold = q3 + multiplier * iqr

    if iqr == 0:
        outliers_df = resolved[resolved["resolution_time_days"] > q3].copy()
        note = (
            "IQR is 0 (the middle 50% of resolved complaints share the same resolution time). "
            "Threshold equals Q3; records strictly above Q3 are flagged."
        )
    else:
        outliers_df = resolved[resolved["resolution_time_days"] > upper_threshold].copy()
        note = (
            f"Upper threshold calculated as Q3 + ({multiplier} × IQR) = {upper_threshold:.2f} days."
        )

    outliers_df["resolution_time_days"] = outliers_df["resolution_time_days"].round(2)
    outliers_df = (
        outliers_df[empty_cols]
        .sort_values("resolution_time_days", ascending=False)
        .reset_index(drop=True)
    )

    return {
        "sufficient_data": True,
        "resolved_count": int(len(resolved)),
        "q1": round(q1, 2),
        "q3": round(q3, 2),
        "iqr": round(iqr, 2),
        "upper_threshold": round(upper_threshold, 2),
        "multiplier": float(multiplier),
        "outlier_count": int(len(outliers_df)),
        "outliers": outliers_df,
        "note": note,
    }


def detect_zscore_outliers(
    df: pd.DataFrame,
    *,
    threshold: float = ZSCORE_THRESHOLD,
    reference_date: datetime | None = None,
) -> dict[str, Any]:
    """Identify unusually long resolution times using Z-score analysis.

    Formula: ``Z = (x - mean) / std`` (sample standard deviation, ``ddof=1``).
    Only positive outliers (``Z > threshold``) are flagged as unusually slow.
    Handles empty datasets, < 3 observations, and zero variance cleanly.
    """
    enriched = enrich_complaints_dataframe(df, reference_date=reference_date)
    resolved = enriched.dropna(subset=["resolution_time_days"]).copy()
    resolved["resolution_time_days"] = pd.to_numeric(resolved["resolution_time_days"], errors="coerce")
    resolved = resolved.dropna(subset=["resolution_time_days"])

    empty_cols = [
        "complaint_reference",
        "department",
        "category",
        "ward",
        "status",
        "resolution_time_days",
        "z_score",
    ]
    if len(resolved) < 3:
        return {
            "sufficient_data": False,
            "resolved_count": int(len(resolved)),
            "mean": None,
            "std": None,
            "threshold": float(threshold),
            "outlier_count": 0,
            "outliers": pd.DataFrame(columns=empty_cols),
            "note": "At least 3 resolved complaints are required for Z-score outlier detection.",
        }

    values = resolved["resolution_time_days"].to_numpy(dtype=float)
    mean_val = float(np.mean(values))
    std_val = float(np.std(values, ddof=1))

    if std_val == 0.0 or np.isclose(std_val, 0.0):
        return {
            "sufficient_data": False,
            "resolved_count": int(len(resolved)),
            "mean": round(mean_val, 2),
            "std": 0.0,
            "threshold": float(threshold),
            "outlier_count": 0,
            "outliers": pd.DataFrame(columns=empty_cols),
            "note": "Standard deviation is zero (all resolution times are identical); Z-score cannot be divided by zero.",
        }

    resolved["z_score"] = (resolved["resolution_time_days"] - mean_val) / std_val
    outliers_df = resolved[resolved["z_score"] > threshold].copy()
    outliers_df["resolution_time_days"] = outliers_df["resolution_time_days"].round(2)
    outliers_df["z_score"] = outliers_df["z_score"].round(2)
    outliers_df = (
        outliers_df[empty_cols].sort_values("z_score", ascending=False).reset_index(drop=True)
    )

    return {
        "sufficient_data": True,
        "resolved_count": int(len(resolved)),
        "mean": round(mean_val, 2),
        "std": round(std_val, 2),
        "threshold": float(threshold),
        "outlier_count": int(len(outliers_df)),
        "outliers": outliers_df,
        "note": f"Complaints with Z-score > {threshold:.1f} (above {mean_val + threshold * std_val:.2f} days) are flagged.",
    }


def detect_monthly_spikes(
    df: pd.DataFrame,
    *,
    window_months: int = ROLLING_WINDOW_MONTHS,
    spike_multiplier: float = SPIKE_MULTIPLIER,
    min_count: int = SPIKE_MIN_COUNT,
) -> pd.DataFrame:
    """Detect department-level monthly complaint spikes vs. prior rolling average.

    The baseline strictly excludes the current month (``shift(1).rolling(window)``)
    and fills missing calendar months with zero so quiet months are represented
    accurately.
    """
    columns = [
        "department",
        "month",
        "actual_count",
        "historical_baseline",
        "pct_change",
        "spike_flag",
        "status_note",
    ]
    if df.empty or "department" not in df.columns or "submitted_at" not in df.columns:
        return pd.DataFrame(columns=columns)

    work = df.copy()
    work["submitted_at"] = pd.to_datetime(work["submitted_at"], errors="coerce")
    work = work.dropna(subset=["submitted_at"])
    if work.empty:
        return pd.DataFrame(columns=columns)

    work["month_period"] = work["submitted_at"].dt.to_period("M")
    min_p = work["month_period"].min()
    max_p = work["month_period"].max()
    all_months = pd.period_range(min_p, max_p, freq="M")

    departments = sorted(work["department"].dropna().unique().tolist())
    grouped = work.groupby(["department", "month_period"]).size()

    rows: list[dict[str, Any]] = []
    for dept in departments:
        counts = pd.Series(
            [int(grouped.get((dept, m), 0)) for m in all_months],
            index=all_months,
            dtype=float,
        )
        # Strictly exclude the current month from its baseline via shift(1).
        baseline = counts.shift(1).rolling(window=window_months, min_periods=window_months).mean()

        for m in all_months:
            actual = int(counts.loc[m])
            base_val = baseline.loc[m]
            if pd.isna(base_val):
                rows.append(
                    {
                        "department": dept,
                        "month": str(m),
                        "actual_count": actual,
                        "historical_baseline": None,
                        "pct_change": None,
                        "spike_flag": False,
                        "status_note": f"Insufficient history (< {window_months} prior months)",
                    }
                )
            elif base_val <= 0:
                rows.append(
                    {
                        "department": dept,
                        "month": str(m),
                        "actual_count": actual,
                        "historical_baseline": 0.0,
                        "pct_change": None,
                        "spike_flag": False,
                        "status_note": "Zero baseline (no prior complaints)",
                    }
                )
            else:
                pct_change = round(((actual - base_val) / base_val) * 100.0, 1)
                is_spike = bool(actual > spike_multiplier * base_val and actual >= min_count)
                rows.append(
                    {
                        "department": dept,
                        "month": str(m),
                        "actual_count": actual,
                        "historical_baseline": round(float(base_val), 2),
                        "pct_change": pct_change,
                        "spike_flag": is_spike,
                        "status_note": "Spike detected" if is_spike else "Normal",
                    }
                )

    result = pd.DataFrame(rows, columns=columns)
    return result.sort_values(["month", "department"], ascending=[False, True]).reset_index(drop=True)


def compute_department_performance(
    df: pd.DataFrame,
    *,
    reference_date: datetime | None = None,
    resolution_target_days: int = RESOLUTION_TARGET_DAYS,
    iqr_multiplier: float = IQR_MULTIPLIER,
) -> pd.DataFrame:
    """Build a sortable department accountability comparison table."""
    columns = [
        "department",
        "total_complaints",
        "active_complaints",
        "resolved_complaints",
        "resolution_rate",
        "avg_resolution_days",
        "median_resolution_days",
        "overdue_complaints",
        "iqr_outlier_count",
    ]
    if df.empty:
        return pd.DataFrame(columns=columns)

    enriched = enrich_complaints_dataframe(
        df, reference_date=reference_date, resolution_target_days=resolution_target_days
    )
    iqr_info = detect_iqr_outliers(
        df, multiplier=iqr_multiplier, reference_date=reference_date
    )
    outlier_counts: dict[str, int] = {}
    if not iqr_info["outliers"].empty:
        outlier_counts = iqr_info["outliers"]["department"].value_counts().to_dict()

    rows: list[dict[str, Any]] = []
    for dept_name, group in enriched.groupby("department"):
        total = int(len(group))
        active = int(group["is_active"].sum())
        resolved = int(group["is_resolved"].sum())
        overdue = int(group["is_overdue"].sum())
        res_times = pd.to_numeric(group["resolution_time_days"], errors="coerce").dropna()

        rows.append(
            {
                "department": dept_name,
                "total_complaints": total,
                "active_complaints": active,
                "resolved_complaints": resolved,
                "resolution_rate": round((resolved / total) * 100.0, 1) if total else 0.0,
                "avg_resolution_days": safe_round(res_times.mean(), 2) if not res_times.empty else None,
                "median_resolution_days": safe_round(res_times.median(), 2)
                if not res_times.empty
                else None,
                "overdue_complaints": overdue,
                "iqr_outlier_count": int(outlier_counts.get(dept_name, 0)),
            }
        )

    return (
        pd.DataFrame(rows, columns=columns)
        .sort_values("total_complaints", ascending=False)
        .reset_index(drop=True)
    )


def get_overdue_complaints(
    df: pd.DataFrame,
    *,
    reference_date: datetime | None = None,
    resolution_target_days: int = RESOLUTION_TARGET_DAYS,
) -> pd.DataFrame:
    """Return active complaints whose age exceeds ``resolution_target_days``."""
    columns = [
        "complaint_reference",
        "department",
        "category",
        "ward",
        "submitted_at",
        "age_days",
        "target_days",
        "days_overdue",
        "status",
    ]
    if df.empty:
        return pd.DataFrame(columns=columns)

    enriched = enrich_complaints_dataframe(
        df, reference_date=reference_date, resolution_target_days=resolution_target_days
    )
    overdue = enriched[enriched["is_overdue"]].copy()
    if overdue.empty:
        return pd.DataFrame(columns=columns)

    overdue["age_days"] = overdue["age_days"].round(1)
    overdue["target_days"] = int(resolution_target_days)
    overdue["days_overdue"] = overdue["days_overdue"].round(1)

    return (
        overdue[columns]
        .sort_values("days_overdue", ascending=False)
        .reset_index(drop=True)
    )


def compute_statistical_tests(
    df: pd.DataFrame,
    *,
    min_group_size: int = 5,
    alpha: float = 0.05,
    reference_date: datetime | None = None,
) -> dict[str, Any]:
    """Compute SciPy distribution metrics and Kruskal–Wallis test on resolution times.

    Uses strictly valid, non-negative resolution times from Resolved/Closed
    complaints. Excludes departments with fewer than ``min_group_size`` valid
    observations and handles empty, insufficient, or identical data safely.
    """
    base_result: dict[str, Any] = {
        "sample_size": 0,
        "skewness": None,
        "kurtosis": None,
        "min_group_size": int(min_group_size),
        "included_departments": [],
        "excluded_departments": [],
        "sufficient_for_kruskal": False,
        "h_statistic": None,
        "p_value": None,
        "alpha": float(alpha),
        "significant": None,
        "note": "",
    }
    if df is None or df.empty:
        base_result["note"] = "No complaint data available for SciPy statistical testing."
        return base_result

    enriched = enrich_complaints_dataframe(df, reference_date=reference_date)
    resolved = enriched.dropna(subset=["resolution_time_days"]).copy()
    resolved["resolution_time_days"] = pd.to_numeric(
        resolved["resolution_time_days"], errors="coerce"
    )
    resolved = resolved.dropna(subset=["resolution_time_days"])
    resolved = resolved[resolved["resolution_time_days"] >= 0]

    n = int(len(resolved))
    base_result["sample_size"] = n
    if n == 0:
        base_result["note"] = "No valid resolved complaints are available for SciPy distribution analysis."
        return base_result

    values = resolved["resolution_time_days"].to_numpy(dtype=float)
    std_val = float(np.std(values, ddof=1)) if n > 1 else 0.0

    # Distribution shape (skip when variance is zero or sample is too tiny)
    if n >= 3 and std_val > 0.0:
        base_result["skewness"] = round(float(scipy_stats.skew(values, bias=False)), 3)
    if n >= 4 and std_val > 0.0:
        base_result["kurtosis"] = round(float(scipy_stats.kurtosis(values, bias=False)), 3)

    # Partition valid resolution times by department
    groups: list[np.ndarray] = []
    included: list[str] = []
    excluded: list[str] = []
    for dept_name, grp in resolved.groupby("department"):
        arr = grp["resolution_time_days"].to_numpy(dtype=float)
        if len(arr) >= min_group_size:
            groups.append(arr)
            included.append(str(dept_name))
        else:
            excluded.append(f"{dept_name} (n={len(arr)})")

    base_result["included_departments"] = included
    base_result["excluded_departments"] = excluded

    if len(groups) < 2:
        base_result["note"] = (
            f"At least 2 departments with >= {min_group_size} valid resolved complaints each "
            "are required to run the Kruskal–Wallis test."
        )
        return base_result

    combined = np.concatenate(groups)
    if np.allclose(combined, combined[0]):
        base_result["note"] = (
            "All resolution times across eligible departments are identical; "
            "Kruskal–Wallis test cannot be computed."
        )
        return base_result

    try:
        h_stat, p_val = scipy_stats.kruskal(*groups)
    except ValueError as exc:
        base_result["note"] = f"Kruskal–Wallis test could not be computed: {exc}"
        return base_result

    is_sig = bool(p_val < alpha)
    base_result["sufficient_for_kruskal"] = True
    base_result["h_statistic"] = round(float(h_stat), 4)
    base_result["p_value"] = float(p_val)
    base_result["significant"] = is_sig
    if is_sig:
        base_result["note"] = (
            f"Statistically significant difference detected (p < {alpha:.2f}). "
            "This indicates that resolution-time distributions differ somewhere among the "
            "included departments — it does NOT identify which specific departments differ "
            "(pairwise post-hoc tests would be needed)."
        )
    else:
        base_result["note"] = (
            f"No statistically significant difference detected among included departments (p >= {alpha:.2f})."
        )
    return base_result
