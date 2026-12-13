# 25% implementation: report content

Text for **Section 4 (Implementation)** and **Section 5 (Testing)** of the project report.

## 4. Implementation (25% stage)

### 4.1 What is built

| Component | Technology | Requirements |
|---|---|---|
| API service | FastAPI, SQLAlchemy 2.0, PyJWT, bcrypt | FR1, FR2, FR3, FR10, FR11.1 |
| Database | PostgreSQL 16 with six tables (`users`, `cases`, `evidence`, `events`, `ai_alerts`, `audit_log`), versioned with Alembic migrations | Section 3.3 ERD |
| User interface | Streamlit (login following Figure 3, cases, multi-file evidence upload, user administration, audit log) | FR1, FR2, FR3 |
| Packaging | Docker Compose: `db`, `api`, `ui`, with a separate evidence volume | NFR, TC15 |

Roles: an Investigator reads and writes only their own cases; a Supervisor reads all cases but cannot change them; an Administrator manages users and reads the audit log but has no access to case content.

### 4.2 Security controls, with code

**Passwords and sessions (SR1).** Passwords are hashed with bcrypt (12 rounds). Unknown users are checked against a dummy hash so response time does not reveal whether an account exists. Every login failure returns the same message.

```python
# api/app/routers/auth.py
password_ok = verify_password(body.password, user.password_hash if user else None)
if user is None or not password_ok or not user.is_active:
    audit.record(db, user_id=user.user_id if user else None,
                 action=audit.LOGIN_FAILED, resource_type="session", commit=True)
    raise HTTPException(401, detail="Invalid credentials", headers={"WWW-Authenticate": "Bearer"})
```

Tokens are signed JWTs that must carry an expiry. The role and active flag are read from the database on every request, so deactivating a user or changing a role takes effect at once.

```python
# api/app/deps.py
claims = decode_access_token(creds.credentials, settings)   # rejects bad signature or expiry
user = db.get(User, int(claims["sub"]))
if user is None or not user.is_active:
    raise _unauthorized()
```

**Case-level authorization (FR2.3, SR2).** One function decides access for every case and evidence route, and every refusal is written to the audit log.

```python
# api/app/deps.py
if user.role == Role.INVESTIGATOR.value and case.owner_id == user.user_id:
    return case                                  # owner: read and write
if user.role == Role.SUPERVISOR.value and not write:
    return case                                  # supervisor: read only
raise deny(db, user, case_id, "case")            # logs ACCESS_DENIED, returns 403
```

**Evidence validation, hashing and preservation (FR3, SR4, SR8).** The file is streamed in 1 MB chunks and hashed while it is written, so the 250 MB limit is enforced without loading the file into memory. The extension, declared type and file content must all agree. The original is stored under a random name and made read-only; the user's file name is kept only as a label.

```python
# api/app/storage.py
digest.update(chunk); out.write(chunk)
if size > max_bytes:
    raise UploadRejected(413, "File exceeds the size limit")
...
final_name = f"{uuid.uuid4().hex}{ext}"          # user-supplied name never reaches the file system
os.replace(tmp_path, case_dir / final_name)
os.chmod(case_dir / final_name, 0o440)
```

Integrity is checked on demand by hashing the stored file again and comparing it with the hash recorded at upload. The result is `ok`, `mismatch` or `missing`, and each check is audited.

**Append-only audit log (FR10, SR6).** Protection is applied twice. The application refuses to change an audit row, and the database account the API runs as has no right to.

```python
# api/app/models.py
@event.listens_for(AuditLog, "before_update")
def _block_audit_update(*_args):
    raise AuditImmutableError("audit records are append-only")
```

```python
# api/app/db_init.py  (PostgreSQL)
for table in INSERT_ONLY_TABLES:                 # audit_log, evidence
    REVOKE ALL ON {table} FROM trace_app;
    GRANT SELECT, INSERT ON {table} TO trace_app;
```

**Safe failure and configuration (SR7, SR8).** Unhandled errors return a generic 500 and are logged on the server only. The signing key and database passwords come from environment variables; the API refuses to start with a key shorter than 32 characters. Responses carry `X-Content-Type-Options: nosniff` and `Cache-Control: no-store`.

