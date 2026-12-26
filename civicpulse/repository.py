"""Reusable database access (repository) functions for CivicPulse Audit.

Keeping queries in this module prevents SQL/ORM code from leaking into the
Streamlit interface and ensures all modules read consistent data.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from civicpulse.config import (
    SOURCE_CSV_IMPORT,
    SOURCE_MANUAL,
    SOURCE_SYNTHETIC,
)
from civicpulse.models import (
    Complaint,
    Department,
    Feedback,
    ImportBatch,
    StatusHistory,
)
from civicpulse.utils import extract_reference_number, format_complaint_reference


def list_departments(session: Session) -> list[Department]:
    """Return all departments ordered by department_id."""
    stmt = select(Department).order_by(Department.department_id.asc())
    return list(session.scalars(stmt).all())


def get_department_map(session: Session) -> dict[str, int]:
    """Return a mapping of department_name -> department_id."""
    return {d.department_name: d.department_id for d in list_departments(session)}


def get_department_by_name(session: Session, name: str) -> Department | None:
    """Look up a department by exact name (case-insensitive fallback)."""
    dept = session.scalar(
        select(Department).where(func.lower(Department.department_name) == name.strip().lower())
    )
    return dept


def get_existing_references(session: Session) -> set[str]:
    """Return a set of all stored complaint references (uppercase normalized)."""
    rows = session.scalars(select(Complaint.complaint_reference)).all()
    return {ref.strip().upper() for ref in rows}


def generate_next_reference(session: Session) -> str:
    """Generate the next unique sequential ``CP-XXXXXX`` complaint reference.

    Scans existing references so it never collides even after bulk historical
    imports or non-contiguous sequences.
    """
    existing = get_existing_references(session)
    max_num = 0
    for ref in existing:
        num = extract_reference_number(ref)
        if num is not None and num > max_num:
            max_num = num

    candidate_num = max_num + 1
    while format_complaint_reference(candidate_num).upper() in existing:
        candidate_num += 1
    return format_complaint_reference(candidate_num)


def get_complaint_by_reference(session: Session, reference: str) -> Complaint | None:
    """Fetch a single complaint with related department, history, and feedback."""
    stmt = (
        select(Complaint)
        .options(
            joinedload(Complaint.department),
            joinedload(Complaint.status_history),
            joinedload(Complaint.feedback),
            joinedload(Complaint.import_batch),
        )
        .where(func.upper(Complaint.complaint_reference) == reference.strip().upper())
    )
    return session.scalars(stmt).unique().first()


def get_complaint_by_id(session: Session, complaint_id: int) -> Complaint | None:
    """Fetch a single complaint by primary key with related records."""
    stmt = (
        select(Complaint)
        .options(
            joinedload(Complaint.department),
            joinedload(Complaint.status_history),
            joinedload(Complaint.feedback),
            joinedload(Complaint.import_batch),
        )
        .where(Complaint.complaint_id == complaint_id)
    )
    return session.scalars(stmt).unique().first()


def get_complaint_counts_by_source(session: Session) -> dict[str, int]:
    """Return complaint counts broken down by source_type plus total."""
    rows = session.execute(
        select(Complaint.source_type, func.count(Complaint.complaint_id)).group_by(
            Complaint.source_type
        )
    ).all()
    counts = {
        SOURCE_SYNTHETIC: 0,
        SOURCE_MANUAL: 0,
        SOURCE_CSV_IMPORT: 0,
    }
    for source_type, count in rows:
        counts[source_type] = int(count)
    counts["total"] = sum(counts.values())
    return counts


def get_total_complaint_count(session: Session) -> int:
    """Return total number of complaints stored in the database."""
    result = session.scalar(select(func.count(Complaint.complaint_id)))
    return int(result or 0)


def get_import_batches(session: Session) -> list[ImportBatch]:
    """Return all import batch logs, newest first."""
    stmt = select(ImportBatch).order_by(ImportBatch.imported_at.desc(), ImportBatch.batch_id.desc())
    return list(session.scalars(stmt).all())


def find_import_batch_by_hash(session: Session, file_hash: str) -> ImportBatch | None:
    """Return an existing import batch matching the given SHA-256 hash, if any."""
    stmt = (
        select(ImportBatch)
        .where(ImportBatch.file_hash == file_hash)
        .order_by(ImportBatch.imported_at.desc())
    )
    return session.scalars(stmt).first()


def load_complaints_dataframe(
    session: Session,
    *,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    departments: list[str] | None = None,
    wards: list[str] | None = None,
    statuses: list[str] | None = None,
    search_text: str | None = None,
) -> pd.DataFrame:
    """Load complaints joined with department and feedback into a Pandas DataFrame.

    Filters are optional and applied cleanly in SQL where practical so every
    module works off one consistent tabular schema.
    """
    stmt = (
        select(
            Complaint.complaint_id,
            Complaint.complaint_reference,
            Department.department_name.label("department"),
            Complaint.department_id,
            Complaint.category,
            Complaint.ward,
            Complaint.description,
            Complaint.location_description,
            Complaint.submitted_at,
            Complaint.resolved_at,
            Complaint.status,
            Complaint.resolution_remarks,
            Complaint.source_type,
            Complaint.import_batch_id,
            Complaint.created_at,
            Complaint.updated_at,
            Feedback.feedback_text,
            Feedback.sentiment_polarity,
            Feedback.sentiment_label,
            Feedback.created_at.label("feedback_created_at"),
        )
        .join(Department, Complaint.department_id == Department.department_id)
        .outerjoin(Feedback, Complaint.complaint_id == Feedback.complaint_id)
    )

    if start_date is not None:
        stmt = stmt.where(Complaint.submitted_at >= start_date)
    if end_date is not None:
        stmt = stmt.where(Complaint.submitted_at <= end_date)
    if departments:
        stmt = stmt.where(Department.department_name.in_(departments))
    if wards:
        stmt = stmt.where(Complaint.ward.in_(wards))
    if statuses:
        stmt = stmt.where(Complaint.status.in_(statuses))

    stmt = stmt.order_by(Complaint.submitted_at.desc(), Complaint.complaint_id.desc())
    rows = session.execute(stmt).mappings().all()

    columns = [
        "complaint_id",
        "complaint_reference",
        "department",
        "department_id",
        "category",
        "ward",
        "description",
        "location_description",
        "submitted_at",
        "resolved_at",
        "status",
        "resolution_remarks",
        "source_type",
        "import_batch_id",
        "created_at",
        "updated_at",
        "feedback_text",
        "sentiment_polarity",
        "sentiment_label",
        "feedback_created_at",
    ]
    if not rows:
        return pd.DataFrame(columns=columns)

    df = pd.DataFrame([dict(r) for r in rows])
    df["submitted_at"] = pd.to_datetime(df["submitted_at"], errors="coerce")
    df["resolved_at"] = pd.to_datetime(df["resolved_at"], errors="coerce")
    df["created_at"] = pd.to_datetime(df["created_at"], errors="coerce")
    df["updated_at"] = pd.to_datetime(df["updated_at"], errors="coerce")

    if search_text and search_text.strip():
        needle = search_text.strip().lower()
        mask = (
            df["complaint_reference"].fillna("").str.lower().str.contains(needle, regex=False)
            | df["description"].fillna("").str.lower().str.contains(needle, regex=False)
            | df["category"].fillna("").str.lower().str.contains(needle, regex=False)
        )
        df = df.loc[mask].reset_index(drop=True)

    return df


def load_status_history_for_complaint(session: Session, complaint_id: int) -> list[dict[str, Any]]:
    """Return chronological status history entries for a given complaint."""
    stmt = (
        select(StatusHistory)
        .where(StatusHistory.complaint_id == complaint_id)
        .order_by(StatusHistory.changed_at.asc(), StatusHistory.history_id.asc())
    )
    entries = session.scalars(stmt).all()
    return [
        {
            "history_id": e.history_id,
            "previous_status": e.previous_status or "—",
            "new_status": e.new_status,
            "change_remarks": e.change_remarks,
            "changed_at": e.changed_at,
        }
        for e in entries
    ]


def load_import_batches_dataframe(session: Session) -> pd.DataFrame:
    """Return all import batch history rows as a Pandas DataFrame."""
    batches = get_import_batches(session)
    if not batches:
        return pd.DataFrame(
            columns=[
                "batch_id",
                "original_filename",
                "imported_at",
                "total_rows",
                "accepted_rows",
                "rejected_rows",
                "import_status",
                "file_hash",
            ]
        )
    return pd.DataFrame(
        [
            {
                "batch_id": b.batch_id,
                "original_filename": b.original_filename,
                "imported_at": b.imported_at,
                "total_rows": b.total_rows,
                "accepted_rows": b.accepted_rows,
                "rejected_rows": b.rejected_rows,
                "import_status": b.import_status,
                "file_hash": b.file_hash,
            }
            for b in batches
        ]
    )
