"""TC10: append-only audit log, plus SR8 safe failure and security headers."""
import pytest
from sqlalchemy import delete, select, update

from app.models import AuditImmutableError, AuditLog

from .conftest import audit_actions


def test_audit_viewer_roles(client, h):
    assert client.get("/audit", headers=h["admin"]).status_code == 200
    assert client.get("/audit", headers=h["sup"]).status_code == 200
    assert client.get("/audit", headers=h["inv"]).status_code == 403


def test_audit_filters(client, app, h, users):
    cid = client.post("/cases", json={"title": "T"}, headers=h["inv"]).json()["case_id"]
    rows = client.get("/audit", params={"case_id": cid}, headers=h["sup"]).json()
    assert rows and all(r["case_id"] == cid for r in rows)
    by_action = client.get("/audit", params={"action": "CASE_CREATED"}, headers=h["admin"]).json()
    assert [r["action"] for r in by_action] == ["CASE_CREATED"]
    assert client.get("/audit?limit=0", headers=h["admin"]).status_code == 422


def test_viewing_audit_log_is_itself_audited(client, app, h, users):
    client.get("/audit", headers=h["admin"])
    assert "AUDIT_VIEWED" in audit_actions(app, user_id=users["admin"])


def test_audit_rows_cannot_be_modified_or_deleted(app, h, users):
    with app.state.session_factory() as db:
        row = db.scalar(select(AuditLog))
        row.action = "TAMPERED"
        with pytest.raises(AuditImmutableError):
            db.commit()
        db.rollback()
        row = db.scalar(select(AuditLog))
        db.delete(row)
        with pytest.raises(AuditImmutableError):
            db.commit()
        db.rollback()
        assert db.scalar(select(AuditLog)).action != "TAMPERED"


def test_audit_has_no_update_or_delete_endpoint(client, h):
    assert client.delete("/audit/1", headers=h["admin"]).status_code in (404, 405)
    assert client.patch("/audit/1", json={}, headers=h["admin"]).status_code in (404, 405)


def test_every_material_action_is_recorded(client, app, h, users):
    cid = client.post("/cases", json={"title": "T"}, headers=h["inv"]).json()["case_id"]
    client.get(f"/cases/{cid}", headers=h["inv"])
    actions = set(audit_actions(app))
    assert {"LOGIN", "CASE_CREATED", "CASE_VIEWED"} <= actions


def test_unhandled_errors_do_not_leak_details(app, h):
    from fastapi.testclient import TestClient

    @app.get("/boom")
    def boom():
        raise RuntimeError("secret internal detail /var/db/password")

    r = TestClient(app, raise_server_exceptions=False).get("/boom")
    assert r.status_code == 500 and r.json() == {"detail": "Internal server error"}


def test_security_headers(client):
    r = client.get("/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["cache-control"] == "no-store"
