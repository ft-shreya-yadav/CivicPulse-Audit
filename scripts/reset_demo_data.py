"""Controlled demonstration reset script for CivicPulse Audit.

Safety rules:
- NEVER runs automatically.
- Explains clearly what will be deleted before modifying anything.
- Requires typing 'RESET' to confirm.
- By default removes ONLY 'Synthetic Dataset' records and preserves all
  'Manual Entry' and 'CSV Import' complaints unless explicit flags are passed.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import delete

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from civicpulse.config import SOURCE_CSV_IMPORT, SOURCE_MANUAL, SOURCE_SYNTHETIC
from civicpulse.database import get_session, init_db
from civicpulse.models import Complaint, ImportBatch
from civicpulse.repository import get_complaint_counts_by_source


def main() -> None:
    parser = argparse.ArgumentParser(description="Safely reset CivicPulse Audit demo data.")
    parser.add_argument(
        "--include-imports",
        action="store_true",
        help="Also delete complaints added via CSV/ZIP imports.",
    )
    parser.add_argument(
        "--include-manual",
        action="store_true",
        help="Also delete manually registered complaints (NOT deleted by default).",
    )
    args = parser.parse_args()

    init_db()
    target_sources = [SOURCE_SYNTHETIC]
    if args.include_imports:
        target_sources.append(SOURCE_CSV_IMPORT)
    if args.include_manual:
        target_sources.append(SOURCE_MANUAL)

    with get_session() as session:
        counts = get_complaint_counts_by_source(session)
        to_delete = sum(counts.get(s, 0) for s in target_sources)

        print("CivicPulse Audit — Controlled Demo Data Reset")
        print("---------------------------------------------")
        print(f"Current total records: {counts['total']}")
        print(f"  Synthetic Dataset : {counts.get(SOURCE_SYNTHETIC, 0)}")
        print(f"  CSV Import        : {counts.get(SOURCE_CSV_IMPORT, 0)}")
        print(f"  Manual Entry      : {counts.get(SOURCE_MANUAL, 0)}")
        print()
        print(f"Sources selected for deletion: {', '.join(target_sources)}")
        print(f"Records that will be removed : {to_delete}")

        if to_delete == 0:
            print("Nothing to delete. Exiting without changes.")
            return

        confirmation = input("Type RESET to confirm deletion, or anything else to cancel: ").strip()
        if confirmation != "RESET":
            print("Cancelled. No records were modified.")
            return

        session.execute(delete(Complaint).where(Complaint.source_type.in_(target_sources)))
        if SOURCE_SYNTHETIC in target_sources or args.include_imports:
            # Remove orphaned import batches that no longer have any linked complaints
            session.execute(
                delete(ImportBatch).where(
                    ~ImportBatch.batch_id.in_(
                        session.query(Complaint.import_batch_id)
                        .filter(Complaint.import_batch_id.isnot(None))
                        .distinct()
                    )
                )
            )
        session.commit()
        updated = get_complaint_counts_by_source(session)
        print(f"Reset complete. Remaining complaints in database: {updated['total']}.")


if __name__ == "__main__":
    main()
