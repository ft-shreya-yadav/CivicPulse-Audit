"""SQLAlchemy ORM models for CivicPulse Audit.

Tables:
1. departments    — Municipal departments handling civic issues.
2. complaints     — Core civic complaint records.
3. status_history — Append-only chronological audit trail of status changes.
4. feedback       — Optional post-resolution feedback with TextBlob sentiment.
5. import_batches — Provenance log for imported CSV / ZIP datasets.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from civicpulse.utils import now_local


class Base(DeclarativeBase):
    """Base declarative class for all ORM models."""


class Department(Base):
    """Municipal department responsible for a group of civic categories."""

    __tablename__ = "departments"

    department_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    department_name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")

    complaints: Mapped[list["Complaint"]] = relationship(
        "Complaint",
        back_populates="department",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Department(id={self.department_id}, name={self.department_name!r})>"


class ImportBatch(Base):
    """Metadata record for an imported CSV or ZIP dataset batch."""

    __tablename__ = "import_batches"

    batch_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    imported_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_local)
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    accepted_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejected_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    import_status: Mapped[str] = mapped_column(String(40), nullable=False, default="Completed")
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    complaints: Mapped[list["Complaint"]] = relationship(
        "Complaint",
        back_populates="import_batch",
    )

    def __repr__(self) -> str:
        return (
            f"<ImportBatch(id={self.batch_id}, file={self.original_filename!r}, "
            f"accepted={self.accepted_rows}/{self.total_rows})>"
        )


class Complaint(Base):
    """A single civic complaint tracked from submission through resolution."""

    __tablename__ = "complaints"

    complaint_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    complaint_reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    department_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("departments.department_id", ondelete="RESTRICT"),
        nullable=False,
    )
    category: Mapped[str] = mapped_column(String(120), nullable=False)
    ward: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    location_description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Open")
    resolution_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False, default="Manual Entry")
    import_batch_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("import_batches.batch_id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_local)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=now_local, onupdate=now_local
    )

    department: Mapped["Department"] = relationship("Department", back_populates="complaints")
    import_batch: Mapped["ImportBatch | None"] = relationship(
        "ImportBatch", back_populates="complaints"
    )
    status_history: Mapped[list["StatusHistory"]] = relationship(
        "StatusHistory",
        back_populates="complaint",
        cascade="all, delete-orphan",
        order_by="StatusHistory.changed_at.asc(), StatusHistory.history_id.asc()",
    )
    feedback: Mapped["Feedback | None"] = relationship(
        "Feedback",
        back_populates="complaint",
        uselist=False,
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("ix_complaints_reference", "complaint_reference"),
        Index("ix_complaints_department_id", "department_id"),
        Index("ix_complaints_status", "status"),
        Index("ix_complaints_submitted_at", "submitted_at"),
        Index("ix_complaints_ward", "ward"),
        Index("ix_complaints_source_type", "source_type"),
    )

    def __repr__(self) -> str:
        return (
            f"<Complaint(ref={self.complaint_reference!r}, dept_id={self.department_id}, "
            f"status={self.status!r})>"
        )


class StatusHistory(Base):
    """Chronological append-only log of complaint status changes."""

    __tablename__ = "status_history"

    history_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    complaint_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("complaints.complaint_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    previous_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    change_remarks: Mapped[str] = mapped_column(Text, nullable=False, default="")
    changed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_local)

    complaint: Mapped["Complaint"] = relationship("Complaint", back_populates="status_history")

    def __repr__(self) -> str:
        return (
            f"<StatusHistory(complaint_id={self.complaint_id}, "
            f"{self.previous_status!r} -> {self.new_status!r})>"
        )


class Feedback(Base):
    """Optional feedback linked to a complaint (max one record per complaint)."""

    __tablename__ = "feedback"

    feedback_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    complaint_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("complaints.complaint_id", ondelete="CASCADE"),
        nullable=False,
    )
    feedback_text: Mapped[str] = mapped_column(Text, nullable=False)
    sentiment_polarity: Mapped[float | None] = mapped_column(Float, nullable=True)
    sentiment_label: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_local)

    complaint: Mapped["Complaint"] = relationship("Complaint", back_populates="feedback")

    __table_args__ = (
        UniqueConstraint("complaint_id", name="uq_feedback_complaint_id"),
    )

    def __repr__(self) -> str:
        return (
            f"<Feedback(complaint_id={self.complaint_id}, "
            f"label={self.sentiment_label!r}, polarity={self.sentiment_polarity})>"
        )
