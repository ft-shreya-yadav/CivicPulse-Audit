"""Analytics, outlier detection, spike detection, and overdue audit tests."""

from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd

from civicpulse.analytics import (
    compute_department_performance,
    compute_kpis,
    detect_iqr_outliers,
    detect_monthly_spikes,
    detect_zscore_outliers,
    get_overdue_complaints,
)


def test_kpis_and_unresolved_excluded_from_resolution_avg(sample_complaints_df):
    ref_date = datetime(2026, 6, 15, 12, 0, 0)
    kpis = compute_kpis(sample_complaints_df, reference_date=ref_date, resolution_target_days=7)
    assert kpis["total_complaints"] == 10
    assert kpis["active_complaints"] == 3
    assert kpis["resolved_complaints"] == 7
    assert kpis["resolution_rate"] == 70.0
    assert kpis["overdue_complaints"] == 2  # 22d and 10d active; 1d is not overdue
    # Resolved times: 2, 3, 4, 5, 60, 5, 3 -> sum=82, mean=82/7=11.71
    assert abs(kpis["avg_resolution_days"] - 11.71) < 0.05


def test_iqr_and_zscore_detect_outlier(sample_complaints_df):
    ref_date = datetime(2026, 6, 15, 12, 0, 0)
    iqr = detect_iqr_outliers(sample_complaints_df, multiplier=1.5, reference_date=ref_date)
    assert iqr["sufficient_data"] is True
    assert iqr["outlier_count"] == 1
    assert iqr["outliers"].iloc[0]["complaint_reference"] == "CP-000005"

    zscore = detect_zscore_outliers(sample_complaints_df, threshold=2.0, reference_date=ref_date)
    assert zscore["sufficient_data"] is True
    assert zscore["outlier_count"] == 1
    assert zscore["outliers"].iloc[0]["complaint_reference"] == "CP-000005"


def test_zero_variance_zscore_and_empty_analytics():
    base = datetime(2026, 1, 1, 10, 0, 0)
    uniform_df = pd.DataFrame(
        [
            {
                "complaint_reference": f"CP-{i:06d}",
                "department": "Water Supply",
                "category": "Water Leakage",
                "ward": "Ward 01",
                "description": "Same time",
                "submitted_at": base,
                "resolved_at": base + timedelta(days=3),
                "status": "Resolved",
            }
            for i in range(1, 6)
        ]
    )
    z = detect_zscore_outliers(uniform_df)
    assert z["sufficient_data"] is False
    assert z["std"] == 0.0
    assert z["outlier_count"] == 0

    iqr = detect_iqr_outliers(uniform_df)
    assert iqr["iqr"] == 0.0
    assert iqr["outlier_count"] == 0

    empty = pd.DataFrame(
        columns=["complaint_reference", "department", "category", "ward", "submitted_at", "resolved_at", "status"]
    )
    assert compute_kpis(empty)["total_complaints"] == 0
    assert detect_monthly_spikes(empty).empty
    assert get_overdue_complaints(empty).empty


def test_monthly_spike_detection_excludes_current_month():
    rows = []
    # Jan-Mar: 4 complaints/month in Drainage; Apr: 12 complaints (3x baseline -> spike!)
    for month, count in [(1, 4), (2, 4), (3, 4), (4, 12)]:
        for j in range(count):
            rows.append(
                {
                    "complaint_reference": f"CP-{month}{j:03d}",
                    "department": "Drainage and Sewerage",
                    "category": "Blocked Drains",
                    "ward": "Ward 01",
                    "description": "Blocked drain",
                    "submitted_at": datetime(2026, month, 10, 9, 0, 0),
                    "resolved_at": pd.NaT,
                    "status": "Open",
                }
            )
    df = pd.DataFrame(rows)
    spikes = detect_monthly_spikes(df, window_months=3, spike_multiplier=1.5, min_count=4)
    apr = spikes[spikes["month"] == "2026-04"].iloc[0]
    assert apr["historical_baseline"] == 4.0
    assert bool(apr["spike_flag"]) is True
    assert apr["pct_change"] == 200.0

    # Jan has insufficient history
    jan = spikes[spikes["month"] == "2026-01"].iloc[0]
    assert pd.isna(jan["historical_baseline"])
    assert bool(jan["spike_flag"]) is False


def test_department_performance_and_overdue(sample_complaints_df):
    ref_date = datetime(2026, 6, 15, 12, 0, 0)
    perf = compute_department_performance(sample_complaints_df, reference_date=ref_date)
    assert not perf.empty
    assert "iqr_outlier_count" in perf.columns

    overdue = get_overdue_complaints(sample_complaints_df, reference_date=ref_date, resolution_target_days=7)
    assert list(overdue["complaint_reference"]) == ["CP-000008", "CP-000009"]
