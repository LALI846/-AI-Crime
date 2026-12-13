"""Request and response models."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .models import CaseStatus, Priority, Role
from .security import USERNAME_RE


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---- auth -----------------------------------------------------------------
class LoginIn(BaseModel):
    username: str = Field(max_length=254)
    password: str = Field(max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    must_change_password: bool
    role: Role


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(max_length=128)


# ---- users ----------------------------------------------------------------
class UserOut(ORM):
    user_id: int
    username: str
    role: Role
    is_active: bool
    must_change_password: bool
    created_at: datetime


class UserCreateIn(BaseModel):
    username: str = Field(max_length=254)
    role: Role

    @field_validator("username")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if not USERNAME_RE.match(v):
            raise ValueError("username must be a valid email address")
        return v


class UserCreatedOut(UserOut):
    temporary_password: str


class UserUpdateIn(BaseModel):
    role: Role | None = None
    is_active: bool | None = None


class TemporaryPasswordOut(BaseModel):
    user_id: int
    temporary_password: str


# ---- cases ----------------------------------------------------------------
class CaseCreateIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    priority: Priority = Priority.MEDIUM

    @field_validator("title")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("title must not be blank")
        return v


class CaseUpdateIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    priority: Priority | None = None

    @field_validator("title")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("title must not be blank")
        return v


class CaseOut(ORM):
    case_id: int
    owner_id: int
    title: str
    priority: Priority
    status: CaseStatus
    created_at: datetime
    last_updated_at: datetime


# ---- evidence -------------------------------------------------------------
class EvidenceOut(ORM):
    evidence_id: int
    case_id: int
    uploader_id: int
    file_name: str
    sha256_hash: str
    uploaded_at: datetime


class VerifyOut(BaseModel):
    evidence_id: int
    verified: bool
    status: str  # ok | mismatch | missing
    stored_hash: str
    computed_hash: str | None


# ---- audit ----------------------------------------------------------------
class AuditOut(ORM):
    audit_id: int
    user_id: int | None
    case_id: int | None
    action: str
    resource_type: str
    timestamp: datetime
