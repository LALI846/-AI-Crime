# Trace AI: 25% implementation

Secure foundation of the AI-Powered Crime Scene Reconstruction System:
authentication and roles, case management, evidence upload with SHA-256 integrity
checks, and an append-only audit log.

| Area | Requirements covered |
|---|---|
| Authentication, roles, password policy, user administration | FR1, FR11.1, SR1, SR2 |
| Case management with case-level authorization | FR2 |
| Evidence upload, validation, hashing, protected storage, verification | FR3, SR4, SR8 |
| Append-only audit log and viewer | FR10, SR6 |

Not in this stage: file parsing/EXIF, event normalization, timeline and graph,
AI analysis, PDF reports, TLS (SR3).

## Access model

| Role | Cases and evidence | Users | Audit log |
|---|---|---|---|
| Investigator | Own cases: read and write | No | No |
| Supervisor | All cases: read only | No | Read |
| Administrator | No access | Manage | Read |

## Run with Docker

```bash
cp .env.example .env     # then edit every placeholder value
docker compose up --build
```

- UI: http://localhost:8501
- API docs: http://localhost:8000/docs

With `SEED_DEMO=true` the API creates `admin@pmu.edu.sa`, `investigator@pmu.edu.sa`
and `supervisor@pmu.edu.sa`, all using `SEED_PASSWORD` from `.env`. Use this for
development only.

The API container first runs `python -m app.db_init` with the owner database
account (applies the migrations and grants), then serves requests as the restricted
`trace_app` role, which can only INSERT and SELECT on `audit_log` and `evidence`.

## Change the database schema

Edit `api/app/models.py`, then create and review a migration:

```bash
cd api
DATABASE_ADMIN_URL=sqlite:///./scratch.db ../.venv/bin/alembic upgrade head
DATABASE_ADMIN_URL=sqlite:///./scratch.db ../.venv/bin/alembic revision --autogenerate -m "describe the change"
```

`tests/test_migrations.py` fails if the models and the migrations drift apart.

## Run the tests

```bash
cd api
python -m venv ../.venv && ../.venv/bin/pip install -r requirements-dev.txt
../.venv/bin/pytest --cov=app --cov-report=term-missing
```

The tests use an in-memory SQLite database and a temporary evidence folder, so no
services are needed.

## Layout

```
api/app/        FastAPI service (routers, models, security, storage, audit)
api/migrations/ Alembic schema migrations
api/tests/      pytest suite (TC1-TC4, TC10, TC13 partial, TC17, TC18)
ui/             Streamlit front end (talks to the API only)
db/init/        Creates the least-privilege database role
```
