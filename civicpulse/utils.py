"""Shared utility helpers for dates, text masking, formatting, and validation."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from typing import Any

import pandas as pd

# Simple regex patterns for basic privacy masking on displayed/exported text.
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3,5}\)?[\s.-]?)?\d{3,5}[\s.-]?\d{4}(?!\d)"
)
_REF_NUM_RE = re.compile(r"^CP-(\d+)$", re.IGNORECASE)

DATETIME_DISPLAY_FORMAT = "%Y-%m-%d %H:%M"
DATE_DISPLAY_FORMAT = "%Y-%m-%d"
DATETIME_ISO_FORMAT = "%Y-%m-%d %H:%M:%S"


def now_local() -> datetime:
    """Return the current local timestamp truncated to whole seconds."""
    return datetime.now().replace(microsecond=0)


def parse_datetime(value: Any) -> datetime | None:
    """Parse a date/datetime value into a naive Python ``datetime``.

    Returns ``None`` for blank/null values (including ``pd.NaT``) and raises
    ``ValueError`` if a non-empty value cannot be parsed cleanly.
    """
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, pd.Timestamp):
        dt = value.to_pydatetime()
        return dt.replace(tzinfo=None, microsecond=0)
    if isinstance(value, datetime):
        return value.replace(tzinfo=None, microsecond=0)

    text = str(value).strip()
    if not text or text.lower() in {"nan", "nat", "none", "null", "n/a", "-"}:
        return None

    parsed = pd.to_datetime(text, errors="coerce")
    if pd.isna(parsed):
        raise ValueError(f"Unrecognized date/time format: '{text}'")
    return parsed.to_pydatetime().replace(tzinfo=None, microsecond=0)


def format_datetime(value: datetime | pd.Timestamp | None, fmt: str = DATETIME_DISPLAY_FORMAT) -> str:
    """Format a datetime for display, returning '—' when absent (including pandas NaT)."""
    if value is None:
        return "—"
    try:
        if pd.isna(value):
            return "—"
    except (TypeError, ValueError):
        pass
    if isinstance(value, pd.Timestamp):
        value = value.to_pydatetime()
    return value.strftime(fmt)


def format_complaint_reference(number: int) -> str:
    """Format an integer sequence number into ``CP-000001`` style reference."""
    return f"CP-{int(number):06d}"


def extract_reference_number(reference: str) -> int | None:
    """Extract the integer portion from a ``CP-XXXXXX`` complaint reference."""
    if not reference:
        return None
    match = _REF_NUM_RE.match(reference.strip())
    return int(match.group(1)) if match else None


def mask_sensitive_text(text: str | None) -> str:
    """Mask obvious email addresses and phone numbers in free-text fields.

    Note: This regex-based masking is a best-effort academic safeguard and does
    not guarantee detection of every personal identifier. Always use synthetic
    data for demonstrations.
    """
    if not text:
        return ""
    masked = _EMAIL_RE.sub("[EMAIL MASKED]", str(text))
    masked = _PHONE_RE.sub("[PHONE MASKED]", masked)
    return masked


def clean_text(value: Any) -> str:
    """Convert any value to a whitespace-normalized string (empty for nulls)."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "nat", "none", "null"}:
        return ""
    return re.sub(r"[ \t]+", " ", text)


def compute_sha256(content: bytes) -> str:
    """Return the hexadecimal SHA-256 digest of raw file bytes."""
    return hashlib.sha256(content).hexdigest()


def days_between(start: datetime, end: datetime) -> float:
    """Return elapsed time between two datetimes in fractional days."""
    return max(0.0, (end - start).total_seconds() / 86400.0)


def normalize_column_name(col: str) -> str:
    """Standardize a column header to lowercase snake_case."""
    cleaned = str(col).strip().lower()
    cleaned = re.sub(r"[^a-z0-9]+", "_", cleaned)
    return cleaned.strip("_")


def safe_round(value: float | int | None, digits: int = 2) -> float | None:
    """Round a numeric value safely while preserving ``None`` / NaN."""
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
        return round(float(value), digits)
    except (TypeError, ValueError):
        return None
