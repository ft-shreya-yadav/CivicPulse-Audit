"""Idempotent database seeding script using the standard validation/import pipeline.

Run from project root:
    python scripts/seed_database.py
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from civicpulse.config import SAMPLE_5Y_CSV, SOURCE_SYNTHETIC
from civicpulse.database import get_session, init_db
from civicpulse.ingestion import commit_import_batch, validate_import_dataframe
from civicpulse.preprocessing import read_dataset_from_bytes
from civicpulse.repository import get_complaint_counts_by_source


def seed_from_csv(csv_path: Path = SAMPLE_5Y_CSV) -> dict[str, int]:
    """Load the synthetic 5-year CSV into SQLite without creating duplicates."""
    init_db()
    if not csv_path.exists():
        raise FileNotFoundError(
            f"Synthetic dataset not found at {csv_path}. "
            "Run 'python scripts/generate_sample_data.py' first."
        )

    raw_bytes = csv_path.read_bytes()
    df, _ = read_dataset_from_bytes(raw_bytes, csv_path.name)

    with get_session() as session:
        validation = validate_import_dataframe(
            session,
            df,
            filename=csv_path.name,
            file_bytes=raw_bytes,
            source_type=SOURCE_SYNTHETIC,
        )
        if validation.accepted_rows == 0:
            counts = get_complaint_counts_by_source(session)
            return {
                "inserted": 0,
                "rejected": validation.rejected_rows,
                "total_in_db": counts["total"],
                "already_loaded": 1 if validation.already_imported_batch else 0,
            }

        batch = commit_import_batch(session, validation, source_type=SOURCE_SYNTHETIC)
        counts = get_complaint_counts_by_source(session)
        return {
            "inserted": batch.accepted_rows,
            "rejected": batch.rejected_rows,
            "total_in_db": counts["total"],
            "already_loaded": 0,
        }


def main() -> None:
    result = seed_from_csv(SAMPLE_5Y_CSV)
    if result["inserted"] == 0 and result["already_loaded"]:
        print(
            f"Synthetic dataset is already loaded. No duplicates inserted. "
            f"Total complaints in database: {result['total_in_db']}."
        )
    elif result["inserted"] == 0:
        print(
            f"No new records inserted ({result['rejected']} skipped as duplicates or invalid). "
            f"Total complaints in database: {result['total_in_db']}."
        )
    else:
        print(
            f"Seeded {result['inserted']} synthetic complaints "
            f"({result['rejected']} rejected/skipped). "
            f"Total complaints in database: {result['total_in_db']}."
        )


if __name__ == "__main__":
    main()
