"""Database initialization, relationships, uniqueness, and persistence tests."""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError

from civicpulse.complaint_service import (
    add_complaint_feedback,
    register_complaint,
    update_complaint_status,
)
from civicpulse.config import DEPARTMENTS
from civicpulse.database import create_db_engine, init_db, make_session_factory
from civicpulse.models import Complaint
from civicpulse.repository import (
    generate_next_reference,
    get_complaint_by_reference,
    list_departments,
    load_status_history_for_complaint,
)


def test_departments_seeded_idempotently(db_engine, db_session):
    depts = list_departments(db_session)
    assert len(depts) == len(DEPARTMENTS)
    # Re-running init_db must not duplicate departments
    init_db(db_engine)
    assert len(list_departments(db_session)) == len(DEPARTMENTS)


def test_unique_complaint_reference_enforced(db_session):
    from civicpulse.utils import now_local

    depts = list_departments(db_session)
    ts = now_local()
    c1 = Complaint(
        complaint_reference="CP-100001",
        department_id=depts[0].department_id,
        category="Potholes",
        ward="Ward 01",
        description="Test pothole complaint description.",
        submitted_at=ts,
        status="Open",
        source_type="Manual Entry",
    )
    c2 = Complaint(
        complaint_reference="CP-100001",
        department_id=depts[0].department_id,
        category="Potholes",
        ward="Ward 02",
        description="Duplicate reference test description.",
        submitted_at=ts,
        status="Open",
        source_type="Manual Entry",
    )
    db_session.add(c1)
    db_session.commit()
    db_session.add(c2)
    try:
        db_session.commit()
        assert False, "Expected IntegrityError for duplicate complaint_reference"
    except IntegrityError as exc:
        assert "complaint_reference" in str(exc) or "UNIQUE" in str(exc)
        db_session.rollback()


def test_generate_next_reference_avoids_collisions(db_session):
    first = generate_next_reference(db_session)
    assert first == "CP-000001"
    register_complaint(
        db_session,
        department_name="Water Supply",
        category="Water Leakage",
        ward="Ward 03",
        description="Major water leak outside the community hall.",
    )
    assert generate_next_reference(db_session) == "CP-000002"


def test_persistence_across_sessions(temp_db_path):
    engine1 = create_db_engine(f"sqlite:///{temp_db_path.as_posix()}")
    init_db(engine1)
    factory1 = make_session_factory(engine1)
    with factory1() as s1:
        created = register_complaint(
            s1,
            department_name="Street Lighting",
            category="Streetlight Failure",
            ward="Ward 07",
            description="Three streetlights off near the central park gate.",
        )
        ref = created["complaint_reference"]
        update_complaint_status(
            s1,
            complaint_reference=ref,
            new_status="Resolved",
            remarks="Faulty wiring repaired and tested.",
        )
        add_complaint_feedback(
            s1,
            complaint_reference=ref,
            feedback_text="The issue was resolved quickly and nicely.",
        )
    engine1.dispose()

    # Open a brand-new engine & session pointing at the same SQLite file
    engine2 = create_db_engine(f"sqlite:///{temp_db_path.as_posix()}")
    factory2 = make_session_factory(engine2)
    with factory2() as s2:
        saved = get_complaint_by_reference(s2, ref)
        assert saved is not None
        assert saved.status == "Resolved"
        assert saved.resolved_at is not None
        assert saved.feedback is not None
        assert saved.feedback.sentiment_label == "Positive"
        history = load_status_history_for_complaint(s2, saved.complaint_id)
        assert [h["new_status"] for h in history] == ["Open", "Resolved"]
    engine2.dispose()
