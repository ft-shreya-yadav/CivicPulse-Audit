"""Dataset validation, duplicate detection, and transactional DB ingestion."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from civicpulse.config import (
    ACTIVE_STATUSES,
    REQUIRED_IMPORT_COLUMNS,
    RESOLVED_STATUSES,
    SOURCE_CSV_IMPORT,
    VALID_STATUSES,
)
from civicpulse.models import Complaint, Feedback, ImportBatch, StatusHistory
from civicpulse.preprocessing import normalize_ward_label, standardize_dataframe
from civicpulse.repository import (
    find_import_batch_by_hash,
    get_department_map,
    get_existing_references,
)
from civicpulse.sentiment import analyze_sentiment
from civicpulse.utils import clean_text, compute_sha256, now_local, parse_datetime


@dataclass
class ValidationResult:
    """Result of validating an uploaded dataset prior to database insertion."""

    filename: str
    file_hash: str
    total_rows: int
    detected_columns: list[str]
    missing_columns: list[str]
    accepted_records: list[dict[str, Any]] = field(default_factory=list)
    validation_summary: pd.DataFrame = field(default_factory=pd.DataFrame)
    already_imported_batch: dict[str, Any] | None = None

    @property
    def accepted_rows(self) -> int:
        return len(self.accepted_records)

    @property
    def rejected_rows(self) -> int:
        return self.total_rows - self.accepted_rows


def validate_import_dataframe(
    session: Session,
    df: pd.DataFrame,
    *,
    filename: str,
    file_bytes: bytes,
    source_type: str = SOURCE_CSV_IMPORT,
) -> ValidationResult:
    """Validate every row of a standardized complaint DataFrame without writing to DB."""
    standardized = standardize_dataframe(df)
    file_hash = compute_sha256(file_bytes)
    detected_columns = list(standardized.columns)
    missing_columns = [c for c in REQUIRED_IMPORT_COLUMNS if c not in detected_columns]

    existing_batch = find_import_batch_by_hash(session, file_hash)
    batch_warning = None
    if existing_batch is not None:
        batch_warning = {
            "batch_id": existing_batch.batch_id,
            "original_filename": existing_batch.original_filename,
            "imported_at": existing_batch.imported_at,
            "accepted_rows": existing_batch.accepted_rows,
        }

    # If required columns are missing, mark all rows rejected cleanly.
    if missing_columns:
        summary_rows = [
            {
                "row_number": idx + 1,
                "complaint_reference": standardized.iloc[idx].get("complaint_reference", "")
                if "complaint_reference" in standardized.columns
                else "",
                "validation_result": "Rejected",
                "rejection_reason": f"Missing required column(s): {', '.join(missing_columns)}",
            }
            for idx in range(len(standardized))
        ]
        return ValidationResult(
            filename=filename,
            file_hash=file_hash,
            total_rows=len(standardized),
            detected_columns=detected_columns,
            missing_columns=missing_columns,
            accepted_records=[],
            validation_summary=pd.DataFrame(
                summary_rows,
                columns=["row_number", "complaint_reference", "validation_result", "rejection_reason"],
            ),
            already_imported_batch=batch_warning,
        )

    dept_map = get_department_map(session)
    dept_lookup = {name.lower(): (name, dept_id) for name, dept_id in dept_map.items()}
    status_lookup = {s.lower(): s for s in VALID_STATUSES}
    existing_refs = get_existing_references(session)
    seen_in_file: set[str] = set()
    now_ts = now_local()

    accepted: list[dict[str, Any]] = []
    summary_rows = []

    for idx in range(len(standardized)):
        row = standardized.iloc[idx]
        row_num = idx + 1
        reasons: list[str] = []

        ref = clean_text(row.get("complaint_reference")).upper()
        dept_raw = clean_text(row.get("department"))
        category = clean_text(row.get("category"))
        ward = normalize_ward_label(row.get("ward"))
        description = clean_text(row.get("description"))
        location_desc = clean_text(row.get("location_description")) or None
        status_raw = clean_text(row.get("status"))
        res_remarks = clean_text(row.get("resolution_remarks")) or None
        feedback_text = clean_text(row.get("feedback_text")) or None

        # Reference checks
        if not ref:
            reasons.append("Missing complaint_reference")
        elif ref in existing_refs:
            reasons.append(f"Duplicate complaint_reference already in database ({ref})")
        elif ref in seen_in_file:
            reasons.append(f"Duplicate complaint_reference repeated within file ({ref})")

        # Department check
        dept_match = dept_lookup.get(dept_raw.lower())
        if not dept_raw:
            reasons.append("Missing department")
        elif dept_match is None:
            reasons.append(f"Invalid department '{dept_raw}'")

        # Required text fields
        if not category:
            reasons.append("Missing category")
        if not ward:
            reasons.append("Missing ward")
        if not description:
            reasons.append("Missing description")

        # Status check
        status_canonical = status_lookup.get(status_raw.lower())
        if not status_raw:
            reasons.append("Missing status")
        elif status_canonical is None:
            reasons.append(f"Invalid status '{status_raw}' (expected one of {', '.join(VALID_STATUSES)})")

        # Date parsing
        submitted_at: datetime | None = None
        resolved_at: datetime | None = None
        try:
            submitted_at = parse_datetime(row.get("submitted_at"))
            if submitted_at is None:
                reasons.append("Missing submitted_at")
        except ValueError as exc:
            reasons.append(f"Invalid submitted_at ({exc})")

        try:
            resolved_at = parse_datetime(row.get("resolved_at"))
        except ValueError as exc:
            reasons.append(f"Invalid resolved_at ({exc})")

        # Cross-field date consistency
        if submitted_at is not None and resolved_at is not None and resolved_at < submitted_at:
            reasons.append("resolved_at precedes submitted_at")

        if status_canonical in RESOLVED_STATUSES and resolved_at is None:
            reasons.append(f"Status '{status_canonical}' requires a valid resolved_at date")

        if status_canonical in ACTIVE_STATUSES and resolved_at is not None:
            reasons.append(f"Active status '{status_canonical}' cannot have a resolved_at date")

        if submitted_at is not None and submitted_at > now_ts:
            reasons.append("submitted_at cannot be in the future")

        if resolved_at is not None and resolved_at > now_ts:
            reasons.append("resolved_at cannot be in the future")

        if reasons:
            summary_rows.append(
                {
                    "row_number": row_num,
                    "complaint_reference": ref,
                    "validation_result": "Rejected",
                    "rejection_reason": "; ".join(reasons),
                }
            )
            continue

        assert dept_match is not None and status_canonical is not None and submitted_at is not None
        seen_in_file.add(ref)

        accepted.append(
            {
                "complaint_reference": ref,
                "department_id": dept_match[1],
                "department_name": dept_match[0],
                "category": category,
                "ward": ward,
                "description": description,
                "location_description": location_desc,
                "submitted_at": submitted_at,
                "resolved_at": resolved_at,
                "status": status_canonical,
                "resolution_remarks": res_remarks,
                "feedback_text": feedback_text,
                "source_type": source_type,
            }
        )
        summary_rows.append(
            {
                "row_number": row_num,
                "complaint_reference": ref,
                "validation_result": "Accepted",
                "rejection_reason": "",
            }
        )

    summary_df = pd.DataFrame(
        summary_rows,
        columns=["row_number", "complaint_reference", "validation_result", "rejection_reason"],
    )
    return ValidationResult(
        filename=filename,
        file_hash=file_hash,
        total_rows=len(standardized),
        detected_columns=detected_columns,
        missing_columns=[],
        accepted_records=accepted,
        validation_summary=summary_df,
        already_imported_batch=batch_warning,
    )


def commit_import_batch(
    session: Session,
    validation: ValidationResult,
    *,
    source_type: str = SOURCE_CSV_IMPORT,
) -> ImportBatch:
    """Persist validated records, initial/terminal status histories, feedback, and batch log."""
    now_ts = now_local()
    if validation.accepted_rows == 0:
        import_status = "Rejected"
    elif validation.rejected_rows > 0:
        import_status = "Partial"
    else:
        import_status = "Completed"

    batch = ImportBatch(
        original_filename=validation.filename,
        imported_at=now_ts,
        total_rows=validation.total_rows,
        accepted_rows=validation.accepted_rows,
        rejected_rows=validation.rejected_rows,
        import_status=import_status,
        file_hash=validation.file_hash,
    )
    session.add(batch)
    session.flush()

    for rec in validation.accepted_records:
        complaint = Complaint(
            complaint_reference=rec["complaint_reference"],
            department_id=rec["department_id"],
            category=rec["category"],
            ward=rec["ward"],
            description=rec["description"],
            location_description=rec["location_description"],
            submitted_at=rec["submitted_at"],
            resolved_at=rec["resolved_at"],
            status=rec["status"],
            resolution_remarks=rec["resolution_remarks"],
            source_type=rec.get("source_type", source_type),
            import_batch_id=batch.batch_id,
            created_at=rec["submitted_at"],
            updated_at=rec["resolved_at"] or rec["submitted_at"],
        )
        session.add(complaint)
        session.flush()

        # Always record initial Open status in history
        session.add(
            StatusHistory(
                complaint_id=complaint.complaint_id,
                previous_status=None,
                new_status="Open",
                change_remarks=f"Imported from {validation.filename}.",
                changed_at=rec["submitted_at"],
            )
        )

        # Record intermediate/terminal lifecycle events for historical records
        if rec["status"] == "In Progress":
            mid_ts = rec["submitted_at"] + (now_ts - rec["submitted_at"]) * 0.4
            mid_ts = min(mid_ts.replace(microsecond=0), now_ts)
            session.add(
                StatusHistory(
                    complaint_id=complaint.complaint_id,
                    previous_status="Open",
                    new_status="In Progress",
                    change_remarks="Assigned to department field team.",
                    changed_at=mid_ts,
                )
            )
        elif rec["status"] in RESOLVED_STATUSES and rec["resolved_at"] is not None:
            session.add(
                StatusHistory(
                    complaint_id=complaint.complaint_id,
                    previous_status="Open",
                    new_status="Resolved",
                    change_remarks=rec["resolution_remarks"] or "Issue resolved by department.",
                    changed_at=rec["resolved_at"],
                )
            )
            if rec["status"] == "Closed":
                session.add(
                    StatusHistory(
                        complaint_id=complaint.complaint_id,
                        previous_status="Resolved",
                        new_status="Closed",
                        change_remarks="Resolution verified and ticket closed.",
                        changed_at=rec["resolved_at"],
                    )
                )

        # Attach optional feedback with TextBlob sentiment analysis
        fb_text = rec.get("feedback_text")
        if fb_text:
            polarity, label = analyze_sentiment(fb_text)
            session.add(
                Feedback(
                    complaint_id=complaint.complaint_id,
                    feedback_text=fb_text,
                    sentiment_polarity=polarity,
                    sentiment_label=label,
                    created_at=rec["resolved_at"] or now_ts,
                )
            )

    session.commit()
    return batch


def generate_sample_csv_template() -> bytes:
    """Return a downloadable CSV template illustrating valid complaint columns."""
    sample_rows = [
        {
            "complaint_reference": "CP-900001",
            "department": "Street Lighting",
            "category": "Streetlight Failure",
            "ward": "Ward 07",
            "description": "Two streetlights near the central park gate are not working at night.",
            "location_description": "Opposite Central Park East Gate",
            "submitted_at": "2026-01-10 09:30:00",
            "resolved_at": "2026-01-13 15:45:00",
            "status": "Resolved",
            "resolution_remarks": "Faulty LED driver replaced and verified at dusk.",
            "feedback_text": "The issue was resolved quickly and the street is well lit now.",
        },
        {
            "complaint_reference": "CP-900002",
            "department": "Water Supply",
            "category": "Water Leakage",
            "ward": "Ward 12",
            "description": "Steady water leakage from a roadside pipeline joint causing puddles.",
            "location_description": "Near Bus Stop 4",
            "submitted_at": "2026-02-05 11:15:00",
            "resolved_at": "",
            "status": "Open",
            "resolution_remarks": "",
            "feedback_text": "",
        },
    ]
    buf = io.StringIO()
    pd.DataFrame(sample_rows).to_csv(buf, index=False)
    return buf.getvalue().encode("utf-8")
