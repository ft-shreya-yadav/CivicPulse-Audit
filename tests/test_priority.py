"""Rule-based priority scoring engine tests."""

from __future__ import annotations

from datetime import datetime

from civicpulse.priority import get_priority_band, score_active_complaints


def test_priority_bands():
    assert get_priority_band(15) == "Low"
    assert get_priority_band(45) == "Medium"
    assert get_priority_band(65) == "High"
    assert get_priority_band(85) == "Critical"


def test_priority_scoring_bounds_factors_and_excludes_resolved(sample_complaints_df):
    ref_date = datetime(2026, 6, 15, 12, 0, 0)
    scored = score_active_complaints(
        sample_complaints_df, reference_date=ref_date, resolution_target_days=7
    )

    # Strictly active complaints only (CP-000008, CP-000009, CP-000010)
    assert len(scored) == 3
    assert set(scored["complaint_reference"]) == {"CP-000008", "CP-000009", "CP-000010"}

    # Bounds and factor caps
    assert (scored["priority_score"].between(0, 100)).all()
    assert (scored["age_score"].between(0, 25)).all()
    assert (scored["overdue_score"].between(0, 25)).all()
    assert (scored["urgency_score"].between(0, 25)).all()
    assert (scored["feedback_score"].between(0, 10)).all()
    assert (scored["similar_score"].between(0, 15)).all()

    # CP-000008 has high age, overdue, Sewage Overflow urgency, negative feedback, and 1 similar complaint
    top = scored.iloc[0]
    assert top["complaint_reference"] == "CP-000008"
    assert top["priority_band"] in {"High", "Critical"}
    assert top["feedback_score"] == 10
    assert top["similar_count"] == 1

    # Fresh low-urgency park complaint scores lowest
    lowest = scored.iloc[-1]
    assert lowest["complaint_reference"] == "CP-000010"
    assert lowest["priority_band"] == "Low"
    assert lowest["feedback_score"] == 0
