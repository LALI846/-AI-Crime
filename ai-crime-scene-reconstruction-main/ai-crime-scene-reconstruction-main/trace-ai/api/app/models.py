"""Relational schema (Figure 9 / Table 3.2 of the proposal).

All six entities are created now so the schema is final; EVENT and AI_ALERT are
filled by later implementation stages.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(str, Enum):
    INVESTIGATOR = "investigator"
    SUPERVISOR = "supervisor"
    ADMINISTRATOR = "administrator"


class Priority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class CaseStatus(str, Enum):
    OPEN = "open"
    CLOSED = "closed"


def _in(column: str, enum_cls: type[Enum]) -> str:
    values = ", ".join(f"'{m.value}'" for m in enum_cls)
    return f"{column} IN ({values})"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint(_in("role", Role), name="ck_users_role"),)

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(100), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (
        CheckConstraint(_in("priority", Priority), name="ck_cases_priority"),
        CheckConstraint(_in("status", CaseStatus), name="ck_cases_status"),
        Index("ix_cases_owner_id", "owner_id"),
    )

    case_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    priority: Mapped[str] = mapped_column(
        String(10), nullable=False, default=Priority.MEDIUM.value
    )
    status: Mapped[str] = mapped_column(
        String(10), nullable=False, default=CaseStatus.OPEN.value
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class Evidence(Base):
    __tablename__ = "evidence"
    __table_args__ = (
        CheckConstraint("length(sha256_hash) = 64", name="ck_evidence_sha256_len"),
        Index("ix_evidence_case_id", "case_id"),
    )

    evidence_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.case_id"), nullable=False)
    uploader_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id"), nullable=False
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_uri: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class Event(Base):
    """Normalized event (populated by the parsing/normalization stage)."""

    __tablename__ = "events"
    __table_args__ = (Index("ix_events_case_ts", "case_id", "timestamp"),)

    event_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.case_id"), nullable=False)
    evidence_id: Mapped[int] = mapped_column(
        ForeignKey("evidence.evidence_id"), nullable=False
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actor: Mapped[str | None] = mapped_column(String(254))
    device: Mapped[str | None] = mapped_column(String(254))
    ip_address: Mapped[str | None] = mapped_column(String(45))
    action: Mapped[str | None] = mapped_column(String(254))
    location: Mapped[str | None] = mapped_column(String(254))


class AiAlert(Base):
    """Explainable finding (populated by the analysis stage)."""

    __tablename__ = "ai_alerts"
    __table_args__ = (Index("ix_ai_alerts_case_id", "case_id"),)

    alert_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.case_id"), nullable=False)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.event_id"), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(10), nullable=False)
    risk_score: Mapped[float | None] = mapped_column(Float)
    confidence: Mapped[float | None] = mapped_column(Float)
    contributing_factors: Mapped[str | None] = mapped_column(Text)
    explanation: Mapped[str | None] = mapped_column(Text)
    review_status: Mapped[str] = mapped_column(
        String(15), nullable=False, default="pending"
    )


class AuditLog(Base):
    """Append-only record of material actions (FR10, SR6).

    Enforced twice: database privileges (INSERT/SELECT only, see db_init.py) and an
    ORM guard below, so that no code path can update or delete an audit row.
    """

    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_user", "user_id"),
        Index("ix_audit_case", "case_id"),
        Index("ix_audit_ts", "timestamp"),
    )

    audit_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.user_id"))
    case_id: Mapped[int | None] = mapped_column(ForeignKey("cases.case_id"))
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(30), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class AuditImmutableError(RuntimeError):
    pass


@event.listens_for(AuditLog, "before_update")
def _block_audit_update(*_args) -> None:
    raise AuditImmutableError("audit records are append-only")


@event.listens_for(AuditLog, "before_delete")
def _block_audit_delete(*_args) -> None:
    raise AuditImmutableError("audit records are append-only")
