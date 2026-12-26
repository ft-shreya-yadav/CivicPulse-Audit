"""Module 7 — Reports and Exports (CSV & Printable Jinja2 HTML Audit Report)."""

from __future__ import annotations

from datetime import datetime, time

import pandas as pd
import streamlit as st

from civicpulse.analytics import compute_kpis
from civicpulse.config import (
    RESOLUTION_TARGET_DAYS,
    SOURCE_CSV_IMPORT,
    SOURCE_MANUAL,
    SOURCE_SYNTHETIC,
    VALID_STATUSES,
    WARDS,
)
from civicpulse.dashboard import render_kpi_card
from civicpulse.database import get_session
from civicpulse.reporting import (
    generate_complaints_csv_bytes,
    render_html_audit_report,
)
from civicpulse.repository import list_departments, load_complaints_dataframe
from civicpulse.utils import now_local


def render() -> None:
    """Render filter controls, dataset preview, and CSV / HTML report generators."""
    st.markdown(
        """
        <div class="cp-hero">
            <h1>Reports and Exports</h1>
            <p>Generate filtered CSV complaint exports and printable HTML audit reports directly from SQLite.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with get_session() as session:
        departments = [d.department_name for d in list_departments(session)]
        all_df = load_complaints_dataframe(session)

    if all_df.empty:
        st.info("No records are available in the database to generate reports.")
        return

    min_dt = pd.to_datetime(all_df["submitted_at"]).min().date()
    max_dt = pd.to_datetime(all_df["submitted_at"]).max().date()

    with st.expander("Report Filters", expanded=True):
        rf1_c1, rf1_c2 = st.columns([1.2, 1.3])
        with rf1_c1:
            date_range = st.date_input(
                "Date Range",
                value=(min_dt, max_dt),
                min_value=min_dt,
                max_value=max_dt,
                key="rep_date_range",
            )
        with rf1_c2:
            sel_depts = st.multiselect("Department", options=departments, key="rep_depts", placeholder="All departments")
        rf2_c1, rf2_c2, rf2_c3 = st.columns([1.1, 1.1, 1.0])
        with rf2_c1:
            sel_wards = st.multiselect("Ward", options=list(WARDS), key="rep_wards", placeholder="All wards")
        with rf2_c2:
            sel_statuses = st.multiselect("Status", options=list(VALID_STATUSES), key="rep_statuses", placeholder="All statuses")
        with rf2_c3:
            target_days = st.number_input(
                "Resolution Target (days)",
                min_value=1,
                max_value=90,
                value=RESOLUTION_TARGET_DAYS,
                step=1,
            )

    start_dt: datetime | None = None
    end_dt: datetime | None = None
    date_label = f"{min_dt} to {max_dt}"
    if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
        start_dt = datetime.combine(date_range[0], time.min)
        end_dt = datetime.combine(date_range[1], time.max)
        date_label = f"{date_range[0]} to {date_range[1]}"

    with get_session() as session:
        filtered_df = load_complaints_dataframe(
            session,
            start_date=start_dt,
            end_date=end_dt,
            departments=sel_depts or None,
            wards=sel_wards or None,
            statuses=sel_statuses or None,
        )

    st.markdown('<div class="cp-section-title">Selected Dataset Preview</div>', unsafe_allow_html=True)
    if filtered_df.empty:
        st.warning("No complaints match the selected report filters.")
        return

    kpis = compute_kpis(filtered_df, resolution_target_days=int(target_days))
    vc = filtered_df["source_type"].value_counts().to_dict()

    avg_str = f"{kpis['avg_resolution_days']:.1f} d" if kpis["avg_resolution_days"] is not None else "—"
    st.markdown(
        f"""
        <div class="cp-kpi-grid-4">
            {render_kpi_card("Selected Records", f"{kpis['total_complaints']:,}", "Will appear in report", "navy")}
            {render_kpi_card("Resolution Rate", f"{kpis['resolution_rate']:.1f}%", f"{kpis['resolved_complaints']} resolved")}
            {render_kpi_card("Avg Resolution", avg_str, "Resolved tickets only", "amber")}
            {render_kpi_card("Overdue Active", f"{kpis['overdue_complaints']:,}", f"> {int(target_days)} days", "warn")}
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.caption(
        f"Source composition in selection — Synthetic: **{vc.get(SOURCE_SYNTHETIC, 0):,}** | "
        f"Manual Entry: **{vc.get(SOURCE_MANUAL, 0):,}** | CSV Import: **{vc.get(SOURCE_CSV_IMPORT, 0):,}**"
    )

    applied_filters = {
        "Date Range": date_label,
        "Departments": ", ".join(sel_depts) if sel_depts else "All",
        "Wards": ", ".join(sel_wards) if sel_wards else "All",
        "Statuses": ", ".join(sel_statuses) if sel_statuses else "All",
    }

    if st.button("Generate Report", type="primary"):
        with st.spinner("Generating CSV export and printable HTML audit report..."):
            csv_bytes = generate_complaints_csv_bytes(
                filtered_df, resolution_target_days=int(target_days), mask_pii=True
            )
            html_str = render_html_audit_report(
                filtered_df,
                applied_filters=applied_filters,
                resolution_target_days=int(target_days),
            )
            stamp = now_local().strftime("%Y%m%d_%H%M%S")
            st.session_state["generated_report"] = {
                "stamp": stamp,
                "csv_bytes": csv_bytes,
                "html_bytes": html_str.encode("utf-8"),
                "row_count": len(filtered_df),
            }
        st.success(f"Reports generated successfully from {len(filtered_df):,} live database records.")

    generated = st.session_state.get("generated_report")
    if generated:
        st.markdown('<div class="cp-section-title">Download Generated Reports</div>', unsafe_allow_html=True)
        d1, d2 = st.columns(2)
        with d1:
            st.download_button(
                "Download CSV Complaint Report",
                data=generated["csv_bytes"],
                file_name=f"civicpulse_complaints_{generated['stamp']}.csv",
                mime="text/csv",
                use_container_width=True,
            )
        with d2:
            st.download_button(
                "Download HTML Audit Report",
                data=generated["html_bytes"],
                file_name=f"civicpulse_audit_report_{generated['stamp']}.html",
                mime="text/html",
                use_container_width=True,
            )
        st.caption(
            "Tip: Open the downloaded `.html` report in any web browser and press **Ctrl+P → Save as PDF** for a clean printable PDF submission."
        )
