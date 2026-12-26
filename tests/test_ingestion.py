"""CSV/ZIP import, validation, duplicate detection, and hash warning tests."""

from __future__ import annotations

import io
import zipfile

import pytest

from civicpulse.ingestion import (
    commit_import_batch,
    generate_sample_csv_template,
    validate_import_dataframe,
)
from civicpulse.preprocessing import DatasetReadError, read_dataset_from_bytes
from civicpulse.repository import get_total_complaint_count


def _csv_bytes(text: str) -> bytes:
    return text.encode("utf-8")


def test_valid_csv_import_and_repeated_file_warning(db_session):
    raw = generate_sample_csv_template()
    df, label = read_dataset_from_bytes(raw, "sample.csv")
    val1 = validate_import_dataframe(db_session, df, filename=label, file_bytes=raw)
    assert val1.accepted_rows == 2
    assert val1.rejected_rows == 0
    assert val1.already_imported_batch is None

    batch = commit_import_batch(db_session, val1)
    assert batch.import_status == "Completed"
    assert get_total_complaint_count(db_session) == 2

    # Re-importing the exact same file warns about file hash and rejects duplicate refs
    val2 = validate_import_dataframe(db_session, df, filename=label, file_bytes=raw)
    assert val2.already_imported_batch is not None
    assert val2.accepted_rows == 0
    assert val2.rejected_rows == 2


def test_valid_zip_import_in_memory(db_session):
    csv_data = generate_sample_csv_template()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("nested/complaints.csv", csv_data)
    zip_bytes = buf.getvalue()

    df, label = read_dataset_from_bytes(zip_bytes, "upload.zip")
    assert "nested/complaints.csv" in label
    val = validate_import_dataframe(db_session, df, filename=label, file_bytes=zip_bytes)
    assert val.accepted_rows == 2


def test_missing_columns_and_invalid_rows_explained(db_session):
    missing_col_csv = _csv_bytes("complaint_reference,department\nCP-800001,Water Supply\n")
    df_miss, _ = read_dataset_from_bytes(missing_col_csv, "missing.csv")
    val_miss = validate_import_dataframe(db_session, df_miss, filename="missing.csv", file_bytes=missing_col_csv)
    assert len(val_miss.missing_columns) > 0
    assert val_miss.accepted_rows == 0
    assert val_miss.rejected_rows == 1

    bad_rows_csv = _csv_bytes(
        "complaint_reference,department,category,ward,description,submitted_at,resolved_at,status\n"
        "CP-700001,Fake Dept,Potholes,Ward 01,Valid description text,not-a-date,,Open\n"
        "CP-700002,Water Supply,Water Leakage,Ward 02,Date order wrong,2026-01-10,2026-01-05,Resolved\n"
        "CP-700003,Water Supply,Water Leakage,Ward 02,Bad status row,2026-01-10,,Pending\n"
        "CP-700004,Water Supply,Water Leakage,Ward 02,Duplicate first,2026-01-10,,Open\n"
        "CP-700004,Water Supply,Water Leakage,Ward 02,Duplicate second,2026-01-10,,Open\n"
        "CP-700005,Water Supply,Water Leakage,Ward 02,Resolved missing date,2026-01-10,,Resolved\n"
    )
    df_bad, _ = read_dataset_from_bytes(bad_rows_csv, "bad.csv")
    val_bad = validate_import_dataframe(db_session, df_bad, filename="bad.csv", file_bytes=bad_rows_csv)
    assert val_bad.accepted_rows == 1  # Only the first CP-700004 is valid
    assert val_bad.rejected_rows == 5
    reasons_text = " ".join(val_bad.validation_summary["rejection_reason"].tolist())
    assert "Invalid department" in reasons_text
    assert "precedes submitted_at" in reasons_text
    assert "Invalid status" in reasons_text
    assert "repeated within file" in reasons_text
    assert "requires a valid resolved_at" in reasons_text


def test_empty_dataset_raises_friendly_error():
    with pytest.raises(DatasetReadError):
        read_dataset_from_bytes(b"", "empty.csv")
