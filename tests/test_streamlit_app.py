"""Streamlit AppTest smoke verification for startup, navigation, and forms."""

from __future__ import annotations

from streamlit.testing.v1 import AppTest

from civicpulse.config import PROJECT_ROOT


def test_app_starts_and_navigates_cleanly():
    app_path = str(PROJECT_ROOT / "app.py")
    at = AppTest.from_file(app_path, default_timeout=20)
    at.run()
    assert not at.exception, f"Unexpected exception on Overview: {at.exception}"

    # Verify all 6 navigation options render without raising exceptions
    for page_name in (
        "Register Complaint",
        "Complaint Management",
        "Data Import & Quality",
        "Audit & Analytics",
        "Reports & Exports",
        "Overview",
    ):
        at.sidebar.radio[0].set_value(page_name).run()
        assert not at.exception, f"Unexpected exception on {page_name}: {at.exception}"