### 4.3 Demonstrated end to end

Sign in, create a case, upload a CSV, compare the displayed SHA-256 with an independent `shasum`, run the integrity check, then read the same actions in the audit log. The demo path, user creation, temporary-password reset, forced password change and a mixed good and bad multi-file upload were exercised in the browser on the local stack. The demo path was also run through the API on Docker Compose. See `docs/Demo_Script.md`.

## 5. Testing (25% stage)

Environment: pytest 9, FastAPI test client, in-memory SQLite, temporary evidence folder. Full output: `docs/test-results.txt`. **53 tests, 53 passed, 96% statement coverage of the API code.**

### 5.1 Test case results

| Test case | What it checks | Automated tests | Result |
|---|---|---|---|
| TC1 Login and token | Valid login; wrong password and unknown user give the same message; deactivated user refused; expired, forged and missing tokens refused; deactivation ends an open session; password stored hashed; password policy | `test_auth.py` (12) | Pass |
| TC2 Role-based and case-level access | Investigator cannot read, edit or close another's case; Supervisor reads but cannot change; Administrator has no case access; denials are audited | `test_cases.py`, `test_evidence.py` access tests | Pass |
| TC3 Evidence upload validation | CSV, JSON, JPG accepted; `.exe`, `.txt`, mismatched type, fake JPG, binary CSV, bad JSON, empty file and oversized file refused; nothing left behind; closed case refuses uploads; traversal file name harmless | `test_evidence.py` | Pass |
| TC4 Hash and integrity | Stored SHA-256 equals an independent hash; original stored unaltered and read-only; verify reports `ok`, `mismatch` after tampering, `missing` after deletion | `test_evidence.py` | Pass |
| TC10 Audit log (partial) | Rows cannot be updated or deleted; no edit or delete endpoint; viewer limited to Administrator and Supervisor; every material action recorded | `test_audit.py` | Pass |
| TC13 Input handling (partial) | SQL-style text stored and searched as data; wildcard characters escaped; validation errors are 422 | `test_cases.py` | Pass |
| TC17 Case management | Create, view, edit, close, reopen, search and filter; closed case cannot be edited; last-update time follows changes and ignores views | `test_cases.py` | Pass |
| TC18 User administration | Create user with one-time password; forced password change; role change and deactivation take effect at once; reset issues a new one-time password; administrators cannot lock themselves out; non-administrators refused | `test_users.py` | Pass |
| TC15 Compose environment (partial) | `docker compose up` starts the three services; the demo case runs on PostgreSQL; the runtime database role is refused `UPDATE` and `DELETE` on the audit log; 240 MB upload accepted, 270 MB refused | Manual run on Docker (see 5.3) | Pass |

### 5.2 Coverage of core services

| Module | Coverage |
|---|---|
| Authorization and authentication (`deps.py`, `routers/auth.py`) | 100% |
| Audit service (`audit.py`) | 100% |
| Models and audit guard (`models.py`) | 100% |
| Cases API (`routers/cases.py`) | 100% |
| Evidence API and storage (hashing, validation) | 91% and 97% |
| Password and token helpers (`security.py`) | 94% |
| **All API code** | **96%** (target 70%) |

The uncovered lines are database privileges that only apply on PostgreSQL, the seed command's start-up wrapper, and rare file-system error branches. A further test checks that the migrations build exactly the schema the models describe.

### 5.3 Docker verification record

Verified on PostgreSQL 16 with Python 3.12 images: all three containers healthy; the migrations created the six tables; as the runtime role, `UPDATE audit_log`, `DELETE FROM audit_log` and `DELETE FROM cases` were each refused with "permission denied"; an uploaded CSV's hash matched an independent `shasum` and verified `ok`; a Supervisor edit and an Administrator case listing were both refused with 403; the audit log recorded logins, case creation, uploads, the integrity check and the denials. Tests themselves run on SQLite.

### 5.4 Not yet covered

Parsing and normalization, timeline and graph, AI analysis, report generation, TLS (SR3), performance targets and load tests. These belong to later stages. Known issues are listed in `docs/Known_Issues.md`.
