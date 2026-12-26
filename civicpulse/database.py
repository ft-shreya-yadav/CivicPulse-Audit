"""Database engine, session factory, and schema initialization helpers."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from civicpulse.config import DATABASE_URL, DEPARTMENTS, ensure_directories
from civicpulse.models import Base, Department


def _enable_sqlite_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
    """Enable SQLite foreign-key enforcement on every new connection."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def create_db_engine(database_url: str | None = None) -> Engine:
    """Create a configured SQLAlchemy engine for SQLite (default) or optional DBs."""
    url = database_url or DATABASE_URL
    connect_args: dict[str, Any] = {}

    if url.startswith("sqlite:///"):
        db_file_str = url.replace("sqlite:///", "", 1)
        if db_file_str and db_file_str != ":memory:":
            Path(db_file_str).parent.mkdir(parents=True, exist_ok=True)
        connect_args = {"check_same_thread": False}
    elif url.startswith("sqlite://"):
        connect_args = {"check_same_thread": False}

    engine = create_engine(url, connect_args=connect_args, future=True)

    if url.startswith("sqlite"):
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)

    return engine


# Module-level default engine and session factory
_default_engine: Engine | None = None
_default_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    """Return the lazily initialized default SQLAlchemy engine."""
    global _default_engine, _default_session_factory
    if _default_engine is None:
        ensure_directories()
        _default_engine = create_db_engine(DATABASE_URL)
        _default_session_factory = sessionmaker(
            bind=_default_engine, autoflush=False, expire_on_commit=False
        )
    return _default_engine


def get_session_factory() -> sessionmaker[Session]:
    """Return the lazily initialized default SQLAlchemy session factory."""
    if _default_session_factory is None:
        get_engine()
    assert _default_session_factory is not None
    return _default_session_factory


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a session factory bound to a specific engine (useful for testing)."""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def seed_departments(session: Session) -> int:
    """Ensure the canonical list of 8 municipal departments exists.

    Returns the number of newly inserted departments.
    """
    existing_names = {
        name for (name,) in session.query(Department.department_name).all()
    }
    inserted = 0
    for dept_info in DEPARTMENTS:
        if dept_info["department_name"] not in existing_names:
            session.add(
                Department(
                    department_name=dept_info["department_name"],
                    description=dept_info["description"],
                )
            )
            inserted += 1
    if inserted:
        session.commit()
    return inserted


def init_db(engine: Engine | None = None) -> Engine:
    """Create all database tables and seed default departments idempotently."""
    target_engine = engine or get_engine()
    Base.metadata.create_all(bind=target_engine)
    factory = make_session_factory(target_engine)
    with factory() as session:
        seed_departments(session)
    return target_engine


@contextmanager
def get_session(
    session_factory: sessionmaker[Session] | None = None,
) -> Generator[Session, None, None]:
    """Yield a transactional SQLAlchemy session with automatic rollback on error."""
    factory = session_factory or get_session_factory()
    session = factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
