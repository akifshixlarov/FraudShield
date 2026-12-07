# FraudShield — Financial & Cyberfraud Detection Platform

**FraudShield** is a full-stack financial and cyberfraud monitoring, correlation, and SOC investigation platform combining a **FastAPI + SQLAlchemy 2.x + PostgreSQL 16** backend (`backend/`) with a **React 18 + TypeScript + Vite + Tailwind CSS** Analyst & Admin SOC Console (`frontend/`).

> **Current Scope (Phases 1–6.5):** Phases 1–6 deliver the PostgreSQL 16 schema (`0001`–`0005`), Argon2id + JWT authentication, RBAC, 14-rule Transaction & Account Takeover detection engines, risk scoring, cross-domain event correlation, deduplicated alert management, IDOR-scoped 5-tab case investigation with simulated customer verification, fraud/operational analytics, JSON/CSV/PDF reporting, shift handovers, and the React SOC Console. **Phase 7 has NOT been started.**

---

## Problem Statement & Objectives

Digital banking and payment platforms face concurrent **transaction fraud** (high-value outliers, velocity bursts, card testing, geo-anomalies) and **account takeover (ATO)** threats (untrusted devices, failed login bursts, credential/MFA tampering). Fragmented tooling forces analysts to manually stitch together payment logs, authentication events, and case notes.

**FraudShield's core objectives:**
1. **Unify Transaction & Identity Telemetry:** Evaluate both payment transactions and login/security events in a single auditable data model.
2. **Explainable, Configurable Detection:** Run deterministic `TXN_*` and `ATO_*` rules with `JSONB`-validated parameters and transparent evidence payloads.
3. **Correlate & Prioritize Risk:** Combine multi-rule signals into bounded `0–100` risk scores, cross-domain correlation patterns, and deduplicated alerts.
4. **Streamline SOC Investigation & Handovers:** Guide analysts from alert triage to structured 5-tab case investigation, simulated customer verification, operational reporting, and immutable shift handovers.

---

## Key Capabilities (Phases 1–6)

- **Phase 1 — Foundation, Auth & RBAC:** FastAPI `/api/v1` REST API, PostgreSQL 16 + SQLAlchemy 2.x + Alembic (`0001`–`0005`), Argon2id password hashing (`argon2-cffi`), HS256 JWT (`PyJWT`), strict `ADMIN` vs `ANALYST` RBAC, PCI/PII hygiene (masked card references only), and deterministic synthetic seeding (`python -m app.db.init_db`).
- **Phase 2 — Dual Detection Engines:** 14 configurable rules across `TransactionDetectionEngine` (7 `TXN_*` rules: high-amount deviation, velocity, card testing, new beneficiary, geo-anomaly, repeated declines, unusual merchant activity) and `AccountTakeoverDetectionEngine` (7 `ATO_*` rules: new device, new IP, failed login burst, geo-anomaly, password change activity, new beneficiary after login, high-value transfer after new login).
- **Phase 3 — Risk Scoring, Correlation & Alerts:** `RiskScoringEngine` (diminishing returns, category cap `65`, cross-category synergy `+15`, correlation bonus `+10`/pattern capped at `25`, `0–100` clamping -> `LOW`/`MEDIUM`/`HIGH`/`CRITICAL`), `EventCorrelationEngine` (3 multi-signal patterns with SHA-256 `correlation_fingerprint` idempotency), and `AlertService` (`dedup_key` window, PostgreSQL `pg_advisory_xact_lock`, `NEW -> ACKNOWLEDGED -> RESOLVED` lifecycle).
- **Phase 4 — Case Management & Simulated Verification:** `CaseService` (`OPEN -> IN_PROGRESS -> PENDING_CUSTOMER -> ESCALATED -> RESOLVED -> CLOSED` with IDOR-scoped analyst access), `InvestigationService` (append-only notes, customer-validated evidence, immutable activity timeline), and `VerificationService` (simulation-only `SIMULATED_PHONE_CALL`, `SIMULATED_EMAIL`, `SIMULATED_IN_APP_CONFIRMATION`).
- **Phase 5 — SOC Analyst & Admin Console:** React 18 SPA with Overview Dashboard (8 KPI cards, 3 Recharts visualizations, recent alerts/cases), Alerts triage, 5-tab Case Detail, Customers & Masked Cards, Transactions, `ADMIN`-only Fraud Rules configuration, and Settings.
- **Phase 6 — Analytics, Reporting & Shift Handovers:** `AnalyticsService` & `OperationalMetricsService` (transaction fraud, ATO, risk distribution, False Positive Rate, rule effectiveness, ack/resolve SLA & analyst workload), `ReportingService` (Daily/Weekly/Monthly JSON, CSV with formula-injection neutralization, zero-dependency `%PDF-1.4` export), and immutable `ShiftHandover` records.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Backend** | Python 3.12, FastAPI 0.115.6, Uvicorn 0.34, Pydantic v2, SQLAlchemy 2.0.36, Alembic 1.14, `psycopg[binary]` 3.2, `argon2-cffi` 23.1, `PyJWT` 2.10, `pytest`, `ruff` |
| **Database** | PostgreSQL 16 (`postgres:16-alpine`, 26 relations across migrations `0001`–`0005`) |
| **Frontend** | React 18, TypeScript 5.6, Vite 6, Tailwind CSS 3.4, React Router 6, TanStack Query 5, Axios, Recharts, Lucide React, Vitest + React Testing Library |
| **DevOps & CI** | Docker, Docker Compose, GitHub Actions CI (`.github/workflows/ci.yml` — configured, pending GitHub push) |

