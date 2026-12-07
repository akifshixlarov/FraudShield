# FraudShield Development Setup Guide

## Prerequisites

- **Docker & Docker Compose** (for containerized PostgreSQL 16 + FastAPI)
- **Python 3.12** and **PostgreSQL 16** (if running locally outside Docker)

---

## 1. Environment Configuration (`.env.example`)

Copy `.env.example` to `.env` in the repository root:
```bash
cp .env.example .env
```

Key variables in `.env.example`:

| Variable | Default in `.env.example` | Notes |
|---|---|---|
| `APP_NAME` | `FraudShield` | FastAPI title |
| `APP_VERSION` | `0.1.0` | Reported in `/api/v1/health` |
| `ENVIRONMENT` | `development` | When `production`, default/weak `JWT_SECRET_KEY` is rejected and `--reset` is blocked |
| `JWT_SECRET_KEY` | `change-me-in-production-use-at-least-32-bytes-random-secret` | Must be >= 32 chars and non-default in `production` |
| `JWT_ALGORITHM` | `HS256` | JWT signing algorithm |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Allowed range `5..1440` |
| `DATABASE_URL` | `postgresql+psycopg://fraudshield:fraudshield_dev_password@db:5432/fraudshield` | Docker Compose service URL (`@db:5432`) |
| `TEST_DATABASE_URL` | `postgresql+psycopg://fraudshield:fraudshield_dev_password@localhost:5432/fraudshield_test` | Used by `pytest` (`tests/conftest.py`) |

> **Demo Seed Credentials:** `.env.example` defines development-only demo accounts (`admin`, `analyst1`, `analyst2`). Never use these credentials in production.

---

## 2. Docker Compose Workflow

Build and start `db` (`postgres:16-alpine`) and `backend` (`python:3.12-slim`):
```bash
docker compose up --build
```

`backend/entrypoint.sh` automatically runs `alembic upgrade head` before starting `uvicorn app.main:app --host 0.0.0.0 --port 8000`.

Seed the database in a running container:
```bash
docker compose exec backend python -m app.db.init_db
```

Stop containers:
```bash
docker compose down
```

---

## 3. Alembic Migration Commands

Run from `backend/` (or via `docker compose exec backend ...`):

```bash
# Apply all migrations up to head (0001_initial_schema)
alembic upgrade head

# Roll back all migrations to base
alembic downgrade base

# Inspect current migration revision
alembic current
```

---

## 4. Synthetic Database Seeding (`app.db.init_db`)

Run from `backend/`:

```bash
# Idempotent seed (safe to run multiple times)
python -m app.db.init_db

# Reset all tables in safe FK order and re-seed (non-production only)
python -m app.db.init_db --reset
```

Seeded record counts:
- `users`: 3 (`1 ADMIN`, `2 ANALYST`)
- `analysts`: 2
- `fraud_rules`: 8
- `customers`: 20
- `accounts`: 28
- `cards`: 24
- `devices`: 34
- `beneficiaries`: 24
- `transactions`: 140
- `login_events`: 120

---

## 5. Running Tests & Linter

`pytest` is configured in `backend/pyproject.toml` (`testpaths = ["tests"]`, `pythonpath = ["."]`, `addopts = "-v --tb=short"`).

```bash
cd backend

# Verify test discovery without requiring a database connection
pytest --collect-only

# Run full test suite against TEST_DATABASE_URL (requires running PostgreSQL)
pytest

# Run linter
ruff check .
```

> **Verification Status Note:** `pytest --collect-only` has been verified (56 tests collected). Live execution of `pytest` against `fraudshield_test` requires a running PostgreSQL instance with the `fraudshield` role and `fraudshield_test` database provisioned.
