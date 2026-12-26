"""Central configuration and domain constants for CivicPulse Audit.

All paths use ``pathlib.Path`` so the project works identically on Windows,
macOS, and Linux. Optional environment variables may be supplied via a ``.env``
file, but sensible defaults are provided so no manual setup is required.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Resolve project root relative to this file (CivicPulse-Audit/)
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent

# Load optional .env file if present; never fail if missing.
ENV_PATH: Path = PROJECT_ROOT / ".env"
if ENV_PATH.exists():
    load_dotenv(ENV_PATH)

# ---------------------------------------------------------------------------
# Application Metadata
# ---------------------------------------------------------------------------
APP_NAME: str = "CivicPulse Audit"
APP_TITLE: str = "CivicPulse Audit — Municipal Complaint Analytics and Accountability Dashboard"
APP_TAGLINE: str = "Report. Track. Analyse. Improve."
APP_VERSION: str = "1.0.0"

# ---------------------------------------------------------------------------
# Filesystem Paths
# ---------------------------------------------------------------------------
DATA_DIR: Path = PROJECT_ROOT / "data"
SAMPLE_DATA_DIR: Path = DATA_DIR / "sample"
INCOMING_DATA_DIR: Path = DATA_DIR / "incoming"
PROCESSED_DATA_DIR: Path = DATA_DIR / "processed"
DATABASE_DIR: Path = PROJECT_ROOT / "database"
DEFAULT_DB_PATH: Path = DATABASE_DIR / "civicpulse.db"
REPORTS_DIR: Path = PROJECT_ROOT / "reports"
TEMPLATES_DIR: Path = PROJECT_ROOT / "templates"
ASSETS_DIR: Path = PROJECT_ROOT / "assets"

SAMPLE_5Y_CSV: Path = SAMPLE_DATA_DIR / "civic_complaints_5_years.csv"
SAMPLE_SMALL_CSV: Path = SAMPLE_DATA_DIR / "civic_complaints_small.csv"
SAMPLE_ZIP_PATH: Path = SAMPLE_DATA_DIR / "civic_complaints_sample.zip"

# ---------------------------------------------------------------------------
# Database Configuration
# ---------------------------------------------------------------------------
_env_db_url = os.getenv("DATABASE_URL", "").strip()
DEFAULT_DATABASE_URL: str = f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"
DATABASE_URL: str = _env_db_url if _env_db_url else DEFAULT_DATABASE_URL

# ---------------------------------------------------------------------------
# Analytics & Validation Thresholds
# ---------------------------------------------------------------------------
RESOLUTION_TARGET_DAYS: int = int(os.getenv("RESOLUTION_TARGET_DAYS", "7"))
MAX_UPLOAD_SIZE_MB: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "25"))
MAX_IMPORT_ROWS: int = int(os.getenv("MAX_IMPORT_ROWS", "50000"))

IQR_MULTIPLIER: float = float(os.getenv("IQR_MULTIPLIER", "1.5"))
ZSCORE_THRESHOLD: float = float(os.getenv("ZSCORE_THRESHOLD", "3.0"))
ROLLING_WINDOW_MONTHS: int = int(os.getenv("ROLLING_WINDOW_MONTHS", "3"))
SPIKE_MULTIPLIER: float = float(os.getenv("SPIKE_MULTIPLIER", "1.5"))
SPIKE_MIN_COUNT: int = int(os.getenv("SPIKE_MIN_COUNT", "4"))

SENTIMENT_POS_THRESHOLD: float = float(os.getenv("SENTIMENT_POS_THRESHOLD", "0.1"))
SENTIMENT_NEG_THRESHOLD: float = float(os.getenv("SENTIMENT_NEG_THRESHOLD", "-0.1"))

SYNTHETIC_RANDOM_SEED: int = int(os.getenv("SYNTHETIC_RANDOM_SEED", "42"))
SIMILAR_COMPLAINT_WINDOW_DAYS: int = 30

# Data Quality Score Weights (must sum to 100)
QUALITY_WEIGHTS: dict[str, int] = {
    "completeness": 35,
    "uniqueness": 20,
    "validity": 25,
    "consistency": 20,
}

# Priority Scoring Weights (must sum to 100)
PRIORITY_WEIGHTS: dict[str, int] = {
    "age": 25,
    "overdue": 25,
    "urgency": 25,
    "negative_feedback": 10,
    "similar_complaints": 15,
}

# ---------------------------------------------------------------------------
# Domain Reference Data
# ---------------------------------------------------------------------------
VALID_STATUSES: tuple[str, ...] = ("Open", "In Progress", "Resolved", "Closed")
ACTIVE_STATUSES: tuple[str, ...] = ("Open", "In Progress")
RESOLVED_STATUSES: tuple[str, ...] = ("Resolved", "Closed")

ALLOWED_STATUS_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "Open": ("In Progress", "Resolved"),
    "In Progress": ("Resolved",),
    "Resolved": ("Closed",),
    "Closed": (),
}

SOURCE_MANUAL: str = "Manual Entry"
SOURCE_SYNTHETIC: str = "Synthetic Dataset"
SOURCE_CSV_IMPORT: str = "CSV Import"
VALID_SOURCE_TYPES: tuple[str, ...] = (SOURCE_MANUAL, SOURCE_SYNTHETIC, SOURCE_CSV_IMPORT)

WARDS: tuple[str, ...] = tuple(f"Ward {i:02d}" for i in range(1, 26))

DEPARTMENTS: list[dict[str, str]] = [
    {
        "department_name": "Roads and Infrastructure",
        "description": "Maintenance and repair of city roads, potholes, curbs, and footpaths.",
    },
    {
        "department_name": "Water Supply",
        "description": "Potable water distribution, pipeline leakage repairs, and pressure issues.",
    },
    {
        "department_name": "Solid Waste Management",
        "description": "Garbage collection, street sweeping, dumping clearance, and waste transport.",
    },
    {
        "department_name": "Street Lighting",
        "description": "Operation, repair, and replacement of streetlights and lighting poles.",
    },
    {
        "department_name": "Drainage and Sewerage",
        "description": "Stormwater drains, sewer lines, desilting, and sewage overflow control.",
    },
    {
        "department_name": "Public Health",
        "description": "Vector control, sanitation complaints, and neighbourhood hygiene hazards.",
    },
    {
        "department_name": "Parks and Gardens",
        "description": "Upkeep of public parks, playgrounds, greenery, and park equipment.",
    },
    {
        "department_name": "Encroachment and Public Spaces",
        "description": "Clearance of blocked footpaths, illegal obstructions, and public spaces.",
    },
]

DEPARTMENT_CATEGORIES: dict[str, tuple[str, ...]] = {
    "Roads and Infrastructure": ("Potholes", "Damaged Roads", "Damaged Footpaths"),
    "Water Supply": ("Water Leakage", "Irregular Water Supply", "Contaminated Water"),
    "Solid Waste Management": ("Garbage Accumulation", "Missed Waste Collection", "Overflowing Dustbins"),
    "Street Lighting": ("Streetlight Failure", "Damaged Lighting Pole", "Flickering Streetlights"),
    "Drainage and Sewerage": ("Blocked Drains", "Sewage Overflow", "Open Manhole"),
    "Public Health": ("Mosquito Infestation", "Sanitation Problems", "Dead Animal Removal"),
    "Parks and Gardens": ("Damaged Park Equipment", "Park Maintenance", "Overgrown Vegetation"),
    "Encroachment and Public Spaces": ("Blocked Public Footpath", "Public Space Obstruction", "Illegal Parking Obstruction"),
}

# Category urgency levels mapped to a 0-25 point scale for Priority Scoring
CATEGORY_URGENCY_SCORES: dict[str, int] = {
    # Critical / high urgency (22-25)
    "Sewage Overflow": 25,
    "Open Manhole": 25,
    "Contaminated Water": 25,
    "Water Leakage": 22,
    "Blocked Drains": 21,
    # Medium-high urgency (15-19)
    "Dead Animal Removal": 19,
    "Garbage Accumulation": 18,
    "Potholes": 17,
    "Streetlight Failure": 16,
    "Damaged Lighting Pole": 18,
    "Mosquito Infestation": 17,
    "Sanitation Problems": 18,
    "Irregular Water Supply": 17,
    "Damaged Roads": 15,
    # Medium urgency (10-14)
    "Missed Waste Collection": 14,
    "Overflowing Dustbins": 13,
    "Damaged Footpaths": 12,
    "Flickering Streetlights": 11,
    "Blocked Public Footpath": 12,
    "Public Space Obstruction": 11,
    "Illegal Parking Obstruction": 10,
    # Lower urgency (6-9)
    "Damaged Park Equipment": 9,
    "Park Maintenance": 7,
    "Overgrown Vegetation": 6,
}

DEFAULT_CATEGORY_URGENCY: int = 12

# Required and optional columns for CSV / ZIP imports
REQUIRED_IMPORT_COLUMNS: tuple[str, ...] = (
    "complaint_reference",
    "department",
    "category",
    "ward",
    "description",
    "submitted_at",
    "resolved_at",
    "status",
)
OPTIONAL_IMPORT_COLUMNS: tuple[str, ...] = (
    "location_description",
    "resolution_remarks",
    "feedback_text",
)

# Color palette matching the civic-tech Navy + Teal theme
COLORS: dict[str, str] = {
    "navy": "#142438",
    "navy_light": "#243B55",
    "teal": "#0D7377",
    "teal_light": "#14919B",
    "teal_soft": "#D9F0F0",
    "slate": "#5B6E84",
    "bg_light": "#F4F7FA",
    "white": "#FFFFFF",
    "amber": "#D97706",
    "red": "#DC2626",
    "green": "#059669",
    "blue": "#2563EB",
    "grey": "#94A3B8",
}


@dataclass(frozen=True)
class AppSettings:
    """Immutable snapshot of active application settings."""

    database_url: str = DATABASE_URL
    resolution_target_days: int = RESOLUTION_TARGET_DAYS
    iqr_multiplier: float = IQR_MULTIPLIER
    zscore_threshold: float = ZSCORE_THRESHOLD
    rolling_window_months: int = ROLLING_WINDOW_MONTHS
    spike_multiplier: float = SPIKE_MULTIPLIER
    spike_min_count: int = SPIKE_MIN_COUNT
    max_upload_size_mb: int = MAX_UPLOAD_SIZE_MB
    max_import_rows: int = MAX_IMPORT_ROWS
    sentiment_pos_threshold: float = SENTIMENT_POS_THRESHOLD
    sentiment_neg_threshold: float = SENTIMENT_NEG_THRESHOLD
    random_seed: int = SYNTHETIC_RANDOM_SEED
    app_version: str = APP_VERSION


def get_settings() -> AppSettings:
    """Return the current application settings snapshot."""
    return AppSettings()


def ensure_directories() -> None:
    """Ensure required local directories exist."""
    for directory in (
        DATABASE_DIR,
        SAMPLE_DATA_DIR,
        INCOMING_DATA_DIR,
        PROCESSED_DATA_DIR,
        REPORTS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)
