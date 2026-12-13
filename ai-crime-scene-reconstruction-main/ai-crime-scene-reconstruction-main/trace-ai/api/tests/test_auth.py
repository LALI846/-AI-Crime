"""TC1 (FR1, SR1) and password handling (FR1.4)."""
import time

import jwt as pyjwt
from sqlalchemy import select

from app.models import Role, User
from app.security import (
    create_access_token,
    generate_temporary_password,
    password_policy_errors,
)

from .conftest import NEW_PASSWORD, PASSWORD, audit_actions, login


def test_valid_login_returns_token_and_is_audited(client, app, users):
    r = login(client, "inv1@pmu.edu.sa")
    assert r.status_code == 200
    body = r.json()
    assert body["role"] == "investigator" and body["must_change_password"] is False
    assert "LOGIN" in audit_actions(app, user_id=users["inv"])


def test_username_is_case_insensitive(client, users):
    assert login(client, "INV1@PMU.EDU.SA").status_code == 200


def test_invalid_credentials_rejected_with_generic_message(client, app, users):
    wrong_pw = login(client, "inv1@pmu.edu.sa", "Wrong-Passw0rd!")
    unknown = login(client, "nobody@pmu.edu.sa")
    assert wrong_pw.status_code == unknown.status_code == 401
    assert wrong_pw.json() == unknown.json() == {"detail": "Invalid credentials"}
    assert audit_actions(app).count("LOGIN_FAILED") == 2


def test_deactivated_account_cannot_sign_in(client, make_user):
    make_user("gone@pmu.edu.sa", Role.INVESTIGATOR, active=False)
    assert login(client, "gone@pmu.edu.sa").status_code == 401


def test_protected_route_requires_token(client):
    assert client.get("/cases").status_code == 401
    assert client.get("/cases", headers={"Authorization": "Bearer nonsense"}).status_code == 401


def test_expired_token_rejected(client, app, users):
    settings = app.state.settings
    now = int(time.time())
    expired = pyjwt.encode(
        {"sub": str(users["inv"]), "role": "investigator", "iat": now - 7200, "exp": now - 3600},
        settings.secret_key,
        algorithm="HS256",
    )
    r = client.get("/cases", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401


def test_token_signed_with_other_key_rejected(client, users, settings):
    from dataclasses import replace

    forged = create_access_token(users["admin"], "administrator", replace(settings, secret_key="y" * 48))
    assert client.get("/users", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_deactivation_takes_effect_on_existing_token(client, h, users):
    assert client.get("/cases", headers=h["inv"]).status_code == 200
    r = client.patch(f"/users/{users['inv']}", json={"is_active": False}, headers=h["admin"])
    assert r.status_code == 200
    assert client.get("/cases", headers=h["inv"]).status_code == 401


def test_password_policy():
    assert password_policy_errors("short") != []
    assert password_policy_errors("alllowercase123!") != []
    assert password_policy_errors("NoDigitsHere!!") != []
    assert password_policy_errors("NoSymbols12345") != []
    assert password_policy_errors(PASSWORD) == []
    assert password_policy_errors("A1!" + "a" * 70) != []  # too long


def test_generated_temporary_password_meets_policy():
    for _ in range(50):
        assert password_policy_errors(generate_temporary_password()) == []


def test_change_password_flow(client, app, h, users):
    bad = client.post(
        "/auth/change-password",
        json={"current_password": "Wrong-Passw0rd!", "new_password": NEW_PASSWORD},
        headers=h["inv"],
    )
    assert bad.status_code == 400
    weak = client.post(
        "/auth/change-password",
        json={"current_password": PASSWORD, "new_password": "weak"},
        headers=h["inv"],
    )
    assert weak.status_code == 422
    same = client.post(
        "/auth/change-password",
        json={"current_password": PASSWORD, "new_password": PASSWORD},
        headers=h["inv"],
    )
    assert same.status_code == 422
    ok = client.post(
        "/auth/change-password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=h["inv"],
    )
    assert ok.status_code == 204
    assert login(client, "inv1@pmu.edu.sa", PASSWORD).status_code == 401
    assert login(client, "inv1@pmu.edu.sa", NEW_PASSWORD).status_code == 200
    assert "PASSWORD_CHANGED" in audit_actions(app, user_id=users["inv"])


def test_password_is_stored_hashed(app, users):
    with app.state.session_factory() as db:
        user = db.scalar(select(User).where(User.username == "inv1@pmu.edu.sa"))
        assert user.password_hash.startswith("$2") and PASSWORD not in user.password_hash
