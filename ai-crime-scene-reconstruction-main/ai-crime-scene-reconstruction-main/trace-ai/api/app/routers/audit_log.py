"""Read-only audit-log viewer (FR11.2). Administrators and Supervisors."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..deps import get_db, require_roles
from ..models import AuditLog, Role, User
from ..schemas import AuditOut

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("", response_model=list[AuditOut])
def list_audit(
    user_id: int | None = None,
    case_id: int | None = None,
    action: str | None = Query(default=None, max_length=50),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    viewer: User = Depends(require_roles(Role.ADMINISTRATOR, Role.SUPERVISOR)),
):
    stmt = select(AuditLog)
    if user_id is not None:
        stmt = stmt.where(AuditLog.user_id == user_id)
    if case_id is not None:
        stmt = stmt.where(AuditLog.case_id == case_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    rows = db.scalars(
        stmt.order_by(AuditLog.audit_id.desc()).offset(skip).limit(limit)
    ).all()
    audit.record(db, user_id=viewer.user_id, action=audit.AUDIT_VIEWED, resource_type="audit")
    db.commit()
    return rows
