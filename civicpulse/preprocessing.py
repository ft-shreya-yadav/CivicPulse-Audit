"""Preprocessing and safe in-memory CSV / ZIP dataset loading helpers."""

from __future__ import annotations

import io
import zipfile
from typing import Any

import pandas as pd

from civicpulse.config import MAX_IMPORT_ROWS, MAX_UPLOAD_SIZE_MB
from civicpulse.utils import clean_text, normalize_column_name


class DatasetReadError(ValueError):
    """Raised when an uploaded CSV or ZIP dataset cannot be read safely."""


# Map common header aliases to the canonical schema names used in CivicPulse.
COLUMN_ALIASES: dict[str, str] = {
    "ref": "complaint_reference",
    "reference": "complaint_reference",
    "complaint_ref": "complaint_reference",
    "id": "complaint_reference",
    "dept": "department",
    "department_name": "department",
    "issue_category": "category",
    "complaint_category": "category",
    "ward_no": "ward",
    "ward_number": "ward",
    "ward_id": "ward",
    "complaint_description": "description",
    "details": "description",
    "location": "location_description",
    "submitted_date": "submitted_at",
    "created_date": "submitted_at",
    "date_submitted": "submitted_at",
    "resolved_date": "resolved_at",
    "date_resolved": "resolved_at",
    "complaint_status": "status",
    "remarks": "resolution_remarks",
    "feedback": "feedback_text",
}


def inspect_zip_csv_files(raw_bytes: bytes) -> list[str]:
    """List CSV file entries inside an in-memory ZIP archive (ignoring macOS junk)."""
    if len(raw_bytes) > MAX_UPLOAD_SIZE_MB * 1024 * 1024:
        raise DatasetReadError(f"Uploaded file exceeds the {MAX_UPLOAD_SIZE_MB} MB limit.")
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes), mode="r") as archive:
            csv_entries = [
                name
                for name in archive.namelist()
                if name.lower().endswith(".csv")
                and not name.startswith("__MACOSX/")
                and not name.endswith("/")
            ]
    except zipfile.BadZipFile as exc:
        raise DatasetReadError("The uploaded file is not a valid ZIP archive.") from exc
    return csv_entries


def read_dataset_from_bytes(
    raw_bytes: bytes,
    filename: str,
    *,
    selected_csv_in_zip: str | None = None,
    max_rows: int = MAX_IMPORT_ROWS,
) -> tuple[pd.DataFrame, str]:
    """Read a CSV or single CSV inside a ZIP directly from memory.

    Returns ``(dataframe, source_label)``. Does not extract untrusted files to disk.
    """
    max_bytes = MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise DatasetReadError(f"File '{filename}' exceeds maximum size of {MAX_UPLOAD_SIZE_MB} MB.")
    if not raw_bytes:
        raise DatasetReadError("The uploaded file is empty.")

    lower_name = filename.lower()
    source_label = filename
    csv_bytes: bytes

    if lower_name.endswith(".zip"):
        csv_entries = inspect_zip_csv_files(raw_bytes)
        if not csv_entries:
            raise DatasetReadError("The ZIP archive does not contain any CSV files.")
        if len(csv_entries) > 1 and not selected_csv_in_zip:
            raise DatasetReadError(
                f"Multiple CSV files found in ZIP ({', '.join(csv_entries)}). "
                "Please select the exact CSV file to import."
            )
        target_entry = selected_csv_in_zip or csv_entries[0]
        if target_entry not in csv_entries:
            raise DatasetReadError(f"Selected CSV '{target_entry}' was not found in the ZIP archive.")
        with zipfile.ZipFile(io.BytesIO(raw_bytes), mode="r") as archive:
            info = archive.getinfo(target_entry)
            if info.file_size > max_bytes * 2:
                raise DatasetReadError(
                    f"Extracted CSV '{target_entry}' is too large ({info.file_size / (1024 * 1024):.1f} MB)."
                )
            csv_bytes = archive.read(target_entry)
        source_label = f"{filename} :: {target_entry}"
    elif lower_name.endswith(".csv"):
        csv_bytes = raw_bytes
    else:
        raise DatasetReadError("Unsupported file format. Please upload a .csv or .zip file.")

    # Decode gracefully supporting UTF-8 BOM and Latin-1 fallback
    text_stream: io.StringIO | None = None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text_stream = io.StringIO(csv_bytes.decode(encoding))
            break
        except UnicodeDecodeError:
            continue
    if text_stream is None:
        raise DatasetReadError("Could not decode the CSV file text encoding.")

    try:
        df = pd.read_csv(text_stream, dtype=str, keep_default_na=False)
    except pd.errors.EmptyDataError as exc:
        raise DatasetReadError("The CSV file contains no data or headers.") from exc
    except Exception as exc:
        raise DatasetReadError(f"Failed to parse CSV file: {exc}") from exc

    if len(df) > max_rows:
        raise DatasetReadError(
            f"Dataset has {len(df):,} rows, exceeding the safety limit of {max_rows:,} rows."
        )

    return standardize_dataframe(df), source_label


def standardize_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize column names and trim whitespace from every cell."""
    standardized = df.copy()
    new_cols: list[str] = []
    for col in standardized.columns:
        norm = normalize_column_name(col)
        new_cols.append(COLUMN_ALIASES.get(norm, norm))
    standardized.columns = new_cols

    for col in standardized.columns:
        standardized[col] = standardized[col].map(clean_text)

    return standardized


def normalize_ward_label(ward_value: Any) -> str:
    """Normalize minor ward formatting variations (e.g., ``ward 7`` -> ``Ward 07``)."""
    raw = clean_text(ward_value)
    if not raw:
        return ""
    lower = raw.lower()
    if lower.startswith("ward"):
        suffix = lower.replace("ward", "", 1).strip(" -_#")
        if suffix.isdigit():
            return f"Ward {int(suffix):02d}"
    elif raw.isdigit():
        return f"Ward {int(raw):02d}"
    return raw
