"""TC2 and TC17: case management and case-level authorization (FR2, SR2)."""
from .conftest import audit_actions


def new_case(client, headers, title="Case A", priority="medium"):
    r = client.post("/cases", json={"title": title, "priority": priority}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_full_case_lifecycle(client, app, h, users):  # TC17
    case = new_case(client, h["inv"], "  Network intrusion  ", "high")
    cid = case["case_id"]
    assert case["title"] == "Network intrusion" and case["status"] == "open" and case["owner_id"] == users["inv"]

    assert client.get(f"/cases/{cid}", headers=h["inv"]).status_code == 200
    upd = client.patch(f"/cases/{cid}", json={"title": "Intrusion 2", "priority": "critical"}, headers=h["inv"])
    assert upd.json()["title"] == "Intrusion 2" and upd.json()["priority"] == "critical"

    closed = client.post(f"/cases/{cid}/close", headers=h["inv"])
    assert closed.json()["status"] == "closed"
    assert client.post(f"/cases/{cid}/close", headers=h["inv"]).status_code == 409
    assert client.patch(f"/cases/{cid}", json={"title": "x"}, headers=h["inv"]).status_code == 409
    assert client.post(f"/cases/{cid}/reopen", headers=h["inv"]).json()["status"] == "open"

    actions = audit_actions(app, case_id=cid)
    for expected in ("CASE_CREATED", "CASE_VIEWED", "CASE_UPDATED", "CASE_CLOSED", "CASE_REOPENED"):
        assert expected in actions


def test_search_filter_and_isolation(client, h):
    new_case(client, h["inv"], "Phishing 100%", "low")
    new_case(client, h["inv"], "Insider threat", "high")
    new_case(client, h["inv2"], "Other investigator case")

    mine = client.get("/cases", headers=h["inv"]).json()
    assert {c["title"] for c in mine} == {"Phishing 100%", "Insider threat"}
    assert [c["title"] for c in client.get("/cases?q=insider", headers=h["inv"]).json()] == ["Insider threat"]
    # '%' is escaped, not treated as a wildcard
    assert [c["title"] for c in client.get("/cases", params={"q": "%"}, headers=h["inv"]).json()] == ["Phishing 100%"]
    assert [c["title"] for c in client.get("/cases?priority=high", headers=h["inv"]).json()] == ["Insider threat"]
    assert client.get("/cases?status=closed", headers=h["inv"]).json() == []
    assert client.get("/cases?priority=bogus", headers=h["inv"]).status_code == 422


def test_supervisor_reads_everything_but_cannot_edit(client, app, h, users):  # TC2
    case = new_case(client, h["inv"])
    cid = case["case_id"]
    assert len(client.get("/cases", headers=h["sup"]).json()) == 1
    assert client.get(f"/cases/{cid}", headers=h["sup"]).status_code == 200
    assert client.patch(f"/cases/{cid}", json={"title": "tamper"}, headers=h["sup"]).status_code == 403
    assert client.post(f"/cases/{cid}/close", headers=h["sup"]).status_code == 403
    assert client.post("/cases", json={"title": "x"}, headers=h["sup"]).status_code == 403
    assert audit_actions(app, user_id=users["sup"]).count("ACCESS_DENIED") == 3


def test_investigator_cannot_touch_someone_elses_case(client, app, h, users):  # TC2
    cid = new_case(client, h["inv"])["case_id"]
    assert client.get(f"/cases/{cid}", headers=h["inv2"]).status_code == 403
    assert client.patch(f"/cases/{cid}", json={"title": "x"}, headers=h["inv2"]).status_code == 403
    assert client.post(f"/cases/{cid}/close", headers=h["inv2"]).status_code == 403
    assert audit_actions(app, user_id=users["inv2"], case_id=cid).count("ACCESS_DENIED") == 3


def test_administrator_has_no_case_access(client, h):
    cid = new_case(client, h["inv"])["case_id"]
    assert client.get("/cases", headers=h["admin"]).status_code == 403
    assert client.get(f"/cases/{cid}", headers=h["admin"]).status_code == 403


def test_missing_case_is_404_and_input_validated(client, h):
    assert client.get("/cases/9999", headers=h["inv"]).status_code == 404
    assert client.post("/cases", json={"title": "   "}, headers=h["inv"]).status_code == 422
    assert client.post("/cases", json={"title": "x" * 201}, headers=h["inv"]).status_code == 422
    assert client.post("/cases", json={"title": "ok", "priority": "urgent"}, headers=h["inv"]).status_code == 422


def test_injection_style_input_is_inert(client, app, h):  # TC13 (partial)
    payload = "'; DROP TABLE cases; --"
    case = new_case(client, h["inv"], payload)
    assert case["title"] == payload
    assert client.get("/cases", params={"q": payload}, headers=h["inv"]).json()[0]["title"] == payload
    assert len(client.get("/cases", headers=h["inv"]).json()) == 1


def test_last_update_follows_changes_not_views(client, h):
    case = new_case(client, h["inv"])
    cid = case["case_id"]
    created = case["last_updated_at"]
    assert created >= case["created_at"][:19]

    viewed = client.get(f"/cases/{cid}", headers=h["inv"]).json()
    assert viewed["last_updated_at"] == created  # a view is not an update

    edited = client.patch(f"/cases/{cid}", json={"title": "Renamed"}, headers=h["inv"]).json()
    assert edited["last_updated_at"] > created

    upload = client.post(
        f"/cases/{cid}/evidence",
        files={"file": ("a.csv", b"a,b\n1,2\n", "text/csv")},
        headers=h["inv"],
    )
    assert upload.status_code == 201
    after_upload = client.get("/cases", headers=h["inv"]).json()[0]
    assert after_upload["last_updated_at"] > edited["last_updated_at"]

    closed = client.post(f"/cases/{cid}/close", headers=h["inv"]).json()
    assert closed["last_updated_at"] > after_upload["last_updated_at"]
