"""User administration (FR11.1, FR1.4). Administrator only."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import audit
from ..config import Settings
from ..deps import get_db, get_settings, require_roles
from ..models import Role, User
from ..schemas import (
    TemporaryPasswordOut,
    UserCreatedOut,
    UserCreateIn,
    UserOut,
    UserUpdateIn,
)
from ..security import generate_temporary_password, hash_password

router = APIRouter(prefix="/users", tags=["users"])
admin_only = require_roles(Role.ADMINISTRATOR)


def _get_or_404(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


@router.get("", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _: User = Depends(admin_only)):
    return db.scalars(select(User).order_by(User.user_id)).all()


@router.post("", response_model=UserCreatedOut, status_code=status.HTTP_201_CREATED)
def create_user(
    body: UserCreateIn,
    db: Session = Depends(get_db),
    admin: User = Depends(admin_only),
    settings: Settings = Depends(get_settings),
):
    temp = generate_temporary_password()
    user = User(
        username=body.username,
        role=body.role.value,
        password_hash=hash_password(temp, settings.bcrypt_rounds),
        must_change_password=True,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Username already exists")
    audit.record(db, user_id=admin.user_id, action=audit.USER_CREATED, resource_type="user")
    db.commit()
    return UserCreatedOut.model_validate(
        {**UserOut.model_validate(user).model_dump(), "temporary_password": temp}
    )


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    body: UserUpdateIn,
    db: Session = Depends(get_db),
    admin: User = Depends(admin_only),
):
    user = _get_or_404(db, user_id)
    if user.user_id == admin.user_id and (
        body.is_active is False
        or (body.role is not None and body.role != Role.ADMINISTRATOR)
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Administrators cannot deactivate or demote their own account",
        )
    if body.role is not None and body.role.value != user.role:
        user.role = body.role.value
        audit.record(
            db, user_id=admin.user_id, action=audit.USER_ROLE_CHANGED, resource_type="user"
        )
    if body.is_active is not None and body.is_active != user.is_active:
        user.is_active = body.is_active
        audit.record(
            db,
            user_id=admin.user_id,
            action=audit.USER_ACTIVATED if body.is_active else audit.USER_DEACTIVATED,
            resource_type="user",
        )
    db.commit()
    return user


@router.post("/{user_id}/reset-password", response_model=TemporaryPasswordOut)
def reset_password(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(admin_only),
    settings: Settings = Depends(get_settings),
):
    user = _get_or_404(db, user_id)
    temp = generate_temporary_password()
    user.password_hash = hash_password(temp, settings.bcrypt_rounds)
    user.must_change_password = True
    audit.record(
        db, user_id=admin.user_id, action=audit.PASSWORD_RESET_ISSUED, resource_type="user"
    )
    db.commit()
    return TemporaryPasswordOut(user_id=user.user_id, temporary_password=temp)
