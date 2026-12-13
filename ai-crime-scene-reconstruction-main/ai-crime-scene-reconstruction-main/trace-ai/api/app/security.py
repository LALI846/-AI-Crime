"""Password policy, bcrypt hashing and JWT helpers (SR1, RFC 7519)."""
from __future__ import annotations

import re
import secrets
import string
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from .config import Settings

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 64  # bcrypt only uses the first 72 bytes; cap well below that
ALGORITHM = "HS256"
USERNAME_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")

# A valid hash of a random value, used to equalize timing for unknown users.
_DUMMY_HASH = bcrypt.hashpw(secrets.token_bytes(16), bcrypt.gensalt(rounds=12))


def password_policy_errors(password: str) -> list[str]:
    errors = []
    if len(password) < MIN_PASSWORD_LENGTH:
        errors.append(f"at least {MIN_PASSWORD_LENGTH} characters")
    if len(password) > MAX_PASSWORD_LENGTH:
        errors.append(f"at most {MAX_PASSWORD_LENGTH} characters")
    if not re.search(r"[A-Z]", password):
        errors.append("an uppercase letter")
    if not re.search(r"[a-z]", password):
        errors.append("a lowercase letter")
    if not re.search(r"\d", password):
        errors.append("a digit")
    if not re.search(r"[^A-Za-z0-9]", password):
        errors.append("a symbol")
    return errors


def hash_password(password: str, rounds: int = 12) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=rounds)).decode(
        "ascii"
    )


def verify_password(password: str, hashed: str | None) -> bool:
    """Constant-ish time check; hashes against a dummy when the user is unknown."""
    target = hashed.encode("ascii") if hashed else _DUMMY_HASH
    try:
        ok = bcrypt.checkpw(password.encode("utf-8")[:72], target)
    except ValueError:
        return False
    return ok and hashed is not None


def generate_temporary_password() -> str:
    """Random one-time password that satisfies the policy."""
    rng = secrets.SystemRandom()
    chars = [
        rng.choice(string.ascii_uppercase),
        rng.choice(string.ascii_lowercase),
        rng.choice(string.digits),
        rng.choice("!@#$%^&*-_=+"),
    ]
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*-_=+"
    chars += [rng.choice(alphabet) for _ in range(12)]
    rng.shuffle(chars)
    return "".join(chars)


def create_access_token(user_id: int, role: str, settings: Settings) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str, settings: Settings) -> dict:
    """Raises jwt.PyJWTError on any invalid or expired token."""
    return jwt.decode(
        token,
        settings.secret_key,
        algorithms=[ALGORITHM],
        options={"require": ["exp", "sub", "iat"]},
    )
