# 25% demo script (about 8 minutes)

## Before the demo

```bash
cp .env.example .env        # set real secrets; keep SEED_DEMO=true for the demo
docker compose up --build   # UI http://localhost:8501, API docs http://localhost:8000/docs
```

Accounts (all use `SEED_PASSWORD` from `.env`):
`investigator@pmu.edu.sa`, `supervisor@pmu.edu.sa`, `admin@pmu.edu.sa`.
Have a small CSV ready, for example `demo_logs.csv`:

```
timestamp,user,action
2026-01-01T22:14:00Z,alice,badge_in
2026-01-01T23:02:00Z,alice,file_download
```

## Steps

| # | Do | Say / show | Requirement |
|---|---|---|---|
| 1 | Sign in with a wrong password | Generic "Invalid credentials"; the same message for an unknown user | FR1, SR1 |
| 2 | Sign in as the **investigator** | Role-aware menu: Cases and Account only | FR1.3, SR2 |
| 3 | Create a case "Demo: after-hours data access" | Appears at once with status Open and a last-update time | FR2 |
| 4 | Upload `demo_logs.csv` | The SHA-256 is shown. Compare it with `shasum -a 256 demo_logs.csv` in a terminal | FR3, SR4 |
| 5 | Select a good CSV and a text file renamed to `.jpg` together, then **Store evidence** | One status line per file: the CSV is stored, the fake image is rejected with a safe message | FR3, SR8 |
| 6 | Click **Verify integrity** | "Verified: the stored file matches its upload hash" | SR4 |
| 7 | Tamper with the stored file, then verify again (optional) | See the note below the table; shows MISMATCH | SR4 |
| 8 | Sign out, sign in as the **supervisor** | Sees all cases, no create or edit controls; edit through the API returns 403 | FR2.3, SR2 |
| 9 | Sign out, sign in as the **administrator** | Only Users and Audit log. Create a user; a one-time temporary password is shown | FR1.4, FR11 |
| 10 | Open **Audit log** | Logins, case creation, upload, integrity check, denials. Rows cannot be edited or deleted | FR10, SR6 |
| 11 | (Optional, Docker) run the SQL below | The runtime database role is refused an UPDATE or DELETE on the audit log | FR10.2 |

Tampering for step 7 (Docker):

```bash
docker compose exec api sh -c 'chmod u+w /data/evidence/*/*.csv && echo x >> /data/evidence/*/*.csv'
```

Step 11:

```bash
docker compose exec -e PGPASSWORD=$DB_APP_PASSWORD db \
  psql -h localhost -U $DB_APP_ROLE -d $POSTGRES_DB -c "delete from audit_log"
# ERROR:  permission denied for table audit_log
```

## If something goes wrong

- Upload fails in the UI but works in the API docs: check `maxUploadSize` in `ui/.streamlit/config.toml`.
- Login works but pages show "service is unreachable": the API container is still starting; wait a few seconds.
