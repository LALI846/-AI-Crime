"""TC3 and TC4: evidence upload, hashing and integrity (FR3, SR4, SR8)."""
import hashlib
import io
import os
import stat

from sqlalchemy import select

from app.models import Evidence

from .conftest import audit_actions

CSV = b"timestamp,user,action\n2026-01-01T10:00:00Z,alice,login\n"
JSON = b'[{"ts": "2026-01-01T10:00:00Z", "user": "alice"}]'
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 64 + b"\xff\xd9"


def case_id(client, headers):
    return client.post("/cases", json={"title": "Evidence case"}, headers=headers).json()["case_id"]


def upload(client, headers, cid, name, data, mime):
    return client.post(
        f"/cases/{cid}/evidence", files={"file": (name, io.BytesIO(data), mime)}, headers=headers
    )


def test_upload_csv_json_jpg_with_sha256(client, app, h, users):
    cid = case_id(client, h["inv"])
    for name, data, mime in [("logs.csv", CSV, "text/csv"), ("events.json", JSON, "application/json"), ("photo.JPG", JPG, "image/jpeg")]:
        r = upload(client, h["inv"], cid, name, data, mime)
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["sha256_hash"] == hashlib.sha256(data).hexdigest()
        assert body["file_name"] == name and body["uploader_id"] == users["inv"]
        assert "storage_uri" not in body  # internal path is never exposed
    listing = client.get(f"/cases/{cid}/evidence", headers=h["inv"]).json()
    assert len(listing) == 3
    assert audit_actions(app, case_id=cid).count("EVIDENCE_UPLOADED") == 3


def test_original_is_preserved_unaltered_and_read_only(client, app, h):
    cid = case_id(client, h["inv"])
    upload(client, h["inv"], cid, "logs.csv", CSV, "text/csv")
    with app.state.session_factory() as db:
        item = db.scalar(select(Evidence))
    stored = app.state.settings.evidence_dir / item.storage_uri
    assert stored.read_bytes() == CSV
    assert stat.S_IMODE(os.stat(stored).st_mode) & 0o222 == 0
    assert "logs" not in item.storage_uri  # random name; user name is metadata only


def test_rejects_unsupported_oversized_and_corrupted(client, app, h):  # TC3
    cid = case_id(client, h["inv"])
    assert upload(client, h["inv"], cid, "malware.exe", b"MZ", "application/octet-stream").status_code == 400
    assert upload(client, h["inv"], cid, "notes.txt", b"hi", "text/plain").status_code == 400
    assert upload(client, h["inv"], cid, "logs.csv", CSV, "image/jpeg").status_code == 400  # mime mismatch
    assert upload(client, h["inv"], cid, "fake.jpg", b"not really a jpeg", "image/jpeg").status_code == 400
    assert upload(client, h["inv"], cid, "bin.csv", b"a,b\x00\x01\x02", "text/csv").status_code == 400
    assert upload(client, h["inv"], cid, "bad.json", b"just words", "application/json").status_code == 400
    assert upload(client, h["inv"], cid, "empty.csv", b"", "text/csv").status_code == 400
    big = upload(client, h["inv"], cid, "huge.csv", b"a,b\n" + b"x" * (1024 * 1024 + 10), "text/csv")
    assert big.status_code == 413
    # Nothing was registered or left behind, and a good upload still works afterwards.
    assert client.get(f"/cases/{cid}/evidence", headers=h["inv"]).json() == []
    leftovers = list((app.state.settings.evidence_dir / ".incoming").glob("*"))
    assert leftovers == []
    assert upload(client, h["inv"], cid, "logs.csv", CSV, "text/csv").status_code == 201
    assert audit_actions(app, case_id=cid).count("EVIDENCE_REJECTED") >= 8


def test_rejection_message_does_not_leak_server_details(client, h):
    cid = case_id(client, h["inv"])
    r = upload(client, h["inv"], cid, "x.exe", b"MZ", "application/octet-stream")
    text = r.text.lower()
    assert "traceback" not in text and "/" not in r.json()["detail"].replace("CSV, JSON, JPG", "")


def test_oversized_declared_length_rejected_early(client, h):
    cid = case_id(client, h["inv"])
    r = client.post(
        f"/cases/{cid}/evidence",
        headers={**h["inv"], "Content-Length": str(50 * 1024 * 1024)},
        files={"file": ("a.csv", io.BytesIO(CSV), "text/csv")},
    )
    assert r.status_code == 413


def test_path_traversal_filename_is_harmless(client, app, h):
    cid = case_id(client, h["inv"])
    r = upload(client, h["inv"], cid, "../../etc/passwd.csv", CSV, "text/csv")
    assert r.status_code == 201
    assert r.json()["file_name"] == "passwd.csv"
    root = app.state.settings.evidence_dir.resolve()
    for path in root.rglob("*"):
        assert root in path.resolve().parents or path.resolve() == root


def test_verify_detects_untouched_altered_and_missing(client, app, h):  # TC4
    cid = case_id(client, h["inv"])
    eid = upload(client, h["inv"], cid, "logs.csv", CSV, "text/csv").json()["evidence_id"]

    ok = client.post(f"/evidence/{eid}/verify", headers=h["inv"]).json()
    assert ok["verified"] is True and ok["status"] == "ok" and ok["stored_hash"] == ok["computed_hash"]

    with app.state.session_factory() as db:
        item = db.get(Evidence, eid)
    stored = app.state.settings.evidence_dir / item.storage_uri
    os.chmod(stored, 0o640)
    stored.write_bytes(CSV + b"tampered")
    bad = client.post(f"/evidence/{eid}/verify", headers=h["inv"]).json()
    assert bad["verified"] is False and bad["status"] == "mismatch"
    assert bad["computed_hash"] != bad["stored_hash"]

    stored.unlink()
    gone = client.post(f"/evidence/{eid}/verify", headers=h["inv"]).json()
    assert gone["status"] == "missing" and gone["computed_hash"] is None

    actions = audit_actions(app, case_id=cid)
    assert "INTEGRITY_VERIFIED" in actions and actions.count("INTEGRITY_FAILED") == 2


def test_evidence_access_control(client, app, h):
    cid = case_id(client, h["inv"])
    eid = upload(client, h["inv"], cid, "logs.csv", CSV, "text/csv").json()["evidence_id"]
    # another investigator and the administrator cannot upload, list or verify
    assert upload(client, h["inv2"], cid, "x.csv", CSV, "text/csv").status_code == 403
    assert client.get(f"/cases/{cid}/evidence", headers=h["inv2"]).status_code == 403
    assert client.post(f"/evidence/{eid}/verify", headers=h["inv2"]).status_code == 403
    assert client.get(f"/cases/{cid}/evidence", headers=h["admin"]).status_code == 403
    # the supervisor may read and verify, but not upload
    assert client.get(f"/cases/{cid}/evidence", headers=h["sup"]).status_code == 200
    assert client.post(f"/evidence/{eid}/verify", headers=h["sup"]).status_code == 200
    assert upload(client, h["sup"], cid, "x.csv", CSV, "text/csv").status_code == 403
    assert client.post("/evidence/9999/verify", headers=h["inv"]).status_code == 404
    assert upload(client, {}, cid, "x.csv", CSV, "text/csv").status_code == 401


def test_cannot_upload_to_closed_case(client, h):
    cid = case_id(client, h["inv"])
    client.post(f"/cases/{cid}/close", headers=h["inv"])
    assert upload(client, h["inv"], cid, "logs.csv", CSV, "text/csv").status_code == 409
