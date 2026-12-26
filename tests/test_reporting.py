"""CSV export and Jinja2 HTML audit report generation tests."""

from __future__ import annotations

from datetime import datetime

import pandas as pd

from civicpulse.reporting import (
    generate_complaints_csv_bytes,
    render_html_audit_report,
)


def test_csv_export_contains_computed_metrics_and_masks_pii(sample_complaints_df):
    df = sample_complaints_df.copy()
    df.loc[0, "description"] = "Contact citizen@example.com or 9876543210 urgently."
    csv_bytes = generate_complaints_csv_bytes(
        df, reference_date=datetime(2026, 6, 15, 12, 0, 0), mask_pii=True
    )
    text = csv_bytes.decode("utf-8")
    assert "resolution_time_days" in text
    assert "is_overdue" in text
    assert "[EMAIL MASKED]" in text
    assert "[PHONE MASKED]" in text
    assert "citizen@example.com" not in text


def test_html_report_renders_filtered_and_empty_data(sample_complaints_df):
    html = render_html_audit_report(
        sample_complaints_df,
        applied_filters={"Departments": "All"},
        reference_date=datetime(2026, 6, 15, 12, 0, 0),
    )
    assert "CivicPulse Audit" in html
    assert "Department Performance" in html
    assert "CP-000005" in html  # Outlier present
    assert "CP-000008" in html  # Overdue & Priority present
    assert "Synthetic Dataset:" in html

    empty_df = sample_complaints_df.iloc[0:0].copy()
    empty_html = render_html_audit_report(empty_df, applied_filters={"Status": "None"})
    assert "CivicPulse Audit" in empty_html
    assert "No records match" in empty_html
