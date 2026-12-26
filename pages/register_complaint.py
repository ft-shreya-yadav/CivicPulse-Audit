"""Module 2 — Register New Civic Complaint (Live Data Entry)."""

from __future__ import annotations

import streamlit as st

from civicpulse.complaint_service import ComplaintValidationError, register_complaint
from civicpulse.config import DEPARTMENT_CATEGORIES, WARDS
from civicpulse.database import get_session
from civicpulse.repository import list_departments
from civicpulse.utils import format_datetime


def render() -> None:
    """Render the live civic complaint registration form."""
    st.markdown(
        """
        <div class="cp-hero">
            <h1>Register New Civic Complaint</h1>
            <p>Submit a live complaint directly into the local SQLite database with automatic reference generation.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with get_session() as session:
        departments = [d.department_name for d in list_departments(session)]

    if not departments:
        st.error("No departments found in the database. Please restart the application to seed defaults.")
        return

    # Keep department selection outside st.form so the dependent Category dropdown updates immediately.
    col_dept, col_cat, col_ward = st.columns([1.45, 1.35, 0.9])
    with col_dept:
        selected_dept = st.selectbox(
            "Department *",
            options=departments,
            key="reg_department",
            help="Select the municipal department responsible for this issue.",
        )

    categories = list(DEPARTMENT_CATEGORIES.get(selected_dept, ()))
    with col_cat:
        selected_cat = st.selectbox(
            "Complaint Category *",
            options=categories,
            key="reg_category",
            help="Available categories update automatically based on the selected department.",
        )
    with col_ward:
        selected_ward = st.selectbox(
            "Ward *",
            options=list(WARDS),
            index=6,  # Defaults to Ward 07
            key="reg_ward",
            help="Fictional municipal ward identifier (Ward 01 to Ward 25).",
        )

    # Clear form inputs cleanly on the rerun AFTER a successful submission.
    if st.session_state.pop("reg_clear_fields", False):
        st.session_state["reg_description"] = ""
        st.session_state["reg_location"] = ""

    with st.form("register_complaint_form", clear_on_submit=False):
        description = st.text_area(
            "Complaint Description *",
            height=130,
            key="reg_description",
            placeholder="Example: The streetlights near the main road have not been working for three days.",
            help="Describe the civic issue clearly (minimum 10 characters).",
        )
        location_desc = st.text_input(
            "Location Description (Optional)",
            key="reg_location",
            placeholder="Example: Near the public garden, main road.",
            help="Optional landmark to help field teams locate the problem.",
        )

        submit_col, _ = st.columns([1.4, 2.6])
        with submit_col:
            submitted = st.form_submit_button(
                "Submit Complaint",
                type="primary",
                use_container_width=True,
            )

    if submitted:
        # Guard against accidental duplicate submission caused by rapid rerun
        submission_fingerprint = (
            selected_dept,
            selected_cat,
            selected_ward,
            description.strip(),
            location_desc.strip(),
        )
        if st.session_state.get("reg_last_fingerprint") == submission_fingerprint:
            st.warning(
                "This exact complaint was just submitted. Modify the description to register a new complaint."
            )
        else:
            try:
                with get_session() as session:
                    result = register_complaint(
                        session,
                        department_name=selected_dept,
                        category=selected_cat,
                        ward=selected_ward,
                        description=description,
                        location_description=location_desc,
                    )
                st.session_state["reg_last_fingerprint"] = submission_fingerprint
                st.session_state["reg_last_created"] = result
                st.session_state["reg_clear_fields"] = True
                st.rerun()
            except ComplaintValidationError as exc:
                st.error(str(exc))
            except Exception as exc:
                st.error(f"Unable to save complaint due to an unexpected error: {exc}")

    # Display confirmation panel for the most recently registered complaint
    last_created = st.session_state.get("reg_last_created")
    if last_created:
        st.success("Complaint registered successfully.")
        st.markdown(
            f"""
            <div class="cp-detail-card">
                <div class="cp-detail-grid-3">
                    <div><strong>Complaint Reference</strong><br><span style="font-size:1.15rem; color:#0D7377; font-weight:700;">{last_created['complaint_reference']}</span></div>
                    <div><strong>Status</strong><br><span class="cp-badge cp-badge-open">{last_created['status']}</span></div>
                    <div><strong>Submitted At</strong><br>{format_datetime(last_created['submitted_at'])}</div>
                    <div><strong>Department</strong><br>{last_created['department']}</div>
                    <div><strong>Category</strong><br>{last_created['category']}</div>
                    <div><strong>Ward</strong><br>{last_created['ward']}</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        nav_col1, nav_col2 = st.columns(2)
        with nav_col1:
            if st.button("View in Complaint Management", type="primary", use_container_width=True):
                st.session_state["mgmt_selected_ref"] = last_created["complaint_reference"]
                st.session_state["pending_page"] = "Complaint Management"
                st.rerun()
        with nav_col2:
            if st.button("Clear Confirmation", use_container_width=True):
                st.session_state.pop("reg_last_created", None)
                st.session_state.pop("reg_last_fingerprint", None)
                st.rerun()

    st.caption(
        "This is a local academic complaint-entry interface (no login required). "
        "Every submitted complaint is stored permanently in `database/civicpulse.db` with an initial `Open` history entry."
    )
