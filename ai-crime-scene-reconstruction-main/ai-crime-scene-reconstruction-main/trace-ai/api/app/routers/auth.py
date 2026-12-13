"""Authentication: login, password change (FR1.1, FR1.3, FR1.4, SR1)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..config import Settings
from ..deps import current_user_allow_pending, get_db, get_settings
from ..models import User
from ..schemas import ChangePasswordIn, LoginIn, TokenOut, UserOut
from ..security import (
    create_access_token,
    hash_password,
    password_policy_errors,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
def login(
    body: LoginIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    username = body.username.strip().lower()
    user = db.scalar(select(User).where(User.username == username))
    password_ok = verify_password(body.password, user.password_hash if user else None)
    if user is None or not password_ok or not user.is_active:
        # One generic message for every failure: no user enumeration.
        audit.record(
            db,
            user_id=user.user_id if user else None,
            action=audit.LOGIN_FAILED,
            resource_type="session",
            commit=True,
        )
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    audit.record(db, user_id=user.user_id, action=audit.LOGIN, resource_type="session")
    db.commit()
    return TokenOut(
        access_token=create_access_token(user.user_id, user.role, settings),
        must_change_password=user.must_change_password,
        role=user.role,
    )


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user_allow_pending)):
    return user


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    body: ChangePasswordIn,
    user: User = Depends(current_user_allow_pending),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    problems = password_policy_errors(body.new_password)
    if problems:
        raise HTTPException(
            422,
            detail="Password must contain: " + ", ".join(problems),
        )
    if body.new_password == body.current_password:
        raise HTTPException(
            422,
            detail="New password must differ from the current password",
        )
    user.password_hash = hash_password(body.new_password, settings.bcrypt_rounds)
    user.must_change_password = False
    audit.record(
        db, user_id=user.user_id, action=audit.PASSWORD_CHANGED, resource_type="user"
    )
    db.commit()
