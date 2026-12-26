"""Data profiling and Data Quality Score tests."""

from __future__ import annotations

import pandas as pd

from civicpulse.profiling import profile_dataset


def test_profile_clean_dataset_scores_high(sample_complaints_df):
    profile = profile_dataset(sample_complaints_df)
    assert profile["total_records"] == len(sample_complaints_df)
    assert 90.0 <= profile["quality_score"] <= 100.0
    assert profile["duplicate_count"] == 0
    assert profile["invalid_date_count"] == 0


def test_profile_detects_missing_duplicates_and_invalid_dates():
    df = pd.DataFrame(
        [
            {
                "complaint_reference": "CP-001",
                "department": "Water Supply",
                "category": "Water Leakage",
                "ward": "Ward 01",
                "description": "Pipe leak",
                "submitted_at": "2026-01-01",
                "resolved_at": "",
                "status": "Open",
            },
            {
                "complaint_reference": "CP-001",  # duplicate!
                "department": "Unknown",
                "category": "",
                "ward": "Ward 02",
                "description": "",
                "submitted_at": "bad-date",
                "resolved_at": "",
                "status": "Invalid",
            },
        ]
    )
    profile = profile_dataset(df)
    assert profile["duplicate_count"] == 1
    assert profile["invalid_date_count"] == 1
    assert 0.0 <= profile["quality_score"] < 80.0
    assert (profile["missing_by_column"]["missing_count"] > 0).any()


def test_profile_empty_dataset_handled():
    profile = profile_dataset(pd.DataFrame())
    assert profile["total_records"] == 0
    assert profile["quality_score"] == 0.0
