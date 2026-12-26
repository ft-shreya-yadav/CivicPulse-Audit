"""CivicPulse Audit — Main Streamlit Application Entry Point.

Run with:
    streamlit run app.py
"""

from __future__ import annotations

import streamlit as st

from civicpulse.config import (
    APP_NAME,
    APP_TAGLINE,
    APP_VERSION,
    ASSETS_DIR,
    SOURCE_SYNTHETIC,
)
from civicpulse.dashboard import render_dashboard_overview
from civicpulse.database import get_session, init_db
from civicpulse.repository import get_complaint_counts_by_source
from pages import (
    audit_analytics,
    complaint_management,
    data_import,
    register_complaint,
    reports,
)

NAV_PAGES: tuple[str, ...] = (
    "Overview",
    "Register Complaint",
    "Complaint Management",
    "Data Import & Quality",
    "Audit & Analytics",
    "Reports & Exports",
)


def _load_custom_css() -> None:
    """Inject modest, non-breaking civic-tech CSS from assets/style.css."""
    css_path = ASSETS_DIR / "style.css"
    if css_path.exists():
        st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)


def _render_sidebar() -> str:
    """Render sidebar navigation and persistent database metadata footer."""
    if "active_page" not in st.session_state or st.session_state["active_page"] not in NAV_PAGES:
        st.session_state["active_page"] = NAV_PAGES[0]

    # Allow programmatic redirects from buttons inside pages
    if "pending_page" in st.session_state:
        target = st.session_state.pop("pending_page")
        if target in NAV_PAGES:
            st.session_state["active_page"] = target

    with st.sidebar:
        st.markdown(
            f"""
            <div class="cp-sidebar-brand">
                <div class="cp-brand-mark" aria-hidden="true">
                    <svg width="40" height="40" viewBox="0 0 40 40" xmlns="http://www.w3.org/2000/svg">
                        <defs>
                            <linearGradient id="cpGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                                <stop offset="0%" stop-color="#142438"/>
                                <stop offset="100%" stop-color="#0D7377"/>
                            </linearGradient>
                        </defs>
                        <rect width="40" height="40" rx="9" fill="url(#cpGrad)"/>
                        <polyline points="6,23 13,23 16,13 21,28 25,18 28,23 34,23"
                                  fill="none" stroke="#FFFFFF" stroke-width="2.6"
                                  stroke-linecap="round" stroke-linejoin="round"/>
                        <circle cx="34" cy="23" r="2" fill="#5EEAD4"/>
                    </svg>
                </div>
                <div class="cp-brand-text">
                    <h2>{APP_NAME}</h2>
                    <span>{APP_TAGLINE}</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        selected_page = st.radio(
            "Navigation",
            options=NAV_PAGES,
            index=NAV_PAGES.index(st.session_state["active_page"]),
            key="active_page",
            label_visibility="collapsed",
        )

        st.markdown("---")
        with get_session() as session:
            counts = get_complaint_counts_by_source(session)

        demo_status = (
            f"Loaded ({counts.get(SOURCE_SYNTHETIC, 0):,})"
            if counts.get(SOURCE_SYNTHETIC, 0) > 0
            else "Not loaded"
        )
        st.markdown(
            f"""
            <div class="cp-sidebar-meta">
                <div><strong>Stored Records:</strong> {counts["total"]:,}</div>
                <div><strong>Demo Data:</strong> {demo_status}</div>
                <div><strong>Storage:</strong> SQLite (local)</div>
                <div><strong>Version:</strong> v{APP_VERSION}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    return selected_page


def main() -> None:
    """Configure Streamlit, initialize SQLite database, and dispatch active page."""
    st.set_page_config(
        page_title=f"{APP_NAME} — Municipal Complaint Analytics",
        page_icon="📊",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # Ensure database directory, tables, and default departments exist automatically.
    init_db()
    _load_custom_css()

    selected_page = _render_sidebar()

    if selected_page == "Overview":
        render_dashboard_overview()
    elif selected_page == "Register Complaint":
        register_complaint.render()
    elif selected_page == "Complaint Management":
        complaint_management.render()
    elif selected_page == "Data Import & Quality":
        data_import.render()
    elif selected_page == "Audit & Analytics":
        audit_analytics.render()
    elif selected_page == "Reports & Exports":
        reports.render()


if __name__ == "__main__":
    main()
