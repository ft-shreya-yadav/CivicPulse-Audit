"""Dashboard Overview module and shared UI helpers for CivicPulse Audit."""

from __future__ import annotations

from datetime import datetime, time
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from civicpulse.analytics import compute_kpis, compute_volume_breakdowns
from civicpulse.config import (
    COLORS,
    RESOLUTION_TARGET_DAYS,
    SAMPLE_5Y_CSV,
    SOURCE_CSV_IMPORT,
    SOURCE_MANUAL,
    SOURCE_SYNTHETIC,
    VALID_STATUSES,
    WARDS,
)
from civicpulse.database import get_session
from civicpulse.ingestion import commit_import_batch, validate_import_dataframe
from civicpulse.preprocessing import read_dataset_from_bytes
from civicpulse.repository import (
    get_complaint_counts_by_source,
    list_departments,
    load_complaints_dataframe,
)


def apply_plotly_theme(fig: go.Figure, title: str = "", height: int = 340) -> go.Figure:
    """Apply consistent Navy/Teal civic-tech styling to every Plotly chart."""
    fig.update_layout(
        title=dict(
            text=title,
            font=dict(color=COLORS["navy"], size=14, family="Segoe UI, sans-serif"),
            x=0.01,
        ),
        autosize=True,
        height=height,
        margin=dict(l=20, r=28, t=48, b=36),
        paper_bgcolor=COLORS["white"],
        plot_bgcolor="#F9FBFD",
        font=dict(color=COLORS["navy"], size=12, family="Segoe UI, sans-serif"),
        legend=dict(orientation="h", yanchor="bottom", y=-0.28, xanchor="center", x=0.5),
    )
    fig.update_xaxes(automargin=True, gridcolor="#E6EDF4", zerolinecolor="#CBD5E1")
    fig.update_yaxes(automargin=True, gridcolor="#E6EDF4", zerolinecolor="#CBD5E1")
    return fig


def render_kpi_card(
    label: str,
    value: str,
    subtitle: str = "",
    variant: str = "default",
) -> str:
    """Return HTML markup for a clean KPI metric card."""
    cls = "cp-kpi-card"
    if variant in {"warn", "amber", "navy"}:
        cls += f" {variant}"
    sub_html = f'<div class="cp-kpi-sub">{subtitle}</div>' if subtitle else ""
    return (
        f'<div class="{cls}">'
        f'<div class="cp-kpi-label">{label}</div>'
        f'<div class="cp-kpi-value">{value}</div>'
        f"{sub_html}"
        f"</div>"
    )


def status_badge_html(status: str) -> str:
    """Return colored pill badge HTML for a complaint status."""
    mapping = {
        "Open": "cp-badge-open",
        "In Progress": "cp-badge-progress",
        "Resolved": "cp-badge-resolved",
        "Closed": "cp-badge-closed",
    }
    cls = mapping.get(status, "cp-badge-closed")
    return f'<span class="cp-badge {cls}">{status}</span>'


def load_demo_dataset_via_pipeline() -> dict[str, Any]:
    """Load the generated 5-year synthetic CSV through the standard import pipeline."""
    if not SAMPLE_5Y_CSV.exists():
        # Attempt to generate on the fly only if missing
        from scripts.generate_sample_data import generate_complaints_records

        SAMPLE_5Y_CSV.parent.mkdir(parents=True, exist_ok=True)
        df_gen = generate_complaints_records(num_records=1650)
        df_gen.to_csv(SAMPLE_5Y_CSV, index=False, encoding="utf-8")

    raw_bytes = SAMPLE_5Y_CSV.read_bytes()
    df, _ = read_dataset_from_bytes(raw_bytes, SAMPLE_5Y_CSV.name)

    with get_session() as session:
        validation = validate_import_dataframe(
            session,
            df,
            filename=SAMPLE_5Y_CSV.name,
            file_bytes=raw_bytes,
            source_type=SOURCE_SYNTHETIC,
        )
        if validation.accepted_rows == 0:
            return {
                "success": False,
                "inserted": 0,
                "message": "Synthetic demonstration dataset is already loaded (no duplicates inserted).",
            }
        batch = commit_import_batch(session, validation, source_type=SOURCE_SYNTHETIC)
        return {
            "success": True,
            "inserted": batch.accepted_rows,
            "rejected": batch.rejected_rows,
            "message": f"Loaded {batch.accepted_rows:,} synthetic demonstration complaints into SQLite.",
        }


