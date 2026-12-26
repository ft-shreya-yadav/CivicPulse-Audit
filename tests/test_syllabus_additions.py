"""Tests for SciPy statistical tests, Matplotlib/Seaborn EDA plots, and MySQL helpers."""

from __future__ import annotations

import importlib.util
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from civicpulse.analytics import compute_statistical_tests
from civicpulse.eda_plots import (
    build_department_year_heatmap,
    build_resolution_distribution_plot,
    figure_to_png_bytes,
)


def _load_mysql_demo_module():
    script_path = Path(__file__).resolve().parent.parent / "scripts" / "mysql_demo.py"
    spec = importlib.util.spec_from_file_location("mysql_demo", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_scipy_kruskal_significant_difference_and_exclusion():
    base = datetime(2026, 1, 1, 10, 0, 0)
    rows = []
    # Fast dept (1-2 days, n=6)
    for i in range(6):
        rows.append(
            {
                "complaint_reference": f"CP-F{i}",
                "department": "Street Lighting",
                "category": "Streetlight Failure",
                "ward": "Ward 01",
                "submitted_at": base,
                "resolved_at": base + timedelta(days=1 + i * 0.2),
                "status": "Resolved",
            }
        )
    # Slow dept (20-25 days, n=6)
    for i in range(6):
        rows.append(
            {
                "complaint_reference": f"CP-S{i}",
                "department": "Roads and Infrastructure",
                "category": "Potholes",
                "ward": "Ward 02",
                "submitted_at": base,
                "resolved_at": base + timedelta(days=20 + i),
                "status": "Resolved",
            }
        )
    # Small dept (n=2 -> must be excluded from Kruskal-Wallis when min_group_size=5)
    for i in range(2):
        rows.append(
            {
                "complaint_reference": f"CP-X{i}",
                "department": "Parks and Gardens",
                "category": "Park Maintenance",
                "ward": "Ward 03",
                "submitted_at": base,
                "resolved_at": base + timedelta(days=5 + i),
                "status": "Resolved",
            }
        )
    df = pd.DataFrame(rows)
    res = compute_statistical_tests(df, min_group_size=5)
    assert res["sample_size"] == 14
    assert res["sufficient_for_kruskal"] is True
    assert res["significant"] is True
    assert res["p_value"] is not None and res["p_value"] < 0.05
    assert "Parks and Gardens (n=2)" in res["excluded_departments"]
    assert "does NOT identify which specific departments differ" in res["note"]


def test_scipy_handles_empty_and_identical_values():
    empty = pd.DataFrame(columns=["department", "submitted_at", "resolved_at", "status"])
    res_empty = compute_statistical_tests(empty)
    assert res_empty["sample_size"] == 0
    assert res_empty["sufficient_for_kruskal"] is False

    base = datetime(2026, 2, 1, 9, 0, 0)
    identical = pd.DataFrame(
        [
            {
                "department": dept,
                "submitted_at": base,
                "resolved_at": base + timedelta(days=4),
                "status": "Resolved",
            }
            for dept in ("Street Lighting", "Water Supply")
            for _ in range(5)
        ]
    )
    res_id = compute_statistical_tests(identical, min_group_size=5)
    assert res_id["sample_size"] == 10
    assert res_id["sufficient_for_kruskal"] is False
    assert res_id["skewness"] is None
    assert "identical" in res_id["note"].lower()


def test_matplotlib_seaborn_eda_plots_and_empty_handling(sample_complaints_df):
    hm_fig, hm_err = build_department_year_heatmap(sample_complaints_df)
    assert hm_err is None and hm_fig is not None
    hm_png = figure_to_png_bytes(hm_fig)
    plt.close(hm_fig)
    assert hm_png.startswith(b"\x89PNG")

    dist_fig, dist_err = build_resolution_distribution_plot(sample_complaints_df)
    assert dist_err is None and dist_fig is not None
    dist_png = figure_to_png_bytes(dist_fig)
    plt.close(dist_fig)
    assert dist_png.startswith(b"\x89PNG")

    empty = sample_complaints_df.iloc[0:0].copy()
    fig_e1, msg_e1 = build_department_year_heatmap(empty)
    fig_e2, msg_e2 = build_resolution_distribution_plot(empty)
    assert fig_e1 is None and msg_e1
    assert fig_e2 is None and msg_e2


def test_mysql_demo_guardrails_reject_missing_and_sqlite_urls():
    mod = _load_mysql_demo_module()
    ok1, msg1 = mod.validate_mysql_url("")
    assert ok1 is False and "unverified" in msg1.lower()

    ok2, msg2 = mod.validate_mysql_url("sqlite:///database/civicpulse.db")
    assert ok2 is False and "non-mysql" in msg2.lower()

    ok3, _ = mod.validate_mysql_url("mysql+pymysql://demo:pass@localhost:3306/civicpulse_audit")
    assert ok3 is True
