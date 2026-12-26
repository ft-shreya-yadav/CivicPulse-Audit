"""Module 3 — Complaint Management, Status Updates, History, and Feedback."""

from __future__ import annotations

from datetime import datetime, time

import pandas as pd
import streamlit as st

from civicpulse.analytics import enrich_complaints_dataframe
from civicpulse.complaint_service import (
    ComplaintValidationError,
    add_complaint_feedback,
    update_complaint_status,
)
from civicpulse.config import (
    ALLOWED_STATUS_TRANSITIONS,
    RESOLVED_STATUSES,
    VALID_STATUSES,
    WARDS,
)
from civicpulse.dashboard import status_badge_html
from civicpulse.database import get_session
from civicpulse.repository import (
    get_complaint_by_reference,
    list_departments,
    load_complaints_dataframe,
    load_status_history_for_complaint,
)
from civicpulse.utils import format_datetime, mask_sensitive_text


def render() -> None:
    """Render searchable complaint list, detail inspector, status update, and feedback."""
    st.markdown(
        """
        <div class="cp-hero">
            <h1>Complaint Management</h1>
            <p>Search, inspect, update complaint statuses, audit chronological history, and record feedback with sentiment analysis.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with get_session() as session:
        departments = [d.department_name for d in list_departments(session)]
        all_df = load_complaints_dataframe(session)

    if all_df.empty:
        st.info("No complaints exist in the database yet. Register a complaint or load the demo dataset from Overview.")
        return

    min_dt = pd.to_datetime(all_df["submitted_at"]).min().date()
    max_dt = pd.to_datetime(all_df["submitted_at"]).max().date()

    # Search and filter controls
    with st.expander("Search & Filter Complaints", expanded=True):
        c1, c2, c3, c4 = st.columns([2.0, 1.5, 1.1, 1.2])
        with c1:
            search_text = st.text_input(
                "Search Reference or Description",
                placeholder="e.g., CP-001501 or streetlight",
                key="mgmt_search",
            )
        with c2:
            sel_depts = st.multiselect("Department", options=departments, key="mgmt_depts", placeholder="All")
        with c3:
            sel_wards = st.multiselect("Ward", options=list(WARDS), key="mgmt_wards", placeholder="All")
        with c4:
            sel_statuses = st.multiselect(
                "Status", options=list(VALID_STATUSES), key="mgmt_statuses", placeholder="All"
            )

        date_range = st.date_input(
            "Submission Date Range",
            value=(min_dt, max_dt),
            min_value=min_dt,
            max_value=max_dt,
            key="mgmt_date_range",
        )

    start_dt: datetime | None = None
    end_dt: datetime | None = None
    if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
        start_dt = datetime.combine(date_range[0], time.min)
        end_dt = datetime.combine(date_range[1], time.max)

    with get_session() as session:
        filtered_df = load_complaints_dataframe(
            session,
            start_date=start_dt,
            end_date=end_dt,
            departments=sel_depts or None,
            wards=sel_wards or None,
            statuses=sel_statuses or None,
            search_text=search_text,
        )

    if filtered_df.empty:
        st.warning("No complaints match your search or filter criteria.")
        return

    enriched = enrich_complaints_dataframe(filtered_df)
    display_df = pd.DataFrame(
        {
            "Complaint Reference": enriched["complaint_reference"],
            "Department": enriched["department"],
            "Category": enriched["category"],
            "Ward": enriched["ward"],
            "Submission Date": enriched["submitted_at"].map(lambda d: format_datetime(d)),
            "Status": enriched["status"],
            "Resolution Date": enriched["resolved_at"].map(lambda d: format_datetime(d)),
            "Complaint Age (d)": pd.to_numeric(enriched["age_days"], errors="coerce").round(1),
            "Source Type": enriched["source_type"],
        }
    )

    st.markdown(f'<div class="cp-section-title">Complaints ({len(display_df):,} matching)</div>', unsafe_allow_html=True)
    st.dataframe(display_df, use_container_width=True, hide_index=True, height=280)

    # Complaint selection
    ref_options = display_df["Complaint Reference"].tolist()
    preselected = st.session_state.get("mgmt_selected_ref")
    default_idx = ref_options.index(preselected) if preselected in ref_options else 0

    selected_ref = st.selectbox(
        "Select a Complaint to Inspect or Update",
        options=ref_options,
        index=default_idx,
        key="mgmt_ref_picker",
    )
    st.session_state["mgmt_selected_ref"] = selected_ref

    with get_session() as session:
        complaint = get_complaint_by_reference(session, selected_ref)
        if complaint is None:
            st.error("Selected complaint could not be loaded.")
            return
        history_rows = load_status_history_for_complaint(session, complaint.complaint_id)
        dept_name = complaint.department.department_name
        fb = complaint.feedback

    # Detail Panel
    sel_enriched_row = enriched[enriched["complaint_reference"] == selected_ref].iloc[0]
    age_val = pd.to_numeric(sel_enriched_row["age_days"], errors="coerce")
    age_label = "Resolution Duration" if complaint.status in RESOLVED_STATUSES else "Current Age"
    age_str = f"{age_val:.1f} days" if pd.notna(age_val) else "—"

    st.markdown('<div class="cp-section-title">Complaint Details</div>', unsafe_allow_html=True)
    st.markdown(
        f"""
        <div class="cp-detail-card">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.8rem;">
                <span style="font-size:1.25rem; font-weight:700; color:#142438;">{complaint.complaint_reference}</span>
                {status_badge_html(complaint.status)}
            </div>
            <div class="cp-detail-grid-4">
                <div><strong>Department</strong><br>{dept_name}</div>
                <div><strong>Category</strong><br>{complaint.category}</div>
                <div><strong>Ward</strong><br>{complaint.ward}</div>
                <div><strong>Source Type</strong><br>{complaint.source_type}</div>
                <div><strong>Submitted At</strong><br>{format_datetime(complaint.submitted_at)}</div>
                <div><strong>Resolved At</strong><br>{format_datetime(complaint.resolved_at)}</div>
                <div><strong>{age_label}</strong><br>{age_str}</div>
                <div><strong>Location</strong><br>{complaint.location_description or "—"}</div>
            </div>
            <hr style="margin:0.85rem 0; border-color:#E2E8F0;">
            <div><strong>Description:</strong> {mask_sensitive_text(complaint.description)}</div>
            <div style="margin-top:0.4rem;"><strong>Resolution Remarks:</strong> {mask_sensitive_text(complaint.resolution_remarks) or "—"}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_left, col_right = st.columns([1.1, 1.0])

    # Status Update Form
    with col_left:
        st.markdown('<div class="cp-section-title">Update Status</div>', unsafe_allow_html=True)
        allowed_next = list(ALLOWED_STATUS_TRANSITIONS.get(complaint.status, ()))
        if not allowed_next:
            st.info(f"Complaint **{complaint.complaint_reference}** is `Closed`. No further status transitions are permitted.")
        else:
            with st.form(f"status_form_{complaint.complaint_reference}"):
                new_status = st.selectbox("Next Status", options=allowed_next)
                remarks_label = (
                    "Resolution Remarks * (Required for Resolved)"
                    if "Resolved" in allowed_next
                    else "Change Remarks"
                )
                remarks = st.text_area(
                    remarks_label,
                    placeholder="Example: Streetlight repaired and functioning normally.",
                    height=90,
                )
                apply_btn = st.form_submit_button("Update Status", type="primary")

            if apply_btn:
                try:
                    with get_session() as session:
                        upd = update_complaint_status(
                            session,
                            complaint_reference=complaint.complaint_reference,
                            new_status=new_status,
                            remarks=remarks,
                        )
                    st.success(
                        f"Status updated: **{upd['previous_status']}** → **{upd['new_status']}** "
                        f"at {format_datetime(upd['changed_at'])}."
                    )
                    st.rerun()
                except ComplaintValidationError as exc:
                    st.error(str(exc))

        # Status History Table
        st.markdown('<div class="cp-section-title">Chronological Status History</div>', unsafe_allow_html=True)
        if history_rows:
            hist_df = pd.DataFrame(
                [
                    {
                        "Previous": r["previous_status"],
                        "New Status": r["new_status"],
                        "Remarks": r["change_remarks"],
                        "Timestamp": format_datetime(r["changed_at"]),
                    }
                    for r in history_rows
                ]
            )
            st.dataframe(hist_df, use_container_width=True, hide_index=True)
        else:
            st.caption("No status history recorded.")

    # Feedback & Sentiment Form
    with col_right:
        st.markdown('<div class="cp-section-title">Feedback & Sentiment Analysis</div>', unsafe_allow_html=True)
        if fb is not None:
            sent_color = (
                "#047857" if fb.sentiment_label == "Positive"
                else "#B91C1C" if fb.sentiment_label == "Negative"
                else "#334155"
            )
            st.markdown(
                f"""
                <div class="cp-detail-card">
                    <div><strong>Feedback Text:</strong> {mask_sensitive_text(fb.feedback_text)}</div>
                    <div style="margin-top:0.6rem;">
                        <strong>Sentiment:</strong>
                        <span style="color:{sent_color}; font-weight:700;">{fb.sentiment_label or "Unanalysed"}</span>
                        &nbsp;|&nbsp;
                        <strong>Polarity:</strong> {fb.sentiment_polarity if fb.sentiment_polarity is not None else "—"}
                    </div>
                    <div style="font-size:0.8rem; color:#64748B; margin-top:0.35rem;">
                        Recorded on {format_datetime(fb.created_at)} &nbsp;(TextBlob polarity scale: -1.0 to +1.0)
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.caption("One feedback record is permitted per complaint.")
        elif complaint.status not in RESOLVED_STATUSES:
            st.info(
                "Feedback can be submitted once the complaint reaches **Resolved** or **Closed** status."
            )
        else:
            with st.form(f"feedback_form_{complaint.complaint_reference}"):
                fb_input = st.text_area(
                    "Citizen Feedback",
                    placeholder="Example: The issue was resolved quickly and the repair was satisfactory.",
                    height=110,
                )
                save_fb = st.form_submit_button("Save Feedback & Analyse Sentiment", type="primary")
            if save_fb:
                try:
                    with get_session() as session:
                        fb_res = add_complaint_feedback(
                            session,
                            complaint_reference=complaint.complaint_reference,
                            feedback_text=fb_input,
                        )
                    st.success(
                        f"Feedback saved. Sentiment: **{fb_res['sentiment_label']}** "
                        f"(Polarity: {fb_res['sentiment_polarity']})."
                    )
                    st.rerun()
                except ComplaintValidationError as exc:
                    st.error(str(exc))