def render_dashboard_overview() -> None:
    """Render Module 1: Dashboard Overview landing page."""
    st.markdown(
        """
        <div class="cp-hero">
            <h1>CivicPulse Audit</h1>
            <p>Municipal Complaint Analytics and Accountability Dashboard &nbsp;|&nbsp; Report. Track. Analyse. Improve.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with get_session() as session:
        source_counts = get_complaint_counts_by_source(session)
        departments = [d.department_name for d in list_departments(session)]
        full_df = load_complaints_dataframe(session)

    # Empty database state with one-click synthetic dataset loading
    if source_counts["total"] == 0:
        st.info(
            "The SQLite database is currently empty. You can register a live complaint immediately "
            "from **Register Complaint**, or load the synthetic 5-year demonstration dataset below."
        )
        col_a, col_b = st.columns(2)
        with col_a:
            if st.button("Load Synthetic Demo Data", type="primary", use_container_width=True):
                with st.spinner("Validating and importing synthetic complaints into SQLite..."):
                    res = load_demo_dataset_via_pipeline()
                if res["success"]:
                    st.success(res["message"])
                else:
                    st.warning(res["message"])
                st.rerun()
        with col_b:
            if st.button("Register First Live Complaint", use_container_width=True):
                st.session_state["active_page"] = "Register Complaint"
                st.rerun()
        return

    # Dataset composition strip
    st.markdown(
        f"""
        <div class="cp-source-bar">
            <strong>Dataset Composition:</strong>
            <span><span class="cp-pill cp-pill-synth">Synthetic (Academic Demo)</span> <strong>{source_counts.get(SOURCE_SYNTHETIC, 0):,}</strong></span>
            <span><span class="cp-pill cp-pill-manual">Manual Entry</span> <strong>{source_counts.get(SOURCE_MANUAL, 0):,}</strong></span>
            <span><span class="cp-pill cp-pill-import">CSV Import</span> <strong>{source_counts.get(SOURCE_CSV_IMPORT, 0):,}</strong></span>
            <span class="cp-source-total">Total in SQLite: <strong>{source_counts["total"]:,}</strong></span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Filter panel
    min_dt = pd.to_datetime(full_df["submitted_at"]).min().date()
    max_dt = pd.to_datetime(full_df["submitted_at"]).max().date()

    def _reset_overview_filters() -> None:
        st.session_state["ov_date_range"] = (min_dt, max_dt)
        st.session_state["ov_depts"] = []
        st.session_state["ov_wards"] = []
        st.session_state["ov_statuses"] = []

    if "ov_date_range" not in st.session_state:
        st.session_state["ov_date_range"] = (min_dt, max_dt)

    with st.expander("Filters", expanded=True):
        fr1_c1, fr1_c2 = st.columns([1.2, 1.3])
        with fr1_c1:
            date_range = st.date_input(
                "Date Range",
                value=st.session_state.get("ov_date_range", (min_dt, max_dt)),
                min_value=min_dt,
                max_value=max_dt,
                key="ov_date_range",
            )
        with fr1_c2:
            sel_depts = st.multiselect(
                "Department",
                options=departments,
                key="ov_depts",
                placeholder="All departments",
            )
        fr2_c1, fr2_c2, fr2_c3 = st.columns([1.2, 1.3, 0.8])
        with fr2_c1:
            sel_wards = st.multiselect(
                "Ward",
                options=list(WARDS),
                key="ov_wards",
                placeholder="All wards",
            )
        with fr2_c2:
            sel_statuses = st.multiselect(
                "Complaint Status",
                options=list(VALID_STATUSES),
                key="ov_statuses",
                placeholder="All statuses",
            )
        with fr2_c3:
            st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
            st.button("Reset Filters", on_click=_reset_overview_filters, use_container_width=True)

    start_dt: datetime | None = None
    end_dt: datetime | None = None
    if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
        start_dt = datetime.combine(date_range[0], time.min)
        end_dt = datetime.combine(date_range[1], time.max)
    elif isinstance(date_range, (tuple, list)) and len(date_range) == 1:
        start_dt = datetime.combine(date_range[0], time.min)
        end_dt = datetime.combine(date_range[0], time.max)

    with get_session() as session:
        filtered_df = load_complaints_dataframe(
            session,
            start_date=start_dt,
            end_date=end_dt,
            departments=sel_depts or None,
            wards=sel_wards or None,
            statuses=sel_statuses or None,
        )

    if filtered_df.empty:
        st.warning("No complaints match the currently selected filters. Adjust or reset filters to view analytics.")
        return

    kpis = compute_kpis(filtered_df, resolution_target_days=RESOLUTION_TARGET_DAYS)
    volumes = compute_volume_breakdowns(filtered_df)

    # KPI Grid — spacious 3-column, 2-row layout for clean desktop readability
    avg_res_str = f"{kpis['avg_resolution_days']:.1f} d" if kpis["avg_resolution_days"] is not None else "—"
    r1_c1, r1_c2, r1_c3 = st.columns(3)
    with r1_c1:
        st.markdown(
            render_kpi_card("Total Complaints", f"{kpis['total_complaints']:,}", "Filtered records", "navy"),
            unsafe_allow_html=True,
        )
    with r1_c2:
        st.markdown(
            render_kpi_card("Active Complaints", f"{kpis['active_complaints']:,}", "Open + In Progress"),
            unsafe_allow_html=True,
        )
    with r1_c3:
        st.markdown(
            render_kpi_card("Resolved Complaints", f"{kpis['resolved_complaints']:,}", "Resolved + Closed"),
            unsafe_allow_html=True,
        )

    r2_c1, r2_c2, r2_c3 = st.columns(3)
    with r2_c1:
        st.markdown(
            render_kpi_card("Resolution Rate", f"{kpis['resolution_rate']:.1f}%", "Resolved / Total"),
            unsafe_allow_html=True,
        )
    with r2_c2:
        st.markdown(
            render_kpi_card("Avg Resolution Time", avg_res_str, "Resolved tickets only", "amber"),
            unsafe_allow_html=True,
        )
    with r2_c3:
        st.markdown(
            render_kpi_card(
                "Overdue Complaints",
                f"{kpis['overdue_complaints']:,}",
                f"Active > {RESOLUTION_TARGET_DAYS} days",
                "warn",
            ),
            unsafe_allow_html=True,
        )

    st.caption(
        f"Note: Historical data labelled **Synthetic (Academic Demo)** is generated by Python for demonstration. "
        f"The {RESOLUTION_TARGET_DAYS}-day resolution target is an academic assumption."
    )

    # Charts Row 1: Monthly Trend & Status Donut
    r1c1, r1c2 = st.columns([1.85, 1.0])
    with r1c1:
        monthly = volumes["monthly_trend"]
        fig_month = px.line(
            monthly,
            x="month",
            y="count",
            markers=True,
            color_discrete_sequence=[COLORS["teal"]],
            labels={"month": "Month", "count": "Complaints"},
        )
        fig_month.update_traces(line=dict(width=2.4), marker=dict(size=5))
        fig_month.update_xaxes(nticks=12, tickangle=-25)
        st.plotly_chart(
            apply_plotly_theme(fig_month, "Monthly Complaint Trend"),
            use_container_width=True,
        )
    with r1c2:
        by_status = volumes["by_status"]
        status_colors = {
            "Open": COLORS["blue"],
            "In Progress": COLORS["amber"],
            "Resolved": COLORS["green"],
            "Closed": COLORS["navy_light"],
        }
        fig_status = px.pie(
            by_status,
            names="status",
            values="count",
            hole=0.52,
            color="status",
            color_discrete_map=status_colors,
        )
        fig_status.update_traces(textposition="inside", textinfo="percent+label")
        st.plotly_chart(
            apply_plotly_theme(fig_status, "Complaint Status Distribution"),
            use_container_width=True,
        )

    # Charts Row 2: Department Horizontal Bar & Yearly Column Chart
    r2c1, r2c2 = st.columns([1.35, 1.0])
    with r2c1:
        by_dept = volumes["by_department"].sort_values("count", ascending=True)
        fig_dept = px.bar(
            by_dept,
            x="count",
            y="department",
            orientation="h",
            text="count",
            color_discrete_sequence=[COLORS["navy"]],
            labels={"count": "Complaints", "department": ""},
        )
        fig_dept.update_traces(textposition="outside", cliponaxis=False)
        if not by_dept.empty:
            fig_dept.update_xaxes(range=[0, float(by_dept["count"].max()) * 1.16])
        st.plotly_chart(
            apply_plotly_theme(fig_dept, "Department-wise Complaint Distribution", height=360),
            use_container_width=True,
        )
    with r2c2:
        yearly = volumes["yearly_trend"].copy()
        yearly["year"] = yearly["year"].astype(str)
        fig_year = px.bar(
            yearly,
            x="year",
            y="count",
            text="count",
            color_discrete_sequence=[COLORS["teal_light"]],
            labels={"year": "Year", "count": "Complaints"},
        )
        fig_year.update_traces(textposition="outside", cliponaxis=False)
        if not yearly.empty:
            fig_year.update_yaxes(range=[0, float(yearly["count"].max()) * 1.18])
        st.plotly_chart(
            apply_plotly_theme(fig_year, "Yearly Complaint Comparison", height=360),
            use_container_width=True,
        )

    # Chart Row 3: Top Affected Wards
    top_wards = volumes["by_ward"].head(12)
    fig_ward = px.bar(
        top_wards,
        x="ward",
        y="count",
        text="count",
        color="count",
        color_continuous_scale=["#84C7C9", "#0D7377", "#142438"],
        labels={"ward": "Ward", "count": "Complaints"},
    )
    fig_ward.update_traces(textposition="outside", cliponaxis=False)
    if not top_wards.empty:
        fig_ward.update_yaxes(range=[0, float(top_wards["count"].max()) * 1.2])
    fig_ward.update_layout(coloraxis_showscale=False)
    st.plotly_chart(
        apply_plotly_theme(fig_ward, "Top Affected Wards (Top 12)", height=330),
        use_container_width=True,
    )
