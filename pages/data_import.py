"""Modules 4 & 5 — Synthetic Demo Data, CSV/ZIP Import, and Data Quality Profiling."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from civicpulse.config import (
    COLORS,
    MAX_IMPORT_ROWS,
    MAX_UPLOAD_SIZE_MB,
    REQUIRED_IMPORT_COLUMNS,
    SOURCE_CSV_IMPORT,
)
from civicpulse.dashboard import (
    apply_plotly_theme,
    load_demo_dataset_via_pipeline,
    render_kpi_card,
)
from civicpulse.database import get_session
from civicpulse.ingestion import (
    commit_import_batch,
    generate_sample_csv_template,
    validate_import_dataframe,
)
from civicpulse.preprocessing import (
    DatasetReadError,
    inspect_zip_csv_files,
    read_dataset_from_bytes,
)
from civicpulse.profiling import profile_dataset
from civicpulse.repository import (
    load_complaints_dataframe,
    load_import_batches_dataframe,
)
from civicpulse.utils import format_datetime


def _render_profile_panel(profile: dict, title: str) -> None:
    """Reusable UI block showing Data Quality Score, factor breakdown, and charts."""
    st.markdown(f'<div class="cp-section-title">{title}</div>', unsafe_allow_html=True)

    factors = profile["quality_factors"]
    score_variant = "default" if profile["quality_score"] >= 80 else "amber" if profile["quality_score"] >= 60 else "warn"
    st.markdown(
        f"""
        <div class="cp-kpi-grid-5">
            {render_kpi_card("Quality Score", f"{profile['quality_score']:.1f}/100", "Weighted composite", score_variant)}
            {render_kpi_card("Completeness", f"{factors['completeness']:.1f}%", "Weight: 35%", "navy")}
            {render_kpi_card("Uniqueness", f"{factors['uniqueness']:.1f}%", "Weight: 20%", "navy")}
            {render_kpi_card("Validity", f"{factors['validity']:.1f}%", "Weight: 25%", "navy")}
            {render_kpi_card("Consistency", f"{factors['consistency']:.1f}%", "Weight: 20%", "navy")}
        </div>
        """,
        unsafe_allow_html=True,
    )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Records", f"{profile['total_records']:,}")
    m2.metric("Total Columns", f"{profile['total_columns']}")
    m3.metric("Duplicate Refs", f"{profile['duplicate_count']:,}")
    m4.metric("Invalid Dates / Rows", f"{profile['invalid_date_count']} / {profile['invalid_record_count']}")

    s1, s2, s3 = st.columns(3)
    s1.metric("Unique Depts", profile["unique_departments"])
    s2.metric("Unique Categories", profile["unique_categories"])
    s3.metric("Unique Wards", profile["unique_wards"])
    d1, d2 = st.columns(2)
    d1.metric("Earliest Submission", format_datetime(profile["earliest_submission"], "%Y-%m-%d"))
    d2.metric("Latest Submission", format_datetime(profile["latest_submission"], "%Y-%m-%d"))

    for note in profile["explanations"]:
        st.write(f"- {note}")

    miss_df = profile["missing_by_column"]
    if not miss_df.empty:
        col_chart, col_table = st.columns([1.3, 1.0])
        with col_chart:
            fig_miss = px.bar(
                miss_df,
                x="column",
                y="missing_pct",
                text="missing_count",
                color_discrete_sequence=[COLORS["teal"]],
                labels={"column": "Column", "missing_pct": "Missing (%)"},
            )
            fig_miss.update_traces(textposition="outside", cliponaxis=False)
            fig_miss.update_xaxes(tickangle=-35, automargin=True)
            if not miss_df.empty:
                max_pct = max(5.0, float(miss_df["missing_pct"].max()) * 1.2)
                fig_miss.update_yaxes(range=[0, max_pct])
            fig_miss = apply_plotly_theme(fig_miss, "Missing Values by Column (%)", height=360)
            fig_miss.update_layout(margin=dict(l=20, r=24, t=48, b=88))
            st.plotly_chart(fig_miss, use_container_width=True)
        with col_table:
            st.dataframe(miss_df, use_container_width=True, hide_index=True, height=310)

    if not profile["numeric_summary"].empty:
        st.markdown("**Numeric Summary Statistics**")
        st.dataframe(profile["numeric_summary"], use_container_width=True, hide_index=True)


def render() -> None:
    """Render Data Import (CSV/ZIP), Demo Seeding, Import History, and Profiling tabs."""
    st.markdown(
        """
        <div class="cp-hero">
            <h1>Data Import and Quality</h1>
            <p>Upload CSV or ZIP complaint datasets, validate records transparently, monitor import history, and profile data quality.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    tab_import, tab_quality, tab_history = st.tabs(
        ["Import CSV / ZIP", "Data Quality Profile", "Import History"]
    )

    # ------------------------------------------------------------------
    # TAB 1: CSV / ZIP IMPORT & DEMO DATA LOADER
    # ------------------------------------------------------------------
    with tab_import:
        st.markdown('<div class="cp-section-title">Quick Actions & Template</div>', unsafe_allow_html=True)
        qa1, qa2 = st.columns(2)
        with qa1:
            if st.button("Load Synthetic Demo Data", use_container_width=True):
                with st.spinner("Loading synthetic 5-year demonstration dataset..."):
                    res = load_demo_dataset_via_pipeline()
                if res["success"]:
                    st.success(res["message"])
                else:
                    st.info(res["message"])
                st.rerun()
        with qa2:
            st.download_button(
                "Download Sample CSV Template",
                data=generate_sample_csv_template(),
                file_name="civicpulse_import_template.csv",
                mime="text/csv",
                use_container_width=True,
            )
        st.caption(
            f"Required columns: `{', '.join(REQUIRED_IMPORT_COLUMNS)}`. "
            f"Max size: {MAX_UPLOAD_SIZE_MB} MB | Max rows: {MAX_IMPORT_ROWS:,}."
        )

        st.markdown('<div class="cp-section-title">Upload Dataset (.csv or .zip)</div>', unsafe_allow_html=True)
        uploaded_file = st.file_uploader(
            "Choose a CSV file or a ZIP archive containing CSV complaint data",
            type=["csv", "zip"],
            help="Files are processed safely in memory without extracting arbitrary files to disk.",
        )

        if uploaded_file is not None:
            raw_bytes = uploaded_file.getvalue()
            filename = uploaded_file.name
            selected_zip_csv: str | None = None

            if filename.lower().endswith(".zip"):
                try:
                    zip_entries = inspect_zip_csv_files(raw_bytes)
                except DatasetReadError as exc:
                    st.error(str(exc))
                    zip_entries = []

                if not zip_entries:
                    st.error("No CSV files were found inside the uploaded ZIP archive.")
                    return
                if len(zip_entries) > 1:
                    selected_zip_csv = st.selectbox(
                        "Multiple CSV files found in ZIP — select one to import:",
                        options=zip_entries,
                    )
                else:
                    selected_zip_csv = zip_entries[0]

            try:
                raw_df, source_label = read_dataset_from_bytes(
                    raw_bytes, filename, selected_csv_in_zip=selected_zip_csv
                )
            except DatasetReadError as exc:
                st.error(str(exc))
                return

            st.info(
                f"**File:** `{source_label}` &nbsp;|&nbsp; "
                f"**Rows:** {len(raw_df):,} &nbsp;|&nbsp; "
                f"**Detected Columns ({len(raw_df.columns)}):** `{', '.join(raw_df.columns)}`"
            )

            with st.expander("Preview Uploaded Data (first 20 rows)", expanded=False):
                st.dataframe(raw_df.head(20), use_container_width=True, hide_index=True)

            with get_session() as session:
                validation = validate_import_dataframe(
                    session,
                    raw_df,
                    filename=source_label,
                    file_bytes=raw_bytes,
                    source_type=SOURCE_CSV_IMPORT,
                )

            if validation.already_imported_batch:
                prev = validation.already_imported_batch
                st.warning(
                    f"Duplicate file warning: A file with the exact same SHA-256 hash was already imported "
                    f"as `{prev['original_filename']}` on {format_datetime(prev['imported_at'])} "
                    f"({prev['accepted_rows']} accepted rows)."
                )

            if validation.missing_columns:
                st.error(
                    f"Missing required column(s): `{', '.join(validation.missing_columns)}`. "
                    "Please add the missing columns and re-upload."
                )

            vc1, vc2, vc3 = st.columns(3)
            vc1.metric("Total Rows", f"{validation.total_rows:,}")
            vc2.metric("Accepted Rows", f"{validation.accepted_rows:,}")
            vc3.metric("Rejected Rows", f"{validation.rejected_rows:,}")

            # Validation summary & download
            with st.expander("Validation Summary (Accepted & Rejected Reasons)", expanded=validation.rejected_rows > 0):
                st.dataframe(validation.validation_summary, use_container_width=True, hide_index=True, height=240)
                st.download_button(
                    "Download Validation Summary CSV",
                    data=validation.validation_summary.to_csv(index=False).encode("utf-8"),
                    file_name=f"validation_summary_{filename}.csv",
                    mime="text/csv",
                )

            # Data quality preview for the uploaded file before import
            upload_profile = profile_dataset(raw_df)
            with st.expander(
                f"Pre-Import Data Quality Score: {upload_profile['quality_score']:.1f}/100",
                expanded=False,
            ):
                _render_profile_panel(upload_profile, "Uploaded Dataset Profile")

            # Confirm import button
            commit_disabled = validation.accepted_rows == 0
            if st.button(
                f"Confirm Import ({validation.accepted_rows:,} accepted rows)",
                type="primary",
                disabled=commit_disabled,
            ):
                with st.spinner("Saving accepted records to SQLite..."):
                    with get_session() as session:
                        batch = commit_import_batch(session, validation, source_type=SOURCE_CSV_IMPORT)
                st.success(
                    f"Import batch #{batch.batch_id} saved ({batch.import_status}): "
                    f"{batch.accepted_rows:,} accepted, {batch.rejected_rows:,} rejected."
                )
                st.rerun()

            if commit_disabled and validation.total_rows > 0:
                st.caption("Import disabled because zero rows passed validation.")

        st.caption(
            "Privacy note: Email addresses and phone numbers are masked automatically in displayed/exported text where possible, "
            "but automatic masking is limited — always use synthetic data for academic demonstrations."
        )

    # ------------------------------------------------------------------
    # TAB 2: STORED DATABASE DATA QUALITY PROFILE
    # ------------------------------------------------------------------
    with tab_quality:
        with get_session() as session:
            db_df = load_complaints_dataframe(session)

        if db_df.empty:
            st.info("No records are currently stored in the database to profile.")
        else:
            st.caption(
                "Quality Score Formula: **Completeness (35%) + Uniqueness (20%) + Validity (25%) + Consistency (20%) = 100%**."
            )
            profile = profile_dataset(db_df)
            _render_profile_panel(profile, "Stored SQLite Database Profile")

    # ------------------------------------------------------------------
    # TAB 3: IMPORT HISTORY
    # ------------------------------------------------------------------
    with tab_history:
        st.markdown('<div class="cp-section-title">Dataset Import History</div>', unsafe_allow_html=True)
        with get_session() as session:
            hist_df = load_import_batches_dataframe(session)

        if hist_df.empty:
            st.info("No CSV or ZIP import batches have been recorded yet.")
        else:
            display_hist = pd.DataFrame(
                {
                    "Batch ID": hist_df["batch_id"],
                    "Filename": hist_df["original_filename"],
                    "Import Date": hist_df["imported_at"].map(lambda d: format_datetime(d)),
                    "Total Rows": hist_df["total_rows"],
                    "Accepted": hist_df["accepted_rows"],
                    "Rejected": hist_df["rejected_rows"],
                    "Status": hist_df["import_status"],
                    "SHA-256 (short)": hist_df["file_hash"].str.slice(0, 12) + "…",
                }
            )
            st.dataframe(display_hist, use_container_width=True, hide_index=True)
