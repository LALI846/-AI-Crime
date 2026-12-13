"""The migrations must build exactly the schema the models describe."""
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import inspect

from app.database import Base, make_engine
from app.db_init import main, migrate

TABLES = {"users", "cases", "evidence", "events", "ai_alerts", "audit_log"}


def test_migrations_match_models(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'migrated.db'}")
    migrate(engine)
    assert TABLES <= set(inspect(engine).get_table_names())
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    engine.dispose()
    assert diff == []


def test_migrating_twice_is_safe(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_ADMIN_URL", f"sqlite:///{tmp_path / 'again.db'}")
    main()
    main()
