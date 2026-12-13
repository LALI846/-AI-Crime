"""Seed demo accounts and a sample case (development only).

Passwords come from the SEED_PASSWORD environment variable (see .env.example);
nothing is hard-coded here.
"""
from __future__ import annotations

import os

from sqlalchemy import select

from .config import load_settings
from .database import make_engine, make_session_factory
from .models import Case, Role, User
from .security import hash_password, password_policy_errors

DEMO_USERS = [
    ("admin@pmu.edu.sa", Role.ADMINISTRATOR),
    ("investigator@pmu.edu.sa", Role.INVESTIGATOR),
    ("supervisor@pmu.edu.sa", Role.SUPERVISOR),
]


def seed(session_factory, password: str, rounds: int = 12) -> None:
    problems = password_policy_errors(password)
    if problems:
        raise SystemExit("SEED_PASSWORD does not meet the policy: " + ", ".join(problems))
    with session_factory() as db:
        for username, role in DEMO_USERS:
            if db.scalar(select(User).where(User.username == username)) is None:
                db.add(
                    User(
                        username=username,
                        role=role.value,
                        password_hash=hash_password(password, rounds),
                    )
                )
        db.commit()
        investigator = db.scalar(select(User).where(User.username == "investigator@pmu.edu.sa"))
        if investigator and db.scalar(select(Case).where(Case.owner_id == investigator.user_id)) is None:
            db.add(
                Case(
                    owner_id=investigator.user_id,
                    title="Sample case: suspicious after-hours access",
                    priority="high",
                )
            )
            db.commit()


def main() -> None:
    settings = load_settings()
    password = os.environ.get("SEED_PASSWORD")
    if not password:
        raise SystemExit("SEED_PASSWORD is not set")
    engine = make_engine(settings.database_url)
    seed(make_session_factory(engine), password, settings.bcrypt_rounds)
    print("seed complete")


if __name__ == "__main__":
    main()
