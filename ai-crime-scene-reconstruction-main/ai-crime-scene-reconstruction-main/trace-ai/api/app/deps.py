"""Shared request dependencies: DB session, authentication, role checks, case access."""
from __future__ import annotations

from typing import Callable

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from . import audit
from .config import Settings
from .models import Case, Role, User
from .security import decode_access_token

_bearer = HTTPBearer(auto_error=False)


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db(request: Request):
    db = request.app.state.session_factory()
    try:
        yield db
    finally:
        db.close()


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _load_user(
    creds: HTTPAuthorizationCredentials | None, db: Session, settings: Settings
) -> User:
    if creds is None:
        raise _unauthorized()
    try:
        claims = decode_access_token(creds.credentials, settings)
        user_id = int(claims["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise _unauthorized()
    # Role and active flag always come from the database, so deactivation and role
    # changes take effect immediately (SR2).
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise _unauthorized()
    return user


def current_user_allow_pending(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    return _load_user(creds, db, settings)


def current_user(user: User = Depends(current_user_allow_pending)) -> User:
    if user.must_change_password:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="password_change_required"
        )
    return user


def require_roles(*roles: Role) -> Callable[[User], User]:
    allowed = {r.value for r in roles}

    def dependency(
        user: User = Depends(current_user), db: Session = Depends(get_db)
    ) -> User:
        if user.role not in allowed:
            audit.record(
                db,
                user_id=user.user_id,
                action=audit.ACCESS_DENIED,
                resource_type="route",
                commit=True,
            )
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Forbidden")
        return user

    return dependency


def deny(db: Session, user: User, case_id: int | None, resource: str) -> HTTPException:
    """Log an authorization failure and return the 403 to raise."""
    audit.record(
        db,
        user_id=user.user_id,
        case_id=case_id,
        action=audit.ACCESS_DENIED,
        resource_type=resource,
        commit=True,
    )
    return HTTPException(status.HTTP_403_FORBIDDEN, detail="Forbidden")


def get_case_for(db: Session, user: User, case_id: int, *, write: bool) -> Case:
    """Case-level authorization (FR2.3, SR2, SR7).

    Investigators: own cases only, read/write.
    Supervisors: any case, read-only.
    Administrators: no access to case content.
    """
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Case not found")
    if user.role == Role.INVESTIGATOR.value and case.owner_id == user.user_id:
        return case
    if user.role == Role.SUPERVISOR.value and not write:
        return case
    raise deny(db, user, case_id, "case")
