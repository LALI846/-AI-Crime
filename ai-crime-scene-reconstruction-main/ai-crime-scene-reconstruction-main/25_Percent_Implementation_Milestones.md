# 25% Implementation Milestones

**Project:** AI-Powered Crime Scene Reconstruction System (Trace AI)
**Team:** Ibtihal Alsubaie (Team Leader), Norah Alkhaldi, Leen Moaafa
**Advisor:** Dr. Anwar Mirza
**Scope window:** Project-plan weeks 6–8, with week 9 as buffer

## Scope of the 25%

| In scope | Requirements |
|---|---|
| Repository, Docker Compose, CI, environment-based secrets | SR7, TC15 |
| Full database schema (all six tables), migrations, synthetic seed data | SR5 |
| Authentication, JWT, RBAC, password policy, password change and reset, user administration | FR1, FR11, SR1, SR2 |
| Case management with case-level authorization | FR2 |
| Evidence upload, validation, SHA-256 hashing, protected storage, integrity verification | FR3, SR4, SR8 |
| Append-only audit logging for all actions above | FR10, SR6 |

**Out of scope for this stage:** CSV/JSON/EXIF parsing, normalization and correlation, timeline and graph, rules and Isolation Forest, PDF reporting, TLS proxy (SR3).

## Milestone overview

| ID | Milestone | Target | Owner(s) | Status |
|---|---|---|---|---|
| I0 | Foundation ready | Week 6, day 3 | Ibtihal, Norah | [ ] |
| I1 | Authentication and administration | End of week 6 | Ibtihal, Leen | [x] |
| I2 | Case management slice | End of week 7 | Ibtihal, Leen | [x] |
| I3 | Evidence ingestion slice | End of week 8 | Norah, Leen | [x] |
| I4 | 25% demo and report update | End of week 8 (week 9 buffer) | All | [ ] |

---

## I0 — Foundation ready

**Deliverables**
- [x] One Git repository with `api/`, `ui/`, `db/migrations/`, `tests/` (code is in `trace-ai/`; migrations and tests are under `trace-ai/api/`)
- [x] Docker Compose runs Postgres, API and Streamlit, with a protected evidence volume
- [ ] CI runs pytest and a linter on every pull request (not set up yet)
- [x] Secrets and configuration come from environment variables; no secrets in source control
- [x] Final schema (USER, CASE, EVIDENCE, EVENT, AI_ALERT, AUDIT_LOG) created by migrations, including `ip_address`, `risk_score`, `confidence`, `contributing_factors`, `is_active`, `must_change_password`
- [x] Synthetic seed data (one user per role, sample case)
- [x] OpenAPI contract agreed so the UI can be built against mock responses (FastAPI publishes it at `/docs`; the UI was built against the real API, not mocks)
- [x] Streamlit upload limit raised to 250 MB in its config

**Acceptance evidence:** `docker compose up` starts all three services on a clean machine; CI is green on the main branch (TC15 partial).

---

## I1 — Authentication and administration

**Requirements:** FR1, FR11, SR1, SR2, FR10 (login events)

**Deliverables**
- [x] Login with institutional email and password; bcrypt hashing; password complexity policy
- [x] JWT issuing and validation with session expiry; expired session returns the user to the login screen
- [x] Role dependency (Investigator, Supervisor, Administrator) applied to every protected route
- [x] Password change; administrator-issued one-time temporary password with forced change at next sign-in
- [x] Administrator endpoints and page: create user, change role, deactivate account
- [x] Audit service writing to AUDIT_LOG; application database role has insert and read only (no update or delete)
- [x] Streamlit login screen from the Figma design

**Acceptance evidence:** TC1, TC2 (role denial part), TC18 pass; audit rows exist for sign-in and every administrative action.

---

## I2 — Case management slice

**Requirements:** FR2, SR2, FR10

**Deliverables**
- [x] Case endpoints: create, view, edit, search, prioritize, open, close
- [x] Case-level authorization: investigators see their own cases; supervisors read-only
- [x] Streamlit dashboard and case pages (status, priority, last update)
- [x] Every case action recorded in the audit log

**Acceptance evidence:** TC17 passes; TC2 passes in full (Supervisor cannot edit; unauthorized case request denied and logged).

---

## I3 — Evidence ingestion slice

**Requirements:** FR3, SR4, SR8, FR10

**Deliverables**
- [x] Upload endpoint validating extension, MIME type and size (CSV, JSON, JPG; 250 MB maximum)
- [x] SHA-256 computed while streaming; original written unaltered to the protected volume; EVIDENCE record created
- [x] Verify endpoint that re-hashes the stored file and compares it with the recorded value
- [x] Unsupported, oversized and corrupted files rejected with a safe message that exposes no server details
- [x] Streamlit upload screen with per-file status and integrity panel
- [x] Uploads and integrity checks recorded in the audit log

**Acceptance evidence:** TC3 and TC4 pass; injection-style input on the forms built so far is handled safely (TC13 partial).

---

## I4 — 25% demo and report update

**Deliverables**
- [x] Demo path works end to end: sign in, create a case, upload a file, verify its hash, view the audit log
- [x] Unit-test coverage at least 70% on core services (auth, authorization, hashing, validation)
- [x] TC15 passes: the Compose environment starts and the demo case runs (verified manually on Docker, twice)
- [x] Section 4 text with code excerpts drafted in `trace-ai/docs/25_Percent_Progress_Report.md` (Word version: `trace-ai/docs/Sections_4_and_5_Implementation_and_Testing.docx`; still to be merged into the team report)
- [x] Section 5 text with recorded results of TC1–TC4, TC17, TC18 drafted in the same file; raw output in `trace-ai/docs/test-results.txt` (Word version: `trace-ai/docs/Sections_4_and_5_Implementation_and_Testing.docx`; still to be merged into the team report)
- [x] Demo script and known issues: `trace-ai/docs/Demo_Script.md`, `trace-ai/docs/Known_Issues.md`

**Acceptance evidence:** Advisor demonstration; test results recorded in the repository.

---

## Responsibilities

| Member | Responsibility in this stage |
|---|---|
| Ibtihal | Compose and CI, authentication, RBAC, user administration, audit service, case API |
| Norah | Models, migrations and seed data, file validation, hashing and storage, verify endpoint |
| Leen | Streamlit login, dashboard, case, upload and user-administration pages |
| All | Peer review of each other's pull requests; each module ships with its tests |

## Known risks

| Risk | Handling |
|---|---|
| Streamlit's default upload limit is 200 MB | Raise to 250 MB in config; stream the file to the API instead of holding it in memory |
| Streamlit has no built-in login | Keep the JWT in session state; the API remains the only real access control |
| Append-only audit log depends on database privileges | Create a separate application database role in I1 and test the denial |
| Email used as username | Unique constraint and format validation in the API |
| UI blocked by backend delays | Build against the OpenAPI contract with mock responses |