---

## Architecture Diagram

```mermaid
flowchart LR
    UI["SOC Console\nReact 18 / TypeScript / Vite"] -->|"HTTPS / JSON + Bearer JWT\n/api/v1/*"| API["FastAPI Backend\n/api/v1"]

    subgraph API_MODULES["FastAPI Application Modules"]
        AUTH["Auth & RBAC\nArgon2id + HS256 JWT"]
        DET["Detection Engines\n7 TXN + 7 ATO Rules"]
        RISK["Risk Scoring & Correlation\n0-100 Score + 3 Patterns"]
        ALERTS["Alert & Case Services\nDedup + 5-Tab Investigation"]
        OPS["Analytics, Reports & Handovers\nKPIs, CSV/PDF, Shift Handoff"]
    end

    API --> API_MODULES
    API_MODULES -->|"SQLAlchemy 2.x\npsycopg3"| DB[("PostgreSQL 16\n26 Relations\nAlembic 0001-0005")]
```

---

## Prerequisites & Setup

### Prerequisites
- **Docker & Docker Compose** (recommended for backend + PostgreSQL 16)
- **Node.js 20+ & npm** (for the React/Vite frontend)
- *(Optional for local non-Docker backend)* **Python 3.12** and **PostgreSQL 16**

### 1. Environment Configuration

Copy the environment template at the repository root:

```bash
cp .env.example .env
```
*(PowerShell: `Copy-Item .env.example .env`)*

> **Port Note:** `docker-compose.yml` binds PostgreSQL to `127.0.0.1:${POSTGRES_PORT:-5432}:5432`. If a local PostgreSQL instance already occupies port `5432`, set `POSTGRES_PORT=5433` in `.env` (and update `TEST_DATABASE_URL` accordingly).

### 2. Backend Startup (Docker Compose — Recommended)

1. Start PostgreSQL 16 and the FastAPI backend (`entrypoint.sh` automatically runs `alembic upgrade head` for migrations `0001`–`0005`):
   ```bash
   docker compose up --build
   ```
2. In a second terminal, initialize the deterministic synthetic dataset:
   ```bash
   docker compose exec backend python -m app.db.init_db
   ```
   *(Pass `--reset` in non-production environments to restore a clean baseline.)*
3. Verify the API & OpenAPI documentation:
   - Health check: `http://localhost:8000/api/v1/health`
   - Swagger UI: `http://localhost:8000/docs`
   - ReDoc: `http://localhost:8000/redoc`
   - OpenAPI JSON: `http://localhost:8000/openapi.json`

### 3. Local Backend Development (Without Docker)

```bash
cd backend
python -m venv .venv
# Activate .venv, then:
pip install -r requirements.txt
alembic upgrade head
python -m app.db.init_db
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 4. Frontend SOC Console (`frontend/`)

1. *(Optional)* Copy `frontend/.env.example` to `frontend/.env` (defaults to `VITE_API_BASE_URL=/api/v1` via Vite proxy to `http://localhost:8000`):
   ```bash
   cp frontend/.env.example frontend/.env
   ```
2. Install dependencies and start the Vite dev server:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
3. Open `http://localhost:5173` and sign in with the seeded demo credentials:
   - **Analyst 1:** `analyst1` / `AnalystDemo!2026`
   - **Analyst 2:** `analyst2` / `AnalystDemo!2026`
   - **Admin:** `admin` / `AdminDemo!2026`

---

## Running Tests & Production Build

### Backend (`pytest` & `ruff`)

