"""Configuration, seed data and schema creation."""
import pytest
from sqlalchemy import inspect, select

from app.config import Settings, load_settings
from app.db_init import apply_grants
from app.models import Case, User
from app.seed import seed

from .conftest import PASSWORD, login


def test_all_six_tables_exist(app):
    tables = set(inspect(app.state.engine).get_table_names())
    assert {"users", "cases", "evidence", "events", "ai_alerts", "audit_log"} <= tables


def test_secret_key_is_required_and_long_enough(monkeypatch, tmp_path):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(ValueError):
        load_settings()
    with pytest.raises(ValueError):
        Settings(database_url="sqlite://", secret_key="short", evidence_dir=tmp_path)
    monkeypatch.setenv("SECRET_KEY", "k" * 40)
    assert load_settings().secret_key == "k" * 40


def test_seed_creates_demo_accounts_once(app, client):
    seed(app.state.session_factory, PASSWORD, rounds=4)
    seed(app.state.session_factory, PASSWORD, rounds=4)  # idempotent
    with app.state.session_factory() as db:
        assert len(db.scalars(select(User)).all()) == 3
        assert len(db.scalars(select(Case)).all()) == 1
    assert login(client, "investigator@pmu.edu.sa").status_code == 200


def test_seed_rejects_weak_password(app):
    with pytest.raises(SystemExit):
        seed(app.state.session_factory, "weak")


def test_grants_are_skipped_outside_postgres(app):
    apply_grants(app.state.engine, "trace_app")  # no-op on SQLite
    with pytest.raises(ValueError):
        from app.db_init import _ROLE_RE  # noqa: F401

        class FakePg:
            class dialect:
                name = "postgresql"

        apply_grants(FakePg, "bad role; DROP")
