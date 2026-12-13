# Known issues and limits at the 25% stage

| # | Issue | Impact | Plan |
|---|---|---|---|
| 1 | No TLS (SR3). Traffic between browser, UI and API is plain HTTP | Acceptable for local demo only; do not expose to a network | Reverse proxy with TLS in the hardening stage |
| 2 | No git repository or CI pipeline | Tests are run by hand | Create the repository and add a pytest and lint workflow |
| 3 | `CASE_VIEWED` is logged on every page refresh of a case in the UI, so the audit log is noisy | More rows than real views | Log once per view session or de-duplicate in the UI |
| 4 | The audit viewer shows user and case numbers, not names or titles | Harder to read | Join user names in the next stage |
| 5 | Configurable settings (FR11.2, such as risk thresholds) are not built | Not needed until analysis exists | Add with the AI stage |
| 6 | The whole upload is held in browser memory by Streamlit before it is sent to the API | Very large files (near 250 MB) are slow | Acceptable for the prototype; the API itself streams to disk |
| 7 | Evidence hash and file are protected by file permissions, not encryption at rest | Someone with server and database owner access could replace both the file and its stored hash. The runtime database role cannot change the hash | Out of scope for the proposal; note for hardening |
| 8 | Passwords of the seed accounts come from `.env`; there is no self-service password reset | Only an administrator can issue a temporary password | By design (FR1.4) |
| 9 | Timestamps are stored in UTC and shown in UTC | May confuse users in other time zones | Display option later |
| 10 | Verified on Docker Compose with Postgres 16 and Python 3.12 images; tests run on SQLite and Python 3.13 | A Postgres-specific difference could be missed by the unit tests | Add a Postgres test job once CI exists |
| 11 | Only the login screen follows the Figma mockups closely. The case and upload screens share the colours but not the layout of Figures 4 and 5 | Screens look simpler than the proposal | Build the dashboard when timeline and alerts give it data |
