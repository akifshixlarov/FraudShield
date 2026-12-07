# FraudShield — Phase 6.5 Security Configuration Audit

**Audit Date:** 2026-12-07  
**Scope:** Final Phase 6.5 Security Configuration & Source Audit  
**Auditor Role:** Security Engineer (Phase 6.5)  
**Target Workspace:** `cyberfraud` (FastAPI Backend, React/Vite Frontend, Docker Compose Infrastructure)

---

## 1. Executive Summary

A comprehensive security configuration and source code audit was performed across the FraudShield application stack ahead of Phase 6.5 completion. Overall, the codebase demonstrates strong foundational security controls:

- **0 Critical** and **0 High** severity findings.
- **2 Medium** severity findings (default fallback secrets in `docker-compose.yml` / unvalidated DB password in production mode, and running the backend Docker container as `root`).
- **6 Low** severity findings (no login rate limiting, Swagger/OpenAPI docs enabled in production, minor whitespace edge case in CSV formula sanitization, PostgreSQL port `5432` bound to `0.0.0.0`, plain HTTP without TLS termination in `docker-compose.yml`, and dev/test packages included in `backend/requirements.txt` + missing `.dockerignore`).
- **3 Accepted Limitations** documented with rationale (stateless JWT logout without server-side revocation, `sessionStorage` + in-memory token storage vs. `HttpOnly` cookies, and development-only default credentials in `.env.example`).

---

## 2. Severity Classification Summary

| Severity | Count | Findings |
| :--- | :---: | :--- |
| **Critical** | 0 | None |
| **High** | 0 | None |
| **Medium** | 2 | **M-01:** Fallback secrets in `docker-compose.yml` & DB password not validated in production<br>**M-02:** Backend Docker container runs as `root` user |
| **Low** | 6 | **L-01:** No rate limiting / brute-force protection on `POST /api/v1/auth/login`<br>**L-02:** OpenAPI/Swagger UI (`/docs`, `/redoc`) enabled unconditionally<br>**L-03:** CSV formula sanitizer does not strip leading `\n`, `\v`, `\f` whitespace<br>**L-04:** PostgreSQL port `5432` published to `0.0.0.0` in `docker-compose.yml`<br>**L-05:** No TLS termination / reverse proxy in `docker-compose.yml`<br>**L-06:** Dev/test dependencies in `backend/requirements.txt` & missing `.dockerignore` |
| **Informational** | 5 | **I-01:** Password complexity policy relies on length (`>= 10`) without character-class rules<br>**I-02:** `frontend/package.json` uses caret (`^`) version ranges; no CI vulnerability scanner<br>**I-03:** Pure-Python PDF builder escapes strings and strips control characters<br>**I-04:** `frontend/.env.example` contains no secrets<br>**I-05:** `vite.config.ts` dev proxy is scoped to local development |

---

## 3. Detailed Audit by Required Area

### Area 1: Authentication, JWT Config, Argon2id Password Hashing, & RBAC

**Files Inspected:**
- `backend/app/core/security.py`
- `backend/app/core/dependencies.py`
- `backend/app/core/permissions.py`
- `backend/app/api/v1/endpoints/auth.py`
- `backend/app/api/v1/endpoints/users.py`
- `backend/app/services/auth_service.py`
- `backend/app/schemas/user.py`

