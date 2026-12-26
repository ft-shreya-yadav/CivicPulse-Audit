"""Manual complaint entry, status workflow, history, and feedback tests."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from civicpulse.complaint_service import (
    ComplaintValidationError,
    add_complaint_feedback,
    register_complaint,
    update_complaint_status,
)
from civicpulse.repository import (
    get_complaint_by_reference,
    load_status_history_for_complaint,
)


def test_valid_manual_complaint_registration(db_session):
    res = register_complaint(
        db_session,
        department_name="Street Lighting",
        category="Streetlight Failure",
        ward="Ward 07",
        description="The streetlights near the main road have not been working for three days.",
        location_description="Near public garden",
    )
    assert res["complaint_reference"].startswith("CP-")
    assert res["status"] == "Open"
    assert res["source_type"] == "Manual Entry"
    assert isinstance(res["submitted_at"], datetime)

    saved = get_complaint_by_reference(db_session, res["complaint_reference"])
    assert saved is not None
    assert saved.resolved_at is None
    assert saved.location_description == "Near public garden"
    history = load_status_history_for_complaint(db_session, saved.complaint_id)
    assert len(history) == 1
    assert history[0]["previous_status"] == "—"
    assert history[0]["new_status"] == "Open"


@pytest.mark.parametrize(
    "dept,cat,ward,desc",
    [
        ("", "Potholes", "Ward 01", "Valid description length here."),
        ("Roads and Infrastructure", "", "Ward 01", "Valid description length here."),
        ("Roads and Infrastructure", "Potholes", "Invalid Ward", "Valid description length here."),
        ("Roads and Infrastructure", "Potholes", "Ward 01", "   "),
        ("Roads and Infrastructure", "Potholes", "Ward 01", "Too short"),
        ("Street Lighting", "Potholes", "Ward 01", "Mismatched department and category."),
    ],
)
def test_invalid_manual_complaints_rejected(db_session, dept, cat, ward, desc):
    with pytest.raises(ComplaintValidationError):
        register_complaint(
            db_session,
            department_name=dept,
            category=cat,
            ward=ward,
            description=desc,
        )


def test_full_status_lifecycle_and_history_preserved(db_session, created_complaint_ref):
    # Open -> In Progress
    t1 = datetime.now().replace(microsecond=0) + timedelta(minutes=1)
    update_complaint_status(
        db_session,
        complaint_reference=created_complaint_ref,
        new_status="In Progress",
        remarks="Assigned to field technician.",
        changed_at=t1,
    )

    # Reject duplicate transition
    with pytest.raises(ComplaintValidationError):
        update_complaint_status(
            db_session,
            complaint_reference=created_complaint_ref,
            new_status="In Progress",
            remarks="Duplicate update.",
        )

    # Reject Resolved without remarks
    with pytest.raises(ComplaintValidationError):
        update_complaint_status(
            db_session,
            complaint_reference=created_complaint_ref,
            new_status="Resolved",
            remarks="",
        )

    # In Progress -> Resolved
    t2 = t1 + timedelta(minutes=2)
    update_complaint_status(
        db_session,
        complaint_reference=created_complaint_ref,
        new_status="Resolved",
        remarks="Streetlight repaired and functioning normally.",
        changed_at=t2,
    )

    # Resolved -> Closed preserves resolved_at
    t3 = t2 + timedelta(minutes=2)
    update_complaint_status(
        db_session,
        complaint_reference=created_complaint_ref,
        new_status="Closed",
        remarks="Resolution confirmed.",
        changed_at=t3,
    )

    saved = get_complaint_by_reference(db_session, created_complaint_ref)
    assert saved is not None
    assert saved.status == "Closed"
    assert saved.resolved_at == t2  # Preserved!
    history = load_status_history_for_complaint(db_session, saved.complaint_id)
    assert [h["new_status"] for h in history] == ["Open", "In Progress", "Resolved", "Closed"]


def test_open_to_resolved_allowed_and_feedback_rules(db_session, created_complaint_ref):
    # Feedback disallowed while still Open
    with pytest.raises(ComplaintValidationError):
        add_complaint_feedback(
            db_session,
            complaint_reference=created_complaint_ref,
            feedback_text="Too early feedback.",
        )

    # Direct Open -> Resolved supported for demo
    update_complaint_status(
        db_session,
        complaint_reference=created_complaint_ref,
        new_status="Resolved",
        remarks="Quick fix completed immediately.",
    )
    fb = add_complaint_feedback(
        db_session,
        complaint_reference=created_complaint_ref,
        feedback_text="The repair was very satisfactory and quick.",
    )
    assert fb["sentiment_label"] == "Positive"

    # Duplicate feedback rejected
    with pytest.raises(ComplaintValidationError):
        add_complaint_feedback(
            db_session,
            complaint_reference=created_complaint_ref,
            feedback_text="Second duplicate feedback attempt.",
        )
