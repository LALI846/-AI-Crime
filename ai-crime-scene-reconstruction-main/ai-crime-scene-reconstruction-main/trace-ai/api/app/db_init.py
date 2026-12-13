"""Schema creation and database privileges.

Run once at deployment with the *owner* database account:

    python -m app.db_init

It applies the Alembic migrations in api/migrations and, on PostgreSQL, restricts the runtime role so it can
only INSERT and SELECT on AUDIT_LOG (append-only, FR10.2 / SR6) and on
EVIDENCE (stored hashes are never changed) and can never
DELETE anywhere.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import Engine

from .database import Base, make_engine
from . import models  # noqa: F401  (register tables)

_ROLE_RE = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")
APP_TABLES = ["users", "cases", "events", "ai_alerts"]
INSERT_ONLY_TABLES = ["audit_log", "evidence"]  # never updated or deleted by the app


MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations"


def create_schema(engine: Engine) -> None:
    """Direct table creation for tests and throwaway local databases only."""
    Base.metadata.create_all(engine)


def migrate(engine: Engine) -> None:
    """Bring the database to the latest schema version."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR).replace("%", "%%"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


def apply_grants(engine: Engine, app_role: str) -> None:
    if engine.dialect.name != "postgresql":
        return
    if not _ROLE_RE.match(app_role):
        raise ValueError("invalid database role name")
    with engine.begin() as conn:
        conn.execute(text("GRANT USAGE ON SCHEMA public TO " + app_role))
        for table in APP_TABLES:
            conn.execute(text(f"GRANT SELECT, INSERT, UPDATE ON {table} TO {app_role}"))
        for table in INSERT_ONLY_TABLES:
            conn.execute(text(f"REVOKE ALL ON {table} FROM {app_role}"))
            conn.execute(text(f"GRANT SELECT, INSERT ON {table} TO {app_role}"))
        conn.execute(
            text(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {app_role}")
        )


def main() -> None:
    url = os.environ["DATABASE_ADMIN_URL"]
    engine = make_engine(url)
    migrate(engine)
    apply_grants(engine, os.environ.get("DB_APP_ROLE", "trace_app"))
    engine.dispose()
    print("schema ready")


if __name__ == "__main__":
    main()
