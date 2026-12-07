# FraudShield Architecture (Phase 1)

## Architectural Style

FraudShield Phase 1 uses a **layered modular monolith** built with FastAPI and SQLAlchemy 2.x. Concerns are separated into distinct packages under `backend/app/` so that Phase 2 detection engines and alert workflows can be added without refactoring the core foundation.

```
┌──────────────────────────────────────────────────────────┐
│                 FastAPI Application                      │
│              backend/app/main.py                         │
│   Global Exception Handler + /api/v1 Router Mount        │
└───────────────────────────┬──────────────────────────────┘
                            │
┌───────────────────────────▼──────────────────────────────┐
│                API Layer (app/api/v1)                    │
│   11 Endpoint Modules + Query Validation + RBAC Guards   │
└──────────────┬─────────────────────────┬─────────────────┘
               │                         │
┌──────────────▼──────────┐   ┌──────────▼─────────────────┐
│  Schemas (app/schemas)  │   │  Services (app/services)   │
│  Pydantic v2 DTOs &     │   │  auth_service.py           │
│  PaginatedResponse[T]   │   │  user_service.py           │
└─────────────────────────┘   └──────────┬─────────────────┘
                                         │
┌────────────────────────────────────────▼─────────────────┐
│              Core Layer (app/core)                       │
│   config.py | security.py | dependencies.py | permissions│
└────────────────────────────────────────┬─────────────────┘
                                         │
┌────────────────────────────────────────▼─────────────────┐
│          Data Access Layer (app/db & app/models)         │
│   SQLAlchemy 2.x SessionLocal | 10 ORM Models | Alembic  │
└────────────────────────────────────────┬─────────────────┘
                                         │
┌────────────────────────────────────────▼─────────────────┐
│                   PostgreSQL 16                          │
└──────────────────────────────────────────────────────────┘
```

---

## Package Breakdown (`backend/app/`)

| Package | Responsibility | Key Files |
|---|---|---|
| `app/main.py` | FastAPI initialization, global unhandled exception handler (`500` without stack trace leaks), mounts `api_v1_router` at `/api/v1`. | `main.py` |
| `app/api/v1/` | Versioned HTTP routing and 11 endpoint modules (`health`, `auth`, `users`, `customers`, `accounts`, `cards`, `devices`, `beneficiaries`, `transactions`, `login_events`, `fraud_rules`). | `router.py`, `endpoints/*.py` |
| `app/core/` | Environment settings (`pydantic-settings`), Argon2id hashing & HS256 JWT (`security.py`), OAuth2 bearer token extraction (`dependencies.py`), and RBAC guards (`permissions.py`). | `config.py`, `security.py`, `dependencies.py`, `permissions.py` |
| `app/db/` | `DeclarativeBase` with deterministic Postgres constraint naming convention, `TimestampMixin`, `engine` / `SessionLocal` / `get_db`, and `init_db.py` synthetic seeding CLI. | `base.py`, `session.py`, `init_db.py` |
| `app/models/` | 10 SQLAlchemy 2.x ORM models using `Mapped[...]` type annotations and PostgreSQL `UUID(as_uuid=True)` primary keys. | `user.py`, `analyst.py`, `customer.py`, `account.py`, `card.py`, `device.py`, `beneficiary.py`, `transaction.py`, `login_event.py`, `fraud_rule.py` |
| `app/schemas/` | Pydantic v2 request/response models (`ConfigDict(from_attributes=True)`) and generic `PaginatedResponse[T]`. | `common.py`, `auth.py`, `user.py`, `fraud_rule.py`, and entity `*Out` schemas |
| `app/services/` | Business logic for authentication (`authenticate_user`, `issue_user_token`) and user/analyst provisioning (`list_users`, `create_user`). | `auth_service.py`, `user_service.py` |

---

## Technology Stack

Verified from `backend/requirements.txt` and `docker-compose.yml`:

| Component | Technology & Version | Purpose |
|---|---|---|
| Web Framework | `fastapi==0.115.6` | REST API, OpenAPI schema, dependency injection |
| ASGI Server | `uvicorn[standard]==0.34.0` | Production and development ASGI server |
| Validation & Config | `pydantic==2.10.4`, `pydantic-settings==2.7.1`, `email-validator==2.2.0` | Schema validation & `.env` configuration |
| ORM & Migrations | `sqlalchemy==2.0.36`, `alembic==1.14.0` | Relational mapping & versioned schema migrations |
| Database Driver | `psycopg[binary]==3.2.3` | PostgreSQL 16 synchronous driver (`postgresql+psycopg`) |
| Database | `postgres:16-alpine` | Primary relational datastore |
| Password Hashing | `argon2-cffi==23.1.0` | Argon2id password hashing |
| JWT | `PyJWT==2.10.1` | HS256 access token signing & verification |
| Form Parsing | `python-multipart==0.0.20` | OAuth2 `application/x-www-form-urlencoded` login form |
| Testing & Linting | `pytest==8.3.4`, `httpx==0.28.1`, `ruff==0.8.4` | Automated tests & code style enforcement |

---

## Phase 2 Extensibility

The Phase 1 architecture is structured to support Phase 2 additions cleanly:
1. **`fraud_rules` Table:** Already stores `rule_code`, `rule_category`, `default_risk_score` (`0..100`), and `is_enabled`, ready for a Phase 2 rule evaluation service.
2. **Suspicious Seed Patterns:** `backend/app/db/init_db.py` already includes deterministic suspicious transaction and login-event patterns (high-value untrusted-device transfers, rapid card declines, dormant account activity, brute-force login bursts, and impossible travel) for Phase 2 rule testing.
3. **Service Layer Isolation:** New Phase 2 modules (e.g., `detection_service.py`, `alert_service.py`, `alerts.py` endpoints, and Alembic migration `0002_*`) can plug directly into `app/services/` and `app/api/v1/router.py`.
