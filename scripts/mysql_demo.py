"""Optional standalone MySQL connectivity and SQL query demo script.

Safety guarantees:
- NEVER touches, modifies, or resets the default SQLite database.
- NEVER automatically migrates data or drops any tables.
- Table creation is strictly OPT-IN via ``--create-tables``.
- Requires a valid ``mysql+pymysql://...`` URL supplied via ``--url`` or
  the ``DATABASE_URL`` environment variable.

Usage (PowerShell):
    python scripts/mysql_demo.py --url "mysql+pymysql://user:pass@localhost:3306/civicpulse_audit"
    python scripts/mysql_demo.py --url "mysql+pymysql://user:pass@localhost:3306/civicpulse_audit" --create-tables
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MYSQL_SCHEMA_PATH = PROJECT_ROOT / "database" / "mysql_schema.sql"


def validate_mysql_url(url: str | None) -> tuple[bool, str]:
    """Validate that a supplied URL explicitly targets MySQL via PyMySQL."""
    cleaned = (url or "").strip()
    if not cleaned:
        return (
            False,
            "No MySQL DATABASE_URL configured. Live MySQL connectivity is unverified. "
            "Pass --url 'mysql+pymysql://USER:PASSWORD@HOST:3306/DBNAME' or set DATABASE_URL in .env.",
        )
    if not cleaned.lower().startswith("mysql+pymysql://"):
        return (
            False,
            "Refusing to run against a non-MySQL URL (expected 'mysql+pymysql://...'). "
            "The default SQLite database was left untouched.",
        )
    return True, cleaned


def apply_mysql_schema(engine) -> int:
    """Execute CREATE TABLE IF NOT EXISTS statements from database/mysql_schema.sql."""
    if not MYSQL_SCHEMA_PATH.exists():
        raise FileNotFoundError(f"Schema file not found: {MYSQL_SCHEMA_PATH}")
    raw_sql = MYSQL_SCHEMA_PATH.read_text(encoding="utf-8")
    # Strip SQL comment lines before splitting so statements following comments are preserved.
    cleaned_lines = [
        line for line in raw_sql.splitlines() if not line.strip().startswith("--")
    ]
    statements = [
        stmt.strip()
        for stmt in "\n".join(cleaned_lines).split(";")
        if stmt.strip()
    ]
    executed = 0
    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))
            executed += 1
    return executed


def run_read_only_mysql_demo(url: str, *, create_tables: bool = False) -> dict[str, object]:
    """Connect to MySQL using PyMySQL and run safe read-only SQL verification queries."""
    ok, msg_or_url = validate_mysql_url(url)
    if not ok:
        return {"ok": False, "message": msg_or_url}

    try:
        import pymysql  # noqa: F401
    except ImportError:
        return {
            "ok": False,
            "message": "PyMySQL is not installed. Run: pip install PyMySQL",
        }

    engine = create_engine(msg_or_url, future=True)
    try:
        with engine.connect() as conn:
            version = conn.execute(text("SELECT VERSION()")).scalar()
            tables = [
                row[0]
                for row in conn.execute(text("SHOW TABLES")).fetchall()
            ]

        created_count = 0
        if create_tables:
            created_count = apply_mysql_schema(engine)
            with engine.connect() as conn:
                tables = [row[0] for row in conn.execute(text("SHOW TABLES")).fetchall()]

        summary: dict[str, object] = {
            "ok": True,
            "mysql_version": str(version),
            "tables": tables,
            "schema_statements_executed": created_count,
        }

        # Run read-only SQL queries only if the expected tables exist
        if "complaints" in tables and "departments" in tables:
            with engine.connect() as conn:
                total = conn.execute(text("SELECT COUNT(*) FROM complaints")).scalar()
                dept_rows = conn.execute(
                    text(
                        """
                        SELECT d.department_name, COUNT(c.complaint_id) AS complaint_count
                        FROM departments d
                        LEFT JOIN complaints c ON c.department_id = d.department_id
                        GROUP BY d.department_id, d.department_name
                        ORDER BY complaint_count DESC
                        LIMIT :lim
                        """
                    ),
                    {"lim": 8},
                ).fetchall()
            summary["total_complaints"] = int(total or 0)
            summary["department_counts"] = [(r[0], int(r[1])) for r in dept_rows]
        else:
            summary["note"] = (
                "Schema tables are not yet present in this MySQL database. "
                "Re-run with --create-tables to opt in to creating empty tables."
            )
        return summary
    except Exception as exc:
        return {
            "ok": False,
            "message": (
                f"Could not connect or query MySQL server: {exc}. "
                "Live MySQL connectivity remains unverified."
            ),
        }
    finally:
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Optional MySQL connectivity & read-only SQL query verification script."
    )
    parser.add_argument(
        "--url",
        default=os.getenv("DATABASE_URL", ""),
        help="MySQL SQLAlchemy URL (mysql+pymysql://user:pass@host:3306/dbname).",
    )
    parser.add_argument(
        "--create-tables",
        action="store_true",
        help="Explicitly opt in to creating empty tables from database/mysql_schema.sql.",
    )
    args = parser.parse_args()

    result = run_read_only_mysql_demo(args.url, create_tables=args.create_tables)
    if not result["ok"]:
        print(result["message"])
        return 1

    print(f"Connected to MySQL version: {result['mysql_version']}")
    if result["schema_statements_executed"]:
        print(f"Applied {result['schema_statements_executed']} CREATE TABLE statement(s).")
    print(f"Tables found: {', '.join(result['tables']) or '(none)'}")
    if "total_complaints" in result:
        print(f"Total complaints in MySQL: {result['total_complaints']}")
        for dept, cnt in result["department_counts"]:
            print(f"  - {dept}: {cnt}")
    elif "note" in result:
        print(result["note"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