**Findings & Assessment:**
- **Argon2id Password Hashing (`backend/app/core/security.py:13-32`):** Uses `argon2-cffi` (`PasswordHasher`) with `time_cost=3`, `memory_cost=65536` (64 MiB), `parallelism=4`, `hash_len=32`, and `salt_len=16`. `verify_password()` safely catches `VerifyMismatchError` and `InvalidHashError` and returns `False`.
- **JWT Configuration (`backend/app/core/security.py:35-68`, `backend/app/core/config.py:27-29`):** Uses `PyJWT==2.10.1` with `HS256`. Tokens include `sub`, `role`, `iat`, `exp`, and `type="access"`. `decode_access_token()` pins `algorithms=[settings.jwt_algorithm]` (preventing algorithm-confusion attacks), requires `["sub", "exp", "iat", "type"]`, and validates `payload.get("type") == "access"`. Token expiration defaults to `60` minutes (`ge=5, le=1440`).
- **User Resolution (`backend/app/core/dependencies.py:19-51`):** `get_current_user()` parses `sub` as `uuid.UUID` and queries the database (`db.get(User, user_id)`), ensuring deleted users are rejected. `get_current_active_user()` rejects inactive accounts with HTTP `403`.
- **RBAC Enforcement (`backend/app/core/permissions.py:11-26`):** Centralized `require_roles(*allowed_roles)`, `require_admin`, and `require_analyst_or_admin` dependencies protect all API v1 routers except `/api/v1/health` and `/api/v1/auth/login`. Admin-only endpoints (`GET/POST /users`, `POST/PATCH /fraud-rules`, `PUT /risk/config`) enforce `require_admin`.
- **[Low] L-01 — No Rate Limiting on Login:** `POST /api/v1/auth/login` (`backend/app/api/v1/endpoints/auth.py:17-37`) has no per-IP or per-username rate limiting or account lockout. Because Argon2id is intentionally memory/CPU-intensive (`64 MiB` per verification), unthrottled login floods can degrade service availability.  
  *Recommendation:* Add rate limiting (e.g., `slowapi` or reverse-proxy `limit_req`) on `/api/v1/auth/login`.
- **[Informational] I-01 — Password Complexity Policy:** `UserCreate` (`backend/app/schemas/user.py:44`) enforces `min_length=10, max_length=128` without character-class rules. Length `>= 10` with Argon2id is acceptable, though adding breached-password checks or complexity rules may be considered for future phases.

---

### Area 2: Secret Management & Environment Variables

**Files Inspected:**
- `.env.example`
- `backend/app/core/config.py`
- `docker-compose.yml`
- `frontend/.env.example`

**Findings & Assessment:**
- **Production Secret Guard (`backend/app/core/config.py:31-39`):** `Settings.validate_production_secrets` rejects the default placeholder `JWT_SECRET_KEY` and any secret shorter than 32 characters when `ENVIRONMENT=production`.
- **[Medium] M-01 — Default Fallbacks in `docker-compose.yml` & Unchecked DB Password in Production:**
  - `docker-compose.yml:9,31-32` provides insecure default fallbacks (`${POSTGRES_PASSWORD:-fraudshield_dev_password}` and `${JWT_SECRET_KEY:-change-me-in-production-use-at-least-32-bytes-random-secret}`).
  - `Settings.validate_production_secrets` (`backend/app/core/config.py:31-39`) validates `jwt_secret_key` only when `environment.lower() == "production"` and does not reject default `database_url` credentials (`fraudshield_dev_password`) in production.  
  *Recommendation:* Extend `validate_production_secrets` to reject `fraudshield_dev_password` in `database_url` when `environment.lower() == "production"`, and use `:?` required-variable syntax in production Compose overrides instead of `:-` defaults.
- **[Informational] I-04 — Frontend Environment Variables:** `frontend/.env.example` only defines `VITE_API_BASE_URL=/api/v1`; no secrets are embedded in the Vite client bundle.

---

### Area 3: CORS & API Exposure

**Files Inspected:**
- `backend/app/main.py`
- `backend/app/core/config.py`
- `frontend/vite.config.ts`

**Findings & Assessment:**
- **CORS Configuration (`backend/app/main.py:20-26`, `backend/app/core/config.py:54-56`):** `CORSMiddleware` restricts `allow_origins` to `settings.cors_origins` (default `["http://localhost:5173", "http://127.0.0.1:5173"]`), with explicit `allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]` and `allow_headers=["Authorization", "Content-Type"]`. Wildcard `*` is not used.
- **[Low] L-02 — Unconditional OpenAPI / Swagger UI Exposure:** `FastAPI(...)` in `backend/app/main.py:15-18` does not disable `docs_url`, `redoc_url`, or `openapi_url` when `settings.environment == "production"`.  
  *Recommendation:* Set `docs_url=None, redoc_url=None, openapi_url=None` when `settings.environment.lower() == "production"`.
- **[Informational] I-05 — Vite Dev Proxy:** `frontend/vite.config.ts:11-18` proxies `/api` to `http://localhost:8000` for local development only.

