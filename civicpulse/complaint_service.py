"""Business logic for live complaint entry, status updates, and feedback.

All state mutations execute inside database transactions so complaint updates
and status history records remain strictly synchronized.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from civicpulse.config import (
    ALLOWED_STATUS_TRANSITIONS,
    DEPARTMENT_CATEGORIES,
    RESOLVED_STATUSES,
    SOURCE_MANUAL,
    WARDS,
)
from civicpulse.models import Complaint, Feedback, StatusHistory
from civicpulse.repository import (
    generate_next_reference,
    get_complaint_by_id,
    get_complaint_by_reference,
    get_department_by_name,
)
from civicpulse.sentiment import analyze_sentiment
from civicpulse.utils import clean_text, now_local


class ComplaintValidationError(ValueError):
    """Raised when user input fails complaint business validation."""


def register_complaint(
    session: Session,
    *,
    department_name: str,
    category: str,
    ward: str,
    description: str,
    location_description: str | None = None,
    submitted_at: datetime | None = None,
) -> dict[str, Any]:
    """Validate and persist a new manually entered civic complaint.

    Automatically assigns a unique ``CP-XXXXXX`` reference, records the
    submission timestamp, sets initial status to ``Open``, tags source as
    ``Manual Entry``, and inserts the initial ``StatusHistory`` entry inside
    one atomic transaction.
    """
    dept_clean = clean_text(department_name)
    cat_clean = clean_text(category)
    ward_clean = clean_text(ward)
    desc_clean = clean_text(description)
    loc_clean = clean_text(location_description) or None

    if not dept_clean:
        raise ComplaintValidationError("Please select a department.")
    department = get_department_by_name(session, dept_clean)
    if department is None:
        raise ComplaintValidationError(f"Unknown department: '{dept_clean}'.")

    if not cat_clean:
        raise ComplaintValidationError("Please select a complaint category.")
    valid_cats = DEPARTMENT_CATEGORIES.get(department.department_name, ())
    if valid_cats and cat_clean not in valid_cats:
        raise ComplaintValidationError(
            f"Category '{cat_clean}' does not belong to department '{department.department_name}'."
        )

    if not ward_clean:
        raise ComplaintValidationError("Please select a ward.")
    if ward_clean not in WARDS:
        raise ComplaintValidationError(f"Invalid ward identifier: '{ward_clean}'.")

    if len(desc_clean) < 10:
        raise ComplaintValidationError(
            "Complaint description must be at least 10 characters long and clearly describe the issue."
        )

    timestamp = submitted_at.replace(microsecond=0) if submitted_at else now_local()
    reference = generate_next_reference(session)

    complaint = Complaint(
        complaint_reference=reference,
        department_id=department.department_id,
        category=cat_clean,
        ward=ward_clean,
        description=desc_clean,
        location_description=loc_clean,
        submitted_at=timestamp,
        resolved_at=None,
        status="Open",
        resolution_remarks=None,
        source_type=SOURCE_MANUAL,
        import_batch_id=None,
        created_at=timestamp,
        updated_at=timestamp,
    )
    session.add(complaint)
    session.flush()  # Populate complaint.complaint_id before adding history.

    history = StatusHistory(
        complaint_id=complaint.complaint_id,
        previous_status=None,
        new_status="Open",
        change_remarks="Complaint registered via live entry form.",
        changed_at=timestamp,
    )
    session.add(history)
    session.commit()

    return {
        "complaint_id": complaint.complaint_id,
        "complaint_reference": complaint.complaint_reference,
        "department": department.department_name,
        "category": complaint.category,
        "ward": complaint.ward,
        "status": complaint.status,
        "submitted_at": complaint.submitted_at,
        "source_type": complaint.source_type,
    }


def update_complaint_status(
    session: Session,
    *,
    complaint_reference: str,
    new_status: str,
    remarks: str,
    changed_at: datetime | None = None,
) -> dict[str, Any]:
    """Validate and apply a status transition with an append-only history row.

    - Requires resolution remarks when moving to ``Resolved``.
    - Sets ``resolved_at`` when becoming ``Resolved`` and preserves it when
      later transitioning to ``Closed``.
    - Rejects duplicate (same-status) updates and disallowed transitions.
    """
    complaint = get_complaint_by_reference(session, complaint_reference)
    if complaint is None:
        raise ComplaintValidationError(f"Complaint '{complaint_reference}' was not found.")

    current_status = complaint.status
    target_status = clean_text(new_status)
    remarks_clean = clean_text(remarks)

    if target_status == current_status:
        raise ComplaintValidationError(
            f"Complaint {complaint.complaint_reference} is already in '{current_status}' status."
        )

    allowed = ALLOWED_STATUS_TRANSITIONS.get(current_status, ())
    if target_status not in allowed:
        if not allowed:
            raise ComplaintValidationError(
                f"Complaint {complaint.complaint_reference} is already Closed and cannot be changed further."
            )
        raise ComplaintValidationError(
            f"Transition from '{current_status}' to '{target_status}' is not allowed. "
            f"Allowed next statuses: {', '.join(allowed)}."
        )

    if target_status == "Resolved" and len(remarks_clean) < 5:
        raise ComplaintValidationError(
            "Resolution remarks (at least 5 characters) are required when marking a complaint Resolved."
        )

    change_ts = changed_at.replace(microsecond=0) if changed_at else now_local()
    if change_ts < complaint.submitted_at:
        raise ComplaintValidationError("Status change timestamp cannot precede the submission date.")

    if not remarks_clean:
        remarks_clean = f"Status updated from {current_status} to {target_status}."

    # Apply complaint update
    complaint.status = target_status
    complaint.updated_at = change_ts

    if target_status == "Resolved":
        complaint.resolved_at = change_ts
        complaint.resolution_remarks = remarks_clean
    elif target_status == "Closed":
        # Preserve existing resolved_at; only fill if somehow missing.
        if complaint.resolved_at is None:
            complaint.resolved_at = change_ts
        if not complaint.resolution_remarks:
            complaint.resolution_remarks = remarks_clean

    history = StatusHistory(
        complaint_id=complaint.complaint_id,
        previous_status=current_status,
        new_status=target_status,
        change_remarks=remarks_clean,
        changed_at=change_ts,
    )
    session.add(history)
    session.commit()

    return {
        "complaint_id": complaint.complaint_id,
        "complaint_reference": complaint.complaint_reference,
        "previous_status": current_status,
        "new_status": target_status,
        "resolved_at": complaint.resolved_at,
        "changed_at": change_ts,
        "remarks": remarks_clean,
    }


def add_complaint_feedback(
    session: Session,
    *,
    complaint_reference: str,
    feedback_text: str,
    created_at: datetime | None = None,
) -> dict[str, Any]:
    """Attach one feedback record with TextBlob sentiment to a resolved/closed complaint."""
    complaint = get_complaint_by_reference(session, complaint_reference)
    if complaint is None:
        raise ComplaintValidationError(f"Complaint '{complaint_reference}' was not found.")

    if complaint.status not in RESOLVED_STATUSES:
        raise ComplaintValidationError(
            "Feedback can only be recorded for Resolved or Closed complaints."
        )

    existing = get_complaint_by_id(session, complaint.complaint_id)
    if existing is not None and existing.feedback is not None:
        raise ComplaintValidationError(
            f"Feedback has already been submitted for {complaint.complaint_reference}. "
            "Only one feedback record per complaint is allowed."
        )

    text_clean = clean_text(feedback_text)
    if len(text_clean) < 5:
        raise ComplaintValidationError("Please enter meaningful feedback (at least 5 characters).")

    polarity, label = analyze_sentiment(text_clean)
    timestamp = created_at.replace(microsecond=0) if created_at else now_local()

    fb = Feedback(
        complaint_id=complaint.complaint_id,
        feedback_text=text_clean,
        sentiment_polarity=polarity,
        sentiment_label=label,
        created_at=timestamp,
    )
    session.add(fb)
    session.commit()

    return {
        "feedback_id": fb.feedback_id,
        "complaint_reference": complaint.complaint_reference,
        "feedback_text": fb.feedback_text,
        "sentiment_polarity": polarity,
        "sentiment_label": label,
        "created_at": timestamp,
    }
