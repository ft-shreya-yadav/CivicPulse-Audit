"""Shared Pytest fixtures using isolated temporary SQLite databases."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from civicpulse.complaint_service import register_complaint
from civicpulse.database import create_db_engine, init_db, make_session_factory


@pytest.fixture()
def temp_db_path(tmp_path: Path) -> Path:
    """Provide an isolated SQLite file path per test."""
    return tmp_path / "test_civicpulse.db"


@pytest.fixture()
def db_engine(temp_db_path: Path):
    """Initialize a fresh temporary SQLite engine with schema and departments."""
    engine = create_db_engine(f"sqlite:///{temp_db_path.as_posix()}")
    init_db(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session_factory(db_engine):
    """Return a SQLAlchemy session factory bound to the temporary test DB."""
    return make_session_factory(db_engine)


@pytest.fixture()
def db_session(db_session_factory):
    """Yield a clean SQLAlchemy session bound to the temporary test DB."""
    with db_session_factory() as session:
        yield session


@pytest.fixture()
def sample_complaints_df() -> pd.DataFrame:
    """Provide a deterministic synthetic complaints DataFrame for analytics/NLP tests."""
    ref_date = datetime(2026, 6, 15, 12, 0, 0)
    rows = [
        # Resolved complaints with varied resolution times + one clear outlier (60 days)
        {
            "complaint_reference": "CP-000001",
            "department": "Street Lighting",
            "category": "Streetlight Failure",
            "ward": "Ward 01",
            "description": "Dark unlit road because streetlight pole stopped working at night.",
            "location_description": "Main square",
            "submitted_at": ref_date - timedelta(days=40),
            "resolved_at": ref_date - timedelta(days=38),
            "status": "Resolved",
            "resolution_remarks": "Bulb replaced.",
            "source_type": "Synthetic Dataset",
            "feedback_text": "The issue was resolved quickly and service was excellent.",
            "sentiment_polarity": 0.6667,
            "sentiment_label": "Positive",
        },
        {
            "complaint_reference": "CP-000002",
            "department": "Street Lighting",
            "category": "Streetlight Failure",
            "ward": "Ward 02",
            "description": "Streetlight flickering near the bus stop.",
            "location_description": "Bus stop",
            "submitted_at": ref_date - timedelta(days=35),
            "resolved_at": ref_date - timedelta(days=32),
            "status": "Closed",
            "resolution_remarks": "Driver repaired.",
            "source_type": "Synthetic Dataset",
            "feedback_text": "Work was done after follow up.",
            "sentiment_polarity": 0.0,
            "sentiment_label": "Neutral",
        },
        {
            "complaint_reference": "CP-000003",
            "department": "Water Supply",
            "category": "Water Leakage",
            "ward": "Ward 03",
            "description": "Water pipeline leaking continuously along the market lane.",
            "location_description": "Market lane",
            "submitted_at": ref_date - timedelta(days=30),
            "resolved_at": ref_date - timedelta(days=26),
            "status": "Resolved",
            "resolution_remarks": "Valve tightened.",
            "source_type": "Synthetic Dataset",
            "feedback_text": "Good repair team.",
            "sentiment_polarity": 0.7,
            "sentiment_label": "Positive",
        },
        {
            "complaint_reference": "CP-000004",
            "department": "Water Supply",
            "category": "Water Leakage",
            "ward": "Ward 03",
            "description": "Drinking water supply pipe burst near school gate.",
            "location_description": "School gate",
            "submitted_at": ref_date - timedelta(days=28),
            "resolved_at": ref_date - timedelta(days=23),
            "status": "Closed",
            "resolution_remarks": "Pipe replaced.",
            "source_type": "CSV Import",
            "feedback_text": "The repair took slightly long but works.",
            "sentiment_polarity": -0.05,
            "sentiment_label": "Neutral",
        },
        {
            "complaint_reference": "CP-000005",
            "department": "Drainage and Sewerage",
            "category": "Sewage Overflow",
            "ward": "Ward 04",
            "description": "Heavy sewage overflow flooding residential road entrance.",
            "location_description": "Block A",
            "submitted_at": ref_date - timedelta(days=90),
            "resolved_at": ref_date - timedelta(days=30),  # 60-day outlier!
            "status": "Resolved",
            "resolution_remarks": "Major line flushed.",
            "source_type": "Synthetic Dataset",
            "feedback_text": "Terrible delay and very poor response time.",
            "sentiment_polarity": -0.76,
            "sentiment_label": "Negative",
        },
        {
            "complaint_reference": "CP-000006",
            "department": "Roads and Infrastructure",
            "category": "Potholes",
            "ward": "Ward 05",
            "description": "Large pothole slowing down morning traffic.",
            "location_description": "Junction 2",
            "submitted_at": ref_date - timedelta(days=25),
            "resolved_at": ref_date - timedelta(days=20),
            "status": "Closed",
            "resolution_remarks": "Patched asphalt.",
            "source_type": "Manual Entry",
            "feedback_text": None,
            "sentiment_polarity": None,
            "sentiment_label": None,
        },
        {
            "complaint_reference": "CP-000007",
            "department": "Parks and Gardens",
            "category": "Park Maintenance",
            "ward": "Ward 06",
            "description": "Garden bench loose near walking path.",
            "location_description": "East Park",
            "submitted_at": ref_date - timedelta(days=20),
            "resolved_at": ref_date - timedelta(days=17),
            "status": "Resolved",
            "resolution_remarks": "Bench bolted down.",
            "source_type": "Synthetic Dataset",
            "feedback_text": "Very clean and fast fix.",
            "sentiment_polarity": 0.34,
            "sentiment_label": "Positive",
        },
        # Active complaints (including overdue and similar ward/category cluster)
        {
            "complaint_reference": "CP-000008",
            "department": "Drainage and Sewerage",
            "category": "Sewage Overflow",
            "ward": "Ward 07",
            "description": "Severe sewage overflow outside apartment complex.",
            "location_description": "Apartment Gate",
            "submitted_at": ref_date - timedelta(days=22),  # overdue by 15 days
            "resolved_at": pd.NaT,
            "status": "Open",
            "resolution_remarks": None,
            "source_type": "Manual Entry",
            "feedback_text": "Very frustrating and terrible delay.",
            "sentiment_polarity": -0.75,
            "sentiment_label": "Negative",
        },
        {
            "complaint_reference": "CP-000009",
            "department": "Drainage and Sewerage",
            "category": "Sewage Overflow",
            "ward": "Ward 07",
            "description": "Drain chamber overflowing sewage across footpath.",
            "location_description": "Lane 3",
            "submitted_at": ref_date - timedelta(days=10),  # overdue by 3 days
            "resolved_at": pd.NaT,
            "status": "In Progress",
            "resolution_remarks": None,
            "source_type": "Synthetic Dataset",
            "feedback_text": None,
            "sentiment_polarity": None,
            "sentiment_label": None,
        },
        {
            "complaint_reference": "CP-000010",
            "department": "Parks and Gardens",
            "category": "Overgrown Vegetation",
            "ward": "Ward 09",
            "description": "Wild bushes need trimming beside the park corner.",
            "location_description": "Corner fence",
            "submitted_at": ref_date - timedelta(days=1),  # fresh, not overdue
            "resolved_at": pd.NaT,
            "status": "Open",
            "resolution_remarks": None,
            "source_type": "Manual Entry",
            "feedback_text": None,
            "sentiment_polarity": None,
            "sentiment_label": None,
        },
    ]
    return pd.DataFrame(rows)


@pytest.fixture()
def created_complaint_ref(db_session):
    """Create and return the reference of a single open complaint."""
    res = register_complaint(
        db_session,
        department_name="Street Lighting",
        category="Streetlight Failure",
        ward="Ward 07",
        description="The streetlights near the main road have not been working for three days.",
    )
    return res["complaint_reference"]