---

### Area 4: Input Validation & Error Handling

**Files Inspected:**
- `backend/app/main.py`
- `backend/app/api/v1/endpoints/auth.py`
- `backend/app/api/v1/endpoints/health.py`
- `backend/app/api/v1/endpoints/reports.py`
- `backend/app/reporting/service.py`
- `frontend/src/api/client.ts`

**Findings & Assessment:**
- **Schema & Parameter Validation:** FastAPI + Pydantic v2 (`pydantic==2.10.4`) validate all request bodies and query parameters (e.g., bounded `limit`/`offset`, `Literal["csv", "pdf"]`, `ReportPeriod`). `ReportingService.resolve_period_window()` (`backend/app/reporting/service.py:52-86`) enforces `start_date <= end_date` and a maximum window of `366` days, mapping `ReportValidationError` to HTTP `422`.
- **Exception Handling (`backend/app/main.py:29-36`):** The global `@app.exception_handler(Exception)` returns `{"detail": "Internal server error"}` (HTTP `500`) without exposing stack traces or internal implementation details.
- **Health Check (`backend/app/api/v1/endpoints/health.py:15-36`):** Catches DB exceptions and returns `{"status": "degraded", "database": "disconnected"}` (HTTP `503`) without leaking connection strings.
- **Login Error Uniformity (`backend/app/api/v1/endpoints/auth.py:24-29`):** Returns identical `"Incorrect username or password"` (HTTP `401`) for invalid usernames and wrong passwords, preventing unauthenticated username enumeration.
- **Frontend Error Normalization (`frontend/src/api/client.ts:59-91`):** Safely extracts string/array `detail` messages into `ApiError` without unsafe HTML rendering.

---

### Area 5: SQLAlchemy / Database Safety

**Files Inspected:**
- `backend/app/db/session.py`
- `backend/app/alerts/service.py`
- `backend/app/api/v1/endpoints/health.py`
- All `backend/app/**/*.py` database query sites

**Findings & Assessment:**
- **Engine Configuration (`backend/app/db/session.py:11-16`):** Uses SQLAlchemy `2.0.36` with `pool_pre_ping=True`, `pool_size=10`, `max_overflow=20`, and `echo` disabled.
- **Query Construction:** All application queries use SQLAlchemy 2.0 ORM (`select(...)`, `delete(...)`) with bound parameters.
- **`text()` Usage Audit:** Only two `text()` calls exist in `backend/app/`:
  1. `backend/app/api/v1/endpoints/health.py:23`: `db.execute(text("SELECT 1"))` (static literal).
  2. `backend/app/alerts/service.py:128`: `db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": dedup_key})` (bound `:key` parameter).
- No SQL injection vectors or raw string-interpolated SQL statements were found.

---

### Area 6: CSV Formula Injection Protection (& PDF Sanitization)

**Files Inspected:**
- `backend/app/reporting/service.py`
- `backend/app/reporting/pdf_builder.py`

**Findings & Assessment:**
- **CSV Formula Neutralization (`backend/app/reporting/service.py:24, 161-180`):** `ReportingService.sanitize_csv_cell()` checks whether `text` or `text.lstrip(" ")` starts with `_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")` and prefixes matching values with `'`. Every cell in `export_csv()` is routed through `write_row()` -> `sanitize_csv_cell()`.
- **[Low] L-03 — Leading Whitespace Edge Case in CSV Sanitizer:** `sanitize_csv_cell()` strips only ASCII space (`text.lstrip(" ")`) before checking `_FORMULA_PREFIXES`. Leading `\n`, `\v`, or `\f` characters before a formula trigger (e.g., `"\n=1+1"`) are not stripped or prefixed.  
  *Recommendation:* Use `text.lstrip()` for the stripped check and add `"\n"` to `_FORMULA_PREFIXES`.
