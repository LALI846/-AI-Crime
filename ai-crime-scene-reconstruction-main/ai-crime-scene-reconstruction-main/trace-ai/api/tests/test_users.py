"""TC18: user administration and temporary-password reset (FR1.4, FR11, SR1, SR2)."""
from .conftest import NEW_PASSWORD, audit_actions, auth_headers, login


def test_admin_creates_user_with_temporary_password(client, app, h, users):
    r = client.post(
        "/users", json={"username": "New.User@pmu.edu.sa", "role": "investigator"}, headers=h["admin"]
    )
    assert r.status_code == 201
    body = r.json()
    assert body["username"] == "new.user@pmu.edu.sa"
    assert body["must_change_password"] is True
    temp = body["temporary_password"]
    assert "password_hash" not in body

    # The temporary password only allows choosing a new password.
    token = login(client, "new.user@pmu.edu.sa", temp)
    assert token.status_code == 200 and token.json()["must_change_password"] is True
    headers = {"Authorization": f"Bearer {token.json()['access_token']}"}
    blocked = client.get("/cases", headers=headers)
    assert blocked.status_code == 403 and blocked.json()["detail"] == "password_change_required"
    assert client.get("/auth/me", headers=headers).status_code == 200
    change = client.post(
        "/auth/change-password",
        json={"current_password": temp, "new_password": NEW_PASSWORD},
        headers=headers,
    )
    assert change.status_code == 204
    assert client.get("/cases", headers=headers).status_code == 200
    assert "USER_CREATED" in audit_actions(app, user_id=users["admin"])


def test_create_user_validates_input(client, h):
    bad_email = client.post("/users", json={"username": "not-an-email", "role": "investigator"}, headers=h["admin"])
    assert bad_email.status_code == 422
    bad_role = client.post("/users", json={"username": "a@pmu.edu.sa", "role": "root"}, headers=h["admin"])
    assert bad_role.status_code == 422


def test_duplicate_username_conflict(client, h):
    r = client.post("/users", json={"username": "inv1@pmu.edu.sa", "role": "investigator"}, headers=h["admin"])
    assert r.status_code == 409


def test_role_change_is_effective_and_audited(client, app, h, users):
    r = client.patch(f"/users/{users['inv2']}", json={"role": "supervisor"}, headers=h["admin"])
    assert r.status_code == 200 and r.json()["role"] == "supervisor"
    # The existing token now carries supervisor rights: creating a case is denied.
    assert client.post("/cases", json={"title": "x"}, headers=h["inv2"]).status_code == 403
    assert "USER_ROLE_CHANGED" in audit_actions(app, user_id=users["admin"])


def test_admin_cannot_lock_themselves_out(client, h, users):
    assert client.patch(f"/users/{users['admin']}", json={"is_active": False}, headers=h["admin"]).status_code == 400
    assert client.patch(f"/users/{users['admin']}", json={"role": "investigator"}, headers=h["admin"]).status_code == 400


def test_reset_password_issues_one_time_password(client, app, h, users):
    r = client.post(f"/users/{users['inv']}/reset-password", headers=h["admin"])
    assert r.status_code == 200
    temp = r.json()["temporary_password"]
    assert login(client, "inv1@pmu.edu.sa").status_code == 401  # old password no longer works
    again = login(client, "inv1@pmu.edu.sa", temp)
    assert again.status_code == 200 and again.json()["must_change_password"] is True
    assert "PASSWORD_RESET_ISSUED" in audit_actions(app, user_id=users["admin"])


def test_deactivate_and_reactivate(client, app, h, users):
    client.patch(f"/users/{users['inv']}", json={"is_active": False}, headers=h["admin"])
    assert login(client, "inv1@pmu.edu.sa").status_code == 401
    client.patch(f"/users/{users['inv']}", json={"is_active": True}, headers=h["admin"])
    assert login(client, "inv1@pmu.edu.sa").status_code == 200
    actions = audit_actions(app, user_id=users["admin"])
    assert "USER_DEACTIVATED" in actions and "USER_ACTIVATED" in actions


def test_non_admins_cannot_use_user_administration(client, app, h, users):
    for persona in ("inv", "sup"):
        assert client.get("/users", headers=h[persona]).status_code == 403
        assert client.post("/users", json={"username": "z@pmu.edu.sa", "role": "supervisor"}, headers=h[persona]).status_code == 403
        assert client.post(f"/users/{users['inv2']}/reset-password", headers=h[persona]).status_code == 403
        assert client.patch(f"/users/{users['inv2']}", json={"role": "administrator"}, headers=h[persona]).status_code == 403
    assert audit_actions(app, user_id=users["inv"]).count("ACCESS_DENIED") >= 4


def test_unknown_user_404(client, h):
    assert client.patch("/users/9999", json={"is_active": False}, headers=h["admin"]).status_code == 404
    assert client.post("/users/9999/reset-password", headers=h["admin"]).status_code == 404
