"""Audit service: every material action appends one AUDIT_LOG row (FR10, SR6)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from .models import AuditLog

# Action names
LOGIN = "LOGIN"
LOGIN_FAILED = "LOGIN_FAILED"
PASSWORD_CHANGED = "PASSWORD_CHANGED"
PASSWORD_RESET_ISSUED = "PASSWORD_RESET_ISSUED"
USER_CREATED = "USER_CREATED"
USER_ROLE_CHANGED = "USER_ROLE_CHANGED"
USER_DEACTIVATED = "USER_DEACTIVATED"
USER_ACTIVATED = "USER_ACTIVATED"
CASE_CREATED = "CASE_CREATED"
CASE_VIEWED = "CASE_VIEWED"
CASE_UPDATED = "CASE_UPDATED"
CASE_CLOSED = "CASE_CLOSED"
CASE_REOPENED = "CASE_REOPENED"
EVIDENCE_UPLOADED = "EVIDENCE_UPLOADED"
EVIDENCE_REJECTED = "EVIDENCE_REJECTED"
INTEGRITY_VERIFIED = "INTEGRITY_VERIFIED"
INTEGRITY_FAILED = "INTEGRITY_FAILED"
AUDIT_VIEWED = "AUDIT_VIEWED"
ACCESS_DENIED = "ACCESS_DENIED"


def record(
    db: Session,
    *,
    user_id: int | None,
    action: str,
    resource_type: str,
    case_id: int | None = None,
    commit: bool = False,
) -> AuditLog:
    """Append an audit entry. Pass commit=True when the surrounding request is
    about to fail (denied or rejected actions must still be logged)."""
    entry = AuditLog(
        user_id=user_id, case_id=case_id, action=action, resource_type=resource_type
    )
    db.add(entry)
    if commit:
        db.commit()
    else:
        db.flush()
    return entry