- **[Informational] I-03 — PDF Content-Stream Escaping (`backend/app/reporting/pdf_builder.py:18-26`):** `_sanitize_pdf_text()` replaces `\r`, `\n`, `\t` with spaces, encodes to `latin-1` (`errors="replace"`), and escapes `\`, `(`, and `)` in PDF string literals, preventing PDF stream injection.

---

### Area 7: Report Data Exposure & Authorization

**Files Inspected:**
- `backend/app/api/v1/endpoints/reports.py`
- `backend/app/reporting/service.py`
- `backend/app/operations/service.py`

**Findings & Assessment:**
- **Endpoint Authorization (`backend/app/api/v1/endpoints/reports.py:44-93`):** Both `GET /api/v1/reports` and `GET /api/v1/reports/export` enforce `require_analyst_or_admin` and pass `actor=current_user` into `ReportingService.generate_report()`.
- **Analyst Workload Scoping (`backend/app/operations/service.py:167-168`):** When `actor.role != UserRole.ADMIN`, `OperationalMetricsService.get_metrics()` filters `analyst_workload` to `User.id == actor.id`, preventing non-admin analysts from viewing other analysts' individual active/resolved case counts in JSON, CSV, and PDF reports.
- **PII & Header Safety:** Reports contain aggregate counts, rule metrics, and analyst usernames/UUIDs—no customer PII (emails, phone numbers, card numbers, or account numbers) is exported. The `Content-Disposition` filename (`reports.py:80, 92`) is constructed strictly from validated `period`, UTC `YYYYMMDD`, and validated `format` (`csv`/`pdf`), preventing header injection or path traversal.

---

### Area 8: Docker Configuration & Exposed Ports

**Files Inspected:**
- `backend/Dockerfile`
- `backend/entrypoint.sh`
- `docker-compose.yml`

**Findings & Assessment:**
- **[Medium] M-02 — Backend Container Runs as `root`:** `backend/Dockerfile:1-17` does not define a non-root `USER`, so `uvicorn` and `alembic` execute as `root` inside the container.  
  *Recommendation:* Create a dedicated unprivileged user (`adduser --disabled-password --gecos "" appuser`) and set `USER appuser` before `ENTRYPOINT`.
- **[Low] L-04 — PostgreSQL Port Exposed on All Interfaces:** `docker-compose.yml:10-11` publishes `"${POSTGRES_PORT:-5432}:5432"`, binding PostgreSQL to `0.0.0.0:5432` on the host.  
  *Recommendation:* Remove the host `ports` mapping in production (relying on the internal Docker network) or bind to `127.0.0.1:${POSTGRES_PORT:-5432}:5432` for local development.
- **[Low] L-05 — No TLS Termination in `docker-compose.yml`:** `backend` serves plain HTTP on port `8000` (`backend/entrypoint.sh:8`). In production, Bearer JWTs and login credentials require HTTPS via a reverse proxy (Nginx/Caddy/cloud load balancer).
- **[Low] L-06 — Missing `.dockerignore`:** Neither `.dockerignore` nor `backend/.dockerignore` exists, so `COPY . .` (`backend/Dockerfile:11`) copies local artifacts (e.g., tests, `.env` if present, `__pycache__`) into the image.
- **Positive Controls:** `backend/Dockerfile` uses `python:3.12-slim`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONUNBUFFERED=1`, and `pip install --no-cache-dir`. `docker-compose.yml` defines `healthcheck` for both `db` and `backend` and gates `backend` startup on `service_healthy`.

---

### Area 9: Dependency Configuration & Known Limitations

**Files Inspected:**
- `backend/requirements.txt`
- `frontend/package.json`

**Findings & Assessment:**
- **Backend Dependencies (`backend/requirements.txt`):** All 14 packages are pinned with `==` (`fastapi==0.115.6`, `uvicorn[standard]==0.34.0`, `pydantic==2.10.4`, `sqlalchemy==2.0.36`, `argon2-cffi==23.1.0`, `PyJWT==2.10.1`, `python-multipart==0.0.20`, etc.).
- **[Low] L-06 (cont.) — Dev/Test Tools in Production Requirements:** `pytest==8.3.4`, `httpx==0.28.1`, and `ruff==0.8.4` are included in `backend/requirements.txt` and installed into the Docker image.  
  *Recommendation:* Move test/lint tools to `backend/requirements-dev.txt`.