> **Safety Guard:** `backend/tests/conftest.py` refuses to run against `DATABASE_URL` to protect development data. Always point `TEST_DATABASE_URL` to a dedicated `fraudshield_test` database.

```bash
cd backend
# PostgreSQL-backed Phase 1–2 tests (example using port 5433):
TEST_DATABASE_URL="postgresql+psycopg://fraudshield:fraudshield_dev_password@localhost:5433/fraudshield_test" \
  pytest tests/test_database.py tests/test_auth.py tests/test_rbac.py tests/test_seed.py tests/test_api.py tests/test_txn_detection.py tests/test_ato_detection.py tests/test_detection_api.py -q

# Phase 3–6 unit & API tests (SQLite-isolated):
pytest tests/test_risk_scoring.py tests/test_correlation.py tests/test_alerts.py tests/test_phase3_api.py tests/test_cases.py tests/test_phase4_api.py tests/test_dashboard_api.py tests/test_phase6_analytics_ops.py tests/test_phase6_reports_handovers.py -q

# Lint check:
ruff check .
```
*(PowerShell: `$env:TEST_DATABASE_URL="postgresql+psycopg://fraudshield:fraudshield_dev_password@localhost:5433/fraudshield_test"`)*

### Frontend (`vitest` & `vite build`)

```bash
cd frontend
npm test
npm run build
```

---

## Genuine Application Screenshots

All screenshots below were captured from the live FraudShield SOC Console backed by PostgreSQL 16 and deterministic seed data (`python -m app.db.init_db`).

### Overview Dashboard
![FraudShield Overview Dashboard](docs/demo/screenshots/dashboard.png)

### Alerts Queue & Triage
![FraudShield Alerts Queue](docs/demo/screenshots/alerts.png)

### Case Investigation Workspace
![FraudShield Case Investigation](docs/demo/screenshots/cases.png)

### Fraud & Operational Analytics
![FraudShield Analytics](docs/demo/screenshots/analytics.png)

### Shift Handovers
![FraudShield Shift Handovers](docs/demo/screenshots/handovers.png)

---

## Documentation & Demo Guides

- [docs/demo/DEMO_SCENARIOS.md](docs/demo/DEMO_SCENARIOS.md) — 6 deterministic end-to-end demo scenarios (`CUST-0001`, `CUST-0006`, `CUST-0011`, `CASE-2026-0001`, `CASE-2026-0002`, `HND-2026-0001`)
- [docs/demo/RECORDING_SCRIPT.md](docs/demo/RECORDING_SCRIPT.md) — 4-minute live demo walkthrough script
- [docs/API_REFERENCE.md](docs/API_REFERENCE.md) — `/api/v1` endpoints, OpenAPI/Swagger access, RBAC, and `curl` examples
- [docs/SECURITY_FINAL_AUDIT.md](docs/SECURITY_FINAL_AUDIT.md) — Phase 6.5 security configuration audit & accepted trade-offs
- [PROJECT_STATUS.md](PROJECT_STATUS.md) — Phase 1–6.5 completion status, test results, and Phase 7 roadmap
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Layered backend architecture
- [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md) — PostgreSQL schema, constraints, indexes, and ER diagram
- [docs/AUTHENTICATION_AND_RBAC.md](docs/AUTHENTICATION_AND_RBAC.md) — OAuth2 Bearer JWT, Argon2id, stateless logout, and RBAC matrix
- [docs/DEVELOPMENT_SETUP.md](docs/DEVELOPMENT_SETUP.md) — Environment variables, Docker Compose, Alembic, and `pytest`
- [docs/SECURITY.md](docs/SECURITY.md) — Security controls and PCI/PII hygiene

---

## Synthetic Data & Limitations

- **100% Synthetic Data:** All customers, accounts, masked cards (`**** **** **** 1001`), devices, transactions, login events, alerts, cases, and handovers are deterministically generated synthetic records.
- **No External Integrations:** There are no live banking, payment processor, card-issuing, SMS, email, or telephony integrations. Customer verification (`VerificationService`) is strictly **simulation-only**.
- **Stateless JWT Logout:** `POST /api/v1/auth/logout` uses `stateless_client_discard` (clients discard the token; no server-side Redis denylist is implemented).
- **CI Workflow Pending GitHub Push:** `.github/workflows/ci.yml` is authored for backend (`ruff`, `alembic upgrade head`, `pytest`) and frontend (`npm test`, `npm run build`), but has not yet executed on GitHub because the workspace is not yet pushed to a remote repository.
- **Phase 7 Not Started:** Real-time WebSockets, streaming ingestion, automated containment actions, login rate limiting, and ML anomaly scoring are deferred to Phase 7.
