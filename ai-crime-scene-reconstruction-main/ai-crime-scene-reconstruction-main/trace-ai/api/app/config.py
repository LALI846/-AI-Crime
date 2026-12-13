"""Application settings, read from environment variables (SR7: no secrets in source)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

MIN_SECRET_LENGTH = 32


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    database_url: str
    secret_key: str
    evidence_dir: Path
    access_token_minutes: int = 30
    max_upload_bytes: int = 250 * 1024 * 1024
    auto_create_schema: bool = False
    bcrypt_rounds: int = 12

    def __post_init__(self) -> None:
        if len(self.secret_key) < MIN_SECRET_LENGTH:
            raise ValueError(
                f"SECRET_KEY must be at least {MIN_SECRET_LENGTH} characters long"
            )


def load_settings() -> Settings:
    """Build settings from the environment. Fails fast if SECRET_KEY is missing."""
    secret = os.environ.get("SECRET_KEY", "")
    return Settings(
        database_url=os.environ.get("DATABASE_URL", "sqlite:///./trace_ai.db"),
        secret_key=secret,
        evidence_dir=Path(os.environ.get("EVIDENCE_DIR", "./evidence_store")),
        access_token_minutes=int(os.environ.get("ACCESS_TOKEN_MINUTES", "30")),
        max_upload_bytes=int(os.environ.get("MAX_UPLOAD_MB", "250")) * 1024 * 1024,
        auto_create_schema=_bool(os.environ.get("AUTO_CREATE_SCHEMA")),
        bcrypt_rounds=int(os.environ.get("BCRYPT_ROUNDS", "12")),
    )