- **[Informational] I-02 — Frontend Caret Ranges & Vulnerability Scanning:** `frontend/package.json` uses caret (`^`) ranges (`react: ^18.3.1`, `axios: ^1.7.9`, `vite: ^6.0.3`), relying on `package-lock.json` for deterministic installs. Automated `pip-audit` / `npm audit` checks are not yet wired into CI.

---

### Area 10: Logging of Credentials, Tokens, or Sensitive Information

**Files Inspected:**
- `backend/app/main.py`
- `backend/app/db/init_db.py`
- `backend/app/db/session.py`
- `frontend/src/api/client.ts`
- Repository-wide search for `logger.`, `logging.`, and `print(` in `backend/app/`

**Findings & Assessment:**
- **Clean Logging Hygiene:** No passwords, password hashes, JWT tokens, or `Authorization` headers are logged anywhere in `backend/app/` or `frontend/src/api/client.ts`.
- `backend/app/main.py:32` logs `logger.exception("Unhandled application error: %s", type(exc).__name__)`.
- `backend/app/db/init_db.py:1391, 1447` logs only reset warnings and aggregate entity counts during seeding.
- `backend/app/db/session.py` leaves SQLAlchemy `echo` disabled (`False`), preventing SQL bind parameters from appearing in logs.

---

## 4. Documented Accepted Limitations

The following architectural trade-offs are **accepted for Phase 6.5** and documented for operational awareness:

1. **Stateless JWT Logout Without Server-Side Revocation (`backend/app/api/v1/endpoints/auth.py:46-57`):**
   - `POST /api/v1/auth/logout` returns `strategy="stateless_client_discard"` and relies on the client clearing the token. There is no Redis/DB token denylist.
   - *Risk & Mitigation:* A captured token remains valid until `exp` (default 60 minutes). Mitigated by short token TTLs (`JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60`) and HTTPS in production. Server-side revocation is deferred to a future phase.
2. **Frontend Token Storage in `sessionStorage` + In-Memory Variable (`frontend/src/api/client.ts:3-49`):**
   - Access tokens are stored in `inMemoryToken` backed by `sessionStorage` (`fraudshield_access_token`) rather than `HttpOnly; Secure; SameSite` cookies.
   - *Risk & Mitigation:* `sessionStorage` is isolated per browser tab and cleared when the tab closes (reducing persistence compared to `localStorage`), but remains accessible to same-origin JavaScript if an XSS vulnerability is introduced. React's default JSX escaping and avoiding `dangerouslySetInnerHTML` mitigate XSS risk; migrating to `HttpOnly` cookie sessions is a future enhancement.
3. **Development-Only Default Credentials in `.env.example` and `config.py` (`.env.example:18-33`, `backend/app/core/config.py:42-67`):**
   - `.env.example` and `Settings` defaults include demo seed credentials (`AdminDemo!2026`, `AnalystDemo!2026`) and local DB password (`fraudshield_dev_password`) to enable zero-friction local/demo setup.
   - *Risk & Mitigation:* These values are strictly for local development and must be overridden in any non-local environment. Production deployments must set `ENVIRONMENT=production`, a strong `JWT_SECRET_KEY` (>= 32 chars), and unique database/user credentials.

---

## 5. Remediation Priority Checklist (Pre-Production)

1. **[Medium]** Add a non-root `USER` to `backend/Dockerfile` (`M-02`).
2. **[Medium]** Enforce non-default `DATABASE_URL` / `POSTGRES_PASSWORD` validation when `ENVIRONMENT=production`, and remove insecure `:-` secret fallbacks from production Compose files (`M-01`).
3. **[Low]** Add rate limiting on `POST /api/v1/auth/login` (`L-01`).
4. **[Low]** Disable `/docs`, `/redoc`, and `/openapi.json` when `ENVIRONMENT=production` (`L-02`).
5. **[Low]** Place `backend` behind a TLS-terminating reverse proxy and unpublish PostgreSQL port `5432` from `0.0.0.0` (`L-04`, `L-05`).
6. **[Low]** Add `backend/.dockerignore`, split `requirements-dev.txt`, and harden `sanitize_csv_cell()` with `text.lstrip()` + `"\n"` (`L-03`, `L-06`).
