"""CSV export and Jinja2 printable HTML audit report generation."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd
from jinja2 import Environment, FileSystemLoader, select_autoescape

from civicpulse.analytics import (
    compute_department_performance,
    compute_kpis,
    detect_iqr_outliers,
    detect_monthly_spikes,
    detect_zscore_outliers,
    enrich_complaints_dataframe,
    get_overdue_complaints,
)
from civicpulse.config import (
    APP_NAME,
    APP_TAGLINE,
    APP_VERSION,
    IQR_MULTIPLIER,
    RESOLUTION_TARGET_DAYS,
    ROLLING_WINDOW_MONTHS,
    SOURCE_CSV_IMPORT,
    SOURCE_MANUAL,
    SOURCE_SYNTHETIC,
    SPIKE_MIN_COUNT,
    SPIKE_MULTIPLIER,
    TEMPLATES_DIR,
    ZSCORE_THRESHOLD,
)
from civicpulse.priority import score_active_complaints
from civicpulse.profiling import profile_dataset
from civicpulse.sentiment import summarize_sentiment
from civicpulse.utils import format_datetime, mask_sensitive_text, now_local


def generate_complaints_csv_bytes(
    df: pd.DataFrame,
    *,
    reference_date: datetime | None = None,
    resolution_target_days: int = RESOLUTION_TARGET_DAYS,
    mask_pii: bool = True,
) -> bytes:
    """Export filtered complaints with calculated resolution/age/overdue columns to CSV bytes."""
    enriched = enrich_complaints_dataframe(
        df, reference_date=reference_date, resolution_target_days=resolution_target_days
    )
    export_cols = [
        "complaint_reference",
        "department",
        "category",
        "ward",
        "description",
        "location_description",
        "submitted_at",
        "resolved_at",
        "status",
        "resolution_time_days",
        "age_days",
        "is_overdue",
        "days_overdue",
        "resolution_remarks",
        "source_type",
        "feedback_text",
        "sentiment_polarity",
        "sentiment_label",
    ]
    available = [c for c in export_cols if c in enriched.columns]
    out = enriched[available].copy()

    if mask_pii:
        for text_col in ("description", "resolution_remarks", "feedback_text"):
            if text_col in out.columns:
                out[text_col] = out[text_col].map(lambda v: mask_sensitive_text(v) if pd.notna(v) else "")

    for num_col in ("resolution_time_days", "age_days", "days_overdue"):
        if num_col in out.columns:
            out[num_col] = pd.to_numeric(out[num_col], errors="coerce").round(2)

    return out.to_csv(index=False).encode("utf-8")


def build_report_context(
    df: pd.DataFrame,
    *,
    applied_filters: dict[str, Any] | None = None,
    reference_date: datetime | None = None,
    resolution_target_days: int = RESOLUTION_TARGET_DAYS,
    iqr_multiplier: float = IQR_MULTIPLIER,
    zscore_threshold: float = ZSCORE_THRESHOLD,
    window_months: int = ROLLING_WINDOW_MONTHS,
    spike_multiplier: float = SPIKE_MULTIPLIER,
) -> dict[str, Any]:
    """Assemble every computed statistic and table for the HTML audit report."""
    generated_at = now_local()
    ref_ts = reference_date or generated_at

    kpis = compute_kpis(df, reference_date=ref_ts, resolution_target_days=resolution_target_days)
    dept_perf = compute_department_performance(
        df,
        reference_date=ref_ts,
        resolution_target_days=resolution_target_days,
        iqr_multiplier=iqr_multiplier,
    )
    overdue = get_overdue_complaints(
        df, reference_date=ref_ts, resolution_target_days=resolution_target_days
    )
    iqr_info = detect_iqr_outliers(df, multiplier=iqr_multiplier, reference_date=ref_ts)
    z_info = detect_zscore_outliers(df, threshold=zscore_threshold, reference_date=ref_ts)
    spikes_all = detect_monthly_spikes(
        df,
        window_months=window_months,
        spike_multiplier=spike_multiplier,
        min_count=SPIKE_MIN_COUNT,
    )
    spikes = (
        spikes_all[spikes_all["spike_flag"] == True].head(25).copy()  # noqa: E712
        if not spikes_all.empty
        else pd.DataFrame()
    )
    priority_df = score_active_complaints(
        df, reference_date=ref_ts, resolution_target_days=resolution_target_days
    )
    sentiment_info = summarize_sentiment(df)
    profile_info = profile_dataset(df)

    # Source composition strictly from selected rows
    if df.empty or "source_type" not in df.columns:
        source_counts = {
            SOURCE_SYNTHETIC: 0,
            SOURCE_MANUAL: 0,
            SOURCE_CSV_IMPORT: 0,
        }
    else:
        vc = df["source_type"].value_counts().to_dict()
        source_counts = {
            SOURCE_SYNTHETIC: int(vc.get(SOURCE_SYNTHETIC, 0)),
            SOURCE_MANUAL: int(vc.get(SOURCE_MANUAL, 0)),
            SOURCE_CSV_IMPORT: int(vc.get(SOURCE_CSV_IMPORT, 0)),
        }

    # Format display datetimes in tables
    overdue_records = overdue.head(30).to_dict(orient="records")
    for rec in overdue_records:
        rec["submitted_at_fmt"] = format_datetime(rec.get("submitted_at"))

    iqr_records = iqr_info["outliers"].head(25).to_dict(orient="records")
    for rec in iqr_records:
        rec["submitted_at_fmt"] = format_datetime(rec.get("submitted_at"))
        rec["resolved_at_fmt"] = format_datetime(rec.get("resolved_at"))

    return {
        "app_name": APP_NAME,
        "app_tagline": APP_TAGLINE,
        "app_version": APP_VERSION,
        "generated_at": format_datetime(generated_at, "%Y-%m-%d %H:%M:%S"),
        "applied_filters": applied_filters or {},
        "kpis": kpis,
        "source_counts": source_counts,
        "dept_performance": dept_perf.to_dict(orient="records"),
        "overdue_total": int(len(overdue)),
        "overdue_records": overdue_records,
        "iqr_info": iqr_info,
        "iqr_records": iqr_records,
        "z_info": z_info,
        "z_records": z_info["outliers"].head(25).to_dict(orient="records"),
        "spike_count": int(spikes_all["spike_flag"].sum()) if not spikes_all.empty else 0,
        "spike_records": spikes.to_dict(orient="records"),
        "priority_total": int(len(priority_df)),
        "priority_records": priority_df.head(25).to_dict(orient="records"),
        "sentiment": sentiment_info,
        "profile": profile_info,
        "params": {
            "resolution_target_days": resolution_target_days,
            "iqr_multiplier": iqr_multiplier,
            "zscore_threshold": zscore_threshold,
            "window_months": window_months,
            "spike_multiplier": spike_multiplier,
            "spike_min_count": SPIKE_MIN_COUNT,
        },
    }


def render_html_audit_report(
    df: pd.DataFrame,
    *,
    applied_filters: dict[str, Any] | None = None,
    reference_date: datetime | None = None,
    resolution_target_days: int = RESOLUTION_TARGET_DAYS,
    iqr_multiplier: float = IQR_MULTIPLIER,
    zscore_threshold: float = ZSCORE_THRESHOLD,
) -> str:
    """Render the complete printable HTML audit report via Jinja2."""
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("report.html")
    context = build_report_context(
        df,
        applied_filters=applied_filters,
        reference_date=reference_date,
        resolution_target_days=resolution_target_days,
        iqr_multiplier=iqr_multiplier,
        zscore_threshold=zscore_threshold,
    )
    return template.render(**context)
