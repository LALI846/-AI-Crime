"""Case management (FR2)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit
from ..deps import current_user, deny, get_case_for, get_db, require_roles
from ..models import AuditLog, Case, CaseStatus, Priority, Role, User
from ..schemas import CaseCreateIn, CaseOut, CaseUpdateIn

router = APIRouter(prefix="/cases", tags=["cases"])

# Audit actions that change a case. Views and integrity checks do not count.
CHANGE_ACTIONS = (
    audit.CASE_CREATED,
    audit.CASE_UPDATED,
    audit.CASE_CLOSED,
    audit.CASE_REOPENED,
    audit.EVIDENCE_UPLOADED,
)


def _with_last_update(db: Session, cases: list[Case]) -> list[Case]:
    """Attach last_updated_at, read from the audit log so the schema stays as designed."""
    latest = dict(
        db.execute(
            select(AuditLog.case_id, func.max(AuditLog.timestamp))
            .where(
                AuditLog.case_id.in_([c.case_id for c in cases]),
                AuditLog.action.in_(CHANGE_ACTIONS),
            )
            .group_by(AuditLog.case_id)
        ).all()
    )
    for case in cases:
        case.last_updated_at = latest.get(case.case_id, case.created_at)
    return cases


@router.post("", response_model=CaseOut, status_code=status.HTTP_201_CREATED)
def create_case(
    body: CaseCreateIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.INVESTIGATOR)),
):
    case = Case(owner_id=user.user_id, title=body.title, priority=body.priority.value)
    db.add(case)
    db.flush()
    audit.record(
        db,
        user_id=user.user_id,
        case_id=case.case_id,
        action=audit.CASE_CREATED,
        resource_type="case",
    )
    db.commit()
    return _with_last_update(db, [case])[0]


@router.get("", response_model=list[CaseOut])
def list_cases(
    q: str | None = Query(default=None, max_length=200),
    status_filter: CaseStatus | None = Query(default=None, alias="status"),
    priority: Priority | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    if user.role == Role.ADMINISTRATOR.value:
        raise deny(db, user, None, "case")
    stmt = select(Case)
    if user.role == Role.INVESTIGATOR.value:
        stmt = stmt.where(Case.owner_id == user.user_id)
    if q:
        stmt = stmt.where(Case.title.icontains(q, autoescape=True))
    if status_filter:
        stmt = stmt.where(Case.status == status_filter.value)
    if priority:
        stmt = stmt.where(Case.priority == priority.value)
    stmt = stmt.order_by(Case.created_at.desc(), Case.case_id.desc()).offset(skip).limit(limit)
    return _with_last_update(db, list(db.scalars(stmt)))


@router.get("/{case_id}", response_model=CaseOut)
def get_case(
    case_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    case = get_case_for(db, user, case_id, write=False)
    audit.record(
        db,
        user_id=user.user_id,
        case_id=case.case_id,
        action=audit.CASE_VIEWED,
        resource_type="case",
    )
    db.commit()
    return _with_last_update(db, [case])[0]


@router.patch("/{case_id}", response_model=CaseOut)
def update_case(
    case_id: int,
    body: CaseUpdateIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    case = get_case_for(db, user, case_id, write=True)
    if case.status == CaseStatus.CLOSED.value:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Closed cases cannot be edited")
    if body.title is not None:
        case.title = body.title
    if body.priority is not None:
        case.priority = body.priority.value
    audit.record(
        db,
        user_id=user.user_id,
        case_id=case.case_id,
        action=audit.CASE_UPDATED,
        resource_type="case",
    )
    db.commit()
    return _with_last_update(db, [case])[0]


def _set_status(db: Session, user: User, case_id: int, new: CaseStatus, action: str):
    case = get_case_for(db, user, case_id, write=True)
    if case.status == new.value:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=f"Case is already {new.value}")
    case.status = new.value
    audit.record(
        db, user_id=user.user_id, case_id=case.case_id, action=action, resource_type="case"
    )
    db.commit()
    return _with_last_update(db, [case])[0]


@router.post("/{case_id}/close", response_model=CaseOut)
def close_case(
    case_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    return _set_status(db, user, case_id, CaseStatus.CLOSED, audit.CASE_CLOSED)


@router.post("/{case_id}/reopen", response_model=CaseOut)
def reopen_case(
    case_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    return _set_status(db, user, case_id, CaseStatus.OPEN, audit.CASE_REOPENED)
