import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Role, User  # noqa: E402
from app.security import hash_password  # noqa: E402

PASSWORD = "Test-Passw0rd!"  # test-only value; never used outside the test database
NEW_PASSWORD = "Another-Passw0rd#2"


@pytest.fixture()
def settings(tmp_path):
    return Settings(
        database_url="sqlite://",
        secret_key="x" * 48,
        evidence_dir=tmp_path / "evidence",
        auto_create_schema=True,
        bcrypt_rounds=4,  # fast hashing for tests only
        max_upload_bytes=1024 * 1024,  # 1 MiB keeps size tests quick
    )


@pytest.fixture()
def app(settings):
    application = create_app(settings)
    yield application
    application.state.engine.dispose()


@pytest.fixture()
def client(app):
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture()
def make_user(app):
    def _make(username, role, *, active=True, must_change=False, password=PASSWORD):
        with app.state.session_factory() as db:
            user = User(
                username=username,
                role=role.value,
                password_hash=hash_password(password, 4),
                is_active=active,
                must_change_password=must_change,
            )
            db.add(user)
            db.commit()
            return user.user_id

    return _make


def login(client, username, password=PASSWORD):
    r = client.post("/auth/login", json={"username": username, "password": password})
    return r


def auth_headers(client, username, password=PASSWORD):
    r = login(client, username, password)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def users(make_user):
    return {
        "admin": make_user("admin@pmu.edu.sa", Role.ADMINISTRATOR),
        "inv": make_user("inv1@pmu.edu.sa", Role.INVESTIGATOR),
        "inv2": make_user("inv2@pmu.edu.sa", Role.INVESTIGATOR),
        "sup": make_user("sup@pmu.edu.sa", Role.SUPERVISOR),
    }


@pytest.fixture()
def h(client, users):
    """Headers per persona."""
    return {
        "admin": auth_headers(client, "admin@pmu.edu.sa"),
        "inv": auth_headers(client, "inv1@pmu.edu.sa"),
        "inv2": auth_headers(client, "inv2@pmu.edu.sa"),
        "sup": auth_headers(client, "sup@pmu.edu.sa"),
    }


def audit_actions(app, **filters):
    from sqlalchemy import select

    from app.models import AuditLog

    with app.state.session_factory() as db:
        stmt = select(AuditLog)
        for k, v in filters.items():
            stmt = stmt.where(getattr(AuditLog, k) == v)
        return [row.action for row in db.scalars(stmt.order_by(AuditLog.audit_id))]
