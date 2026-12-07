# FraudShield API Reference (`/api/v1`)

All Phase 1–6 endpoints are mounted under `/api/v1` (`API_V1_PREFIX` in `backend/app/core/config.py`).

## OpenAPI / Swagger UI & Practical `curl` Examples

Interactive API documentation and the machine-readable schema are served directly by FastAPI when the backend is running (`http://localhost:8000`):

- **Swagger UI:** `http://localhost:8000/docs` (use **Authorize** with username/password or a Bearer JWT)
- **ReDoc:** `http://localhost:8000/redoc`
- **OpenAPI JSON:** `http://localhost:8000/openapi.json`

### 1. Login and Obtain a Bearer Token (`OAuth2PasswordRequestForm`)

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=analyst1&password=AnalystDemo!2026" \
  | python3 -c "import sys, json; print(json.load(sys.stdin)['access_token'])")
```

### 2. Evaluate Customer Risk

```bash
# Replace <CUSTOMER_UUID> with a customer ID from GET /api/v1/customers
curl -s -X POST "http://localhost:8000/api/v1/risk/customers/<CUSTOMER_UUID>/evaluate" \
  -H "Authorization: Bearer $TOKEN"
```

### 3. List Alerts & Acknowledge an Alert

```bash
# List NEW critical alerts
curl -s "http://localhost:8000/api/v1/alerts?status=NEW&risk_level=CRITICAL&limit=10" \
  -H "Authorization: Bearer $TOKEN"

# Acknowledge a specific alert
curl -s -X POST "http://localhost:8000/api/v1/alerts/<ALERT_UUID>/acknowledge" \
  -H "Authorization: Bearer $TOKEN"
```

### 4. Export Weekly Reports (CSV & PDF)

```bash
# Export Weekly CSV report (with formula-injection neutralization)
curl -s "http://localhost:8000/api/v1/reports/export?period=WEEKLY&format=csv" \
  -H "Authorization: Bearer $TOKEN" \
  -o fraudshield_weekly_report.csv

# Export Weekly PDF report
curl -s "http://localhost:8000/api/v1/reports/export?period=WEEKLY&format=pdf" \
  -H "Authorization: Bearer $TOKEN" \
  -o fraudshield_weekly_report.pdf
```

### CORS Configuration (`backend/app/main.py` & `backend/app/core/config.py`)

`CORSMiddleware` is enabled on the FastAPI app with:
- `allow_origins`: `settings.cors_origins` (default `["http://localhost:5173", "http://127.0.0.1:5173"]`, configurable via `CORS_ORIGINS`)
- `allow_credentials`: `True`
- `allow_methods`: `["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]`
- `allow_headers`: `["Authorization", "Content-Type"]`

---

## Standard Pagination Envelope

All collection endpoints return `PaginatedResponse[T]` (`backend/app/schemas/common.py`):

```json
{
  "items": [],
  "total": 140,
  "limit": 20,
  "offset": 0
}
```

- `limit`: integer, `1 <= limit <= 100` (default `20`, configured by `default_page_size` / `max_page_size`).
- `offset`: integer, `offset >= 0` (default `0`).
- Invalid UUID path parameters or out-of-range pagination bounds return HTTP `422 Unprocessable Entity`.
- Missing resource UUIDs return HTTP `404 Not Found`.

---

## Endpoint Summary

| Method | Path | RBAC | Response Schema |
|---|---|---|---|
| `GET` | `/api/v1/health` | Public | JSON (`status`, `database`, `api_version`) |
| `POST` | `/api/v1/auth/login` | Public | `TokenResponse` |
| `GET` | `/api/v1/auth/me` | `ANALYST` or `ADMIN` | `UserOut` |
| `POST` | `/api/v1/auth/logout` | `ANALYST` or `ADMIN` | `LogoutResponse` |
| `GET` | `/api/v1/users` | `ADMIN` only | `PaginatedResponse[UserOut]` |
| `POST` | `/api/v1/users` | `ADMIN` only | `UserOut` (`201 Created`) |
| `GET` | `/api/v1/customers` | `ANALYST` or `ADMIN` | `PaginatedResponse[CustomerOut]` |
| `GET` | `/api/v1/customers/{customer_id}` | `ANALYST` or `ADMIN` | `CustomerOut` |
| `GET` | `/api/v1/accounts` | `ANALYST` or `ADMIN` | `PaginatedResponse[AccountOut]` |
| `GET` | `/api/v1/accounts/{account_id}` | `ANALYST` or `ADMIN` | `AccountOut` |
| `GET` | `/api/v1/cards` | `ANALYST` or `ADMIN` | `PaginatedResponse[CardOut]` |
| `GET` | `/api/v1/cards/{card_id}` | `ANALYST` or `ADMIN` | `CardOut` |
| `GET` | `/api/v1/devices` | `ANALYST` or `ADMIN` | `PaginatedResponse[DeviceOut]` |
| `GET` | `/api/v1/devices/{device_id}` | `ANALYST` or `ADMIN` | `DeviceOut` |
| `GET` | `/api/v1/beneficiaries` | `ANALYST` or `ADMIN` | `PaginatedResponse[BeneficiaryOut]` |
| `GET` | `/api/v1/beneficiaries/{beneficiary_id}` | `ANALYST` or `ADMIN` | `BeneficiaryOut` |
| `GET` | `/api/v1/transactions` | `ANALYST` or `ADMIN` | `PaginatedResponse[TransactionOut]` |
| `GET` | `/api/v1/transactions/{transaction_id}` | `ANALYST` or `ADMIN` | `TransactionOut` |
| `GET` | `/api/v1/login-events` | `ANALYST` or `ADMIN` | `PaginatedResponse[LoginEventOut]` |
| `GET` | `/api/v1/login-events/{event_id}` | `ANALYST` or `ADMIN` | `LoginEventOut` |
| `GET` | `/api/v1/fraud-rules` | `ANALYST` or `ADMIN` | `PaginatedResponse[FraudRuleOut]` |
| `GET` | `/api/v1/fraud-rules/{rule_id}` | `ANALYST` or `ADMIN` | `FraudRuleOut` |
| `POST` | `/api/v1/fraud-rules` | `ADMIN` only | `FraudRuleOut` (`201 Created`) |
| `PATCH` | `/api/v1/fraud-rules/{rule_id}` | `ADMIN` only | `FraudRuleOut` |
| `POST` | `/api/v1/detection/transactions/{transaction_id}/evaluate` | `ANALYST` or `ADMIN` | `DetectionEvaluationResponse` |
| `POST` | `/api/v1/detection/customers/{customer_id}/transactions/evaluate` | `ANALYST` or `ADMIN` | `DetectionEvaluationResponse` |
| `POST` | `/api/v1/detection/customers/{customer_id}/account-security/evaluate` | `ANALYST` or `ADMIN` | `DetectionEvaluationResponse` |
| `GET` | `/api/v1/detection/rules` | `ANALYST` or `ADMIN` | `PaginatedResponse[FraudRuleOut]` |
| `GET` | `/api/v1/detection/rules/{rule_code}` | `ANALYST` or `ADMIN` | `FraudRuleOut` |
| `POST` | `/api/v1/detection/rules/{rule_code}/evaluate` | `ANALYST` or `ADMIN` | `DetectionEvaluationResponse` |
| `POST` | `/api/v1/risk/customers/{customer_id}/evaluate` | `ANALYST` or `ADMIN` | `RiskEvaluateResponse` |
| `GET` | `/api/v1/risk/customers/{customer_id}/latest` | `ANALYST` or `ADMIN` | `RiskAssessmentOut` |
| `GET` | `/api/v1/risk/config` | `ANALYST` or `ADMIN` | `RiskScoringConfigData` |
| `PUT` | `/api/v1/risk/config` | `ADMIN` only | `RiskScoringConfigData` |
| `POST` | `/api/v1/correlation/customers/{customer_id}/evaluate` | `ANALYST` or `ADMIN` | `CorrelationEvaluateResponse` |
| `GET` | `/api/v1/correlation/customers/{customer_id}` | `ANALYST` or `ADMIN` | `PaginatedResponse[CorrelationResultOut]` |
| `GET` | `/api/v1/alerts` | `ANALYST` or `ADMIN` | `PaginatedResponse[AlertOut]` |
| `GET` | `/api/v1/alerts/{alert_id}` | `ANALYST` or `ADMIN` | `AlertOut` |
| `POST` | `/api/v1/alerts/{alert_id}/acknowledge` | `ANALYST` or `ADMIN` | `AlertOut` |
| `POST` | `/api/v1/alerts/{alert_id}/resolve` | `ANALYST` or `ADMIN` | `AlertOut` |
| `POST` | `/api/v1/cases` | `ANALYST` or `ADMIN` | `CaseOut` (`201 Created`) |
| `GET` | `/api/v1/cases` | `ANALYST` or `ADMIN` (IDOR-scoped) | `PaginatedResponse[CaseOut]` |
| `GET` | `/api/v1/cases/{case_id}` | `ANALYST` or `ADMIN` (IDOR-scoped) | `CaseOut` |
| `PATCH` | `/api/v1/cases/{case_id}` | `ANALYST` or `ADMIN` (IDOR-scoped) | `CaseOut` |
| `POST` | `/api/v1/cases/{case_id}/assign` | `ANALYST` (self-claim) or `ADMIN` | `CaseOut` |
| `POST` | `/api/v1/cases/{case_id}/status` | `ANALYST` or `ADMIN` (IDOR-scoped) | `CaseOut` |
| `POST` | `/api/v1/cases/{case_id}/resolve` | `ANALYST` or `ADMIN` (IDOR-scoped) | `CaseOut` |
| `POST` | `/api/v1/cases/{case_id}/notes` | `ANALYST` or `ADMIN` (IDOR-scoped) | `NoteOut` (`201 Created`) |
| `GET` | `/api/v1/cases/{case_id}/notes` | `ANALYST` or `ADMIN` (IDOR-scoped) | `PaginatedResponse[NoteOut]` |
| `POST` | `/api/v1/cases/{case_id}/evidence` | `ANALYST` or `ADMIN` (IDOR-scoped) | `EvidenceOut` (`201 Created`) |
| `GET` | `/api/v1/cases/{case_id}/evidence` | `ANALYST` or `ADMIN` (IDOR-scoped) | `PaginatedResponse[EvidenceOut]` |
| `GET` | `/api/v1/cases/{case_id}/timeline` | `ANALYST` or `ADMIN` (IDOR-scoped) | `PaginatedResponse[CaseActivityOut]` |
| `POST` | `/api/v1/cases/{case_id}/verifications` | `ANALYST` or `ADMIN` (IDOR-scoped) | `VerificationOut` (`201 Created`) |
| `GET` | `/api/v1/cases/{case_id}/verifications` | `ANALYST` or `ADMIN` (IDOR-scoped) | `PaginatedResponse[VerificationOut]` |
| `POST` | `/api/v1/cases/{case_id}/verifications/{verification_id}/complete` | `ANALYST` or `ADMIN` (IDOR-scoped) | `VerificationOut` |
| `GET` | `/api/v1/dashboard/summary` | `ANALYST` or `ADMIN` (IDOR-scoped cases) | `DashboardSummaryOut` |

---

## Detailed Endpoint Specifications

### Health (`backend/app/api/v1/endpoints/health.py`)
- **`GET /api/v1/health`**
  - Executes `SELECT 1` against PostgreSQL.
  - Returns `200 OK` with `{"status": "healthy", "database": "connected", "api_version": "0.1.0"}` or `503 Service Unavailable` with `{"status": "degraded", "database": "disconnected", "api_version": "0.1.0"}`.

### Authentication (`backend/app/api/v1/endpoints/auth.py`)
- **`POST /api/v1/auth/login`**
  - Content-Type: `application/x-www-form-urlencoded` (`OAuth2PasswordRequestForm`: `username`, `password`).
  - Returns `TokenResponse`: `{"access_token": "<jwt>", "token_type": "bearer", "expires_in": 3600}`.
  - Errors: `401` on invalid credentials; `403` if `is_active` is `false`.
- **`GET /api/v1/auth/me`**
  - Requires `Authorization: Bearer <token>`.
  - Returns `UserOut` (includes nested `analyst_profile` if present; never includes `password_hash`).
- **`POST /api/v1/auth/logout`**
  - Requires `Authorization: Bearer <token>`.
  - Returns `LogoutResponse`: `{"message": "...", "strategy": "stateless_client_discard"}`.

### Users (`backend/app/api/v1/endpoints/users.py`)
- **`GET /api/v1/users`** (`ADMIN` only)
  - Query params: `limit`, `offset`.
  - Ordered by `created_at ASC, id ASC`.
- **`POST /api/v1/users`** (`ADMIN` only)
  - Body (`UserCreate`): `username` (`3..64`), `email`, `password` (`10..128`), `role` (`ADMIN` | `ANALYST`, default `ANALYST`), `is_active` (bool), optional `employee_code`, `display_name`, `department`.
  - Returns `201 Created` (`UserOut`) or `409 Conflict` if username, email, or `employee_code` already exists.

### Customers (`backend/app/api/v1/endpoints/customers.py`)
- **`GET /api/v1/customers`** (`ANALYST` or `ADMIN`)
  - Query params: `limit`, `offset`, `customer_status`, `search` (case-insensitive `ILIKE` across `customer_reference`, `first_name`, `last_name`, `email`).
  - Ordered by `created_at ASC, id ASC`.
- **`GET /api/v1/customers/{customer_id}`** (`ANALYST` or `ADMIN`)
  - Returns `CustomerOut`.

### Accounts (`backend/app/api/v1/endpoints/accounts.py`)
- **`GET /api/v1/accounts`** (`ANALYST` or `ADMIN`)
  - Query params: `limit`, `offset`, `customer_id` (UUID), `currency`, `account_status`.
  - Ordered by `created_at ASC, id ASC`.
- **`GET /api/v1/accounts/{account_id}`** (`ANALYST` or `ADMIN`)
  - Returns `AccountOut`.

### Cards (`backend/app/api/v1/endpoints/cards.py`)
- **`GET /api/v1/cards`** (`ANALYST` or `ADMIN`)
  - Query params: `limit`, `offset`, `account_id` (UUID), `card_status`.
  - Ordered by `created_at ASC, id ASC`. Returns masked `card_reference` only.
- **`GET /api/v1/cards/{card_id}`** (`ANALYST` or `ADMIN`)
  - Returns `CardOut`.

### Devices (`backend/app/api/v1/endpoints/devices.py`)
- **`GET /api/v1/devices`** (`ANALYST` or `ADMIN`)
  - Query params: `limit`, `offset`, `customer_id` (UUID), `is_trusted` (bool).
  - Ordered by `created_at ASC, id ASC`.
- **`GET /api/v1/devices/{device_id}`** (`ANALYST` or `ADMIN`)
  - Returns `DeviceOut`.

### Beneficiaries (`backend/app/api/v1/endpoints/beneficiaries.py`)
- **`GET /api/v1/beneficiaries`** (`ANALYST` or `ADMIN`)
  - Query params: `limit`, `offset`, `customer_id` (UUID), `is_active` (bool).
  - Ordered by `created_at ASC, id ASC`.
- **`GET /api/v1/beneficiaries/{beneficiary_id}`** (`ANALYST` or `ADMIN`)
  - Returns `BeneficiaryOut`.

### Transactions (`backend/app/api/v1/endpoints/transactions.py`)
- **`GET /api/v1/transactions`** (`ANALYST` or `ADMIN`)
  - Query params: `limit`, `offset`, `customer_id` (UUID), `account_id` (UUID), `transaction_status`, `transaction_type`, `start_date` (ISO 8601 datetime), `end_date` (ISO 8601 datetime).
  - Ordered newest-first: `transaction_timestamp DESC, id ASC`.
- **`GET /api/v1/transactions/{transaction_id}`** (`ANALYST` or `ADMIN`)
  - Returns `TransactionOut`.

### Login Events (`backend/app/api/v1/endpoints/login_events.py`)
- **`GET /api/v1/login-events`** (`ANALYST` or `ADMIN`)
  - Query params: `limit`, `offset`, `customer_id` (UUID), `authentication_status`, `start_date` (ISO 8601 datetime), `end_date` (ISO 8601 datetime).
  - Ordered newest-first: `event_timestamp DESC, id ASC`.
- **`GET /api/v1/login-events/{event_id}`** (`ANALYST` or `ADMIN`)
  - Returns `LoginEventOut`.

### Fraud Rules (`backend/app/api/v1/endpoints/fraud_rules.py`)
- **`GET /api/v1/fraud-rules`** (`ANALYST` or `ADMIN`)
  - Query params: `limit`, `offset`, `rule_category`, `is_enabled` (bool).
  - Ordered by `rule_code ASC, id ASC`.
- **`GET /api/v1/fraud-rules/{rule_id}`** (`ANALYST` or `ADMIN`)
  - Returns `FraudRuleOut`.
- **`POST /api/v1/fraud-rules`** (`ADMIN` only)
  - Body (`FraudRuleCreate`): `rule_code` (`^[A-Z0-9_]+$`, `3..48`), `rule_name` (`3..120`), `description` (`5..1000`), `rule_category` (`2..64`), `default_risk_score` (`0..100`), `is_enabled` (bool, default `true`), `parameters` (`dict[str, Any]`, default `{}`).
  - If `rule_code` is registered in `RULE_REGISTRY`, `parameters` is validated via `validate_rule_parameters()` (unknown keys, invalid types including booleans passed as ints/floats, or non-positive numeric bounds return `422 Unprocessable Entity`).
  - Returns `201 Created` (`FraudRuleOut`) or `409 Conflict` on duplicate `rule_code`.
- **`PATCH /api/v1/fraud-rules/{rule_id}`** (`ADMIN` only)
  - Body (`FraudRuleUpdate`): optional `rule_name`, `description`, `rule_category`, `default_risk_score`, `is_enabled`, `parameters`.
  - Explicitly passing `"parameters": null` returns `422 Unprocessable Entity` (`"Parameter 'parameters' cannot be null"`). If `rule_code` is registered in `RULE_REGISTRY`, updated `parameters` are validated via `validate_rule_parameters()` (`422` on invalid config).
  - Returns `200 OK` (`FraudRuleOut`).

### Detection (`backend/app/api/v1/endpoints/detection.py`)

All detection evaluation endpoints return `DetectionEvaluationResponse`:
```json
{
  "evaluated_count": 7,
  "matched_count": 1,
  "results": [
    {
      "rule_code": "TXN_HIGH_AMOUNT_DEVIATION",
      "rule_name": "High Amount Deviation",
      "rule_category": "TRANSACTION",
      "matched": true,
      "customer_id": "...",
      "related_transaction_id": "...",
      "related_login_event_id": null,
      "detection_timestamp": "2026-12-06T12:00:00Z",
      "evidence": {},
      "explanation": "...",
      "evaluated_parameters": {}
    }
  ]
}
```

- **`POST /api/v1/detection/transactions/{transaction_id}/evaluate`** (`ANALYST` or `ADMIN`)
  - Query param: optional `rule_codes: list[str]`.
  - Optional Body (`TransactionEvaluateRequest`): `{"rule_codes": ["TXN_..."]}` (query param takes precedence if provided).
  - Evaluates `TRANSACTION` rules against the target transaction. Returns `404` if `transaction_id` is missing; `422` if any `rule_code` is unknown or belongs to `ACCOUNT_TAKEOVER`.
- **`POST /api/v1/detection/customers/{customer_id}/transactions/evaluate`** (`ANALYST` or `ADMIN`)
  - Optional Body (`CustomerTransactionsEvaluateRequest`): `limit` (`1..100`, default `20`), `rule_codes` (`list[str] | None`).
  - Evaluates `TRANSACTION` rules across the customer's most recent transactions. Returns `404` if `customer_id` is missing; `422` on invalid `rule_codes` or category mismatch.
- **`POST /api/v1/detection/customers/{customer_id}/account-security/evaluate`** (`ANALYST` or `ADMIN`)
  - Optional Body (`CustomerSecurityEvaluateRequest`): `login_event_id` (`UUID | None`), `rule_codes` (`list[str] | None`).
  - Evaluates `ACCOUNT_TAKEOVER` rules for the customer (optionally scoped to `login_event_id`). Returns `404` if `customer_id` or `login_event_id` (for that customer) is missing; `422` on invalid `rule_codes` or category mismatch.
- **`GET /api/v1/detection/rules`** (`ANALYST` or `ADMIN`)
  - Query params: `limit`, `offset`, `rule_category`, `is_enabled` (bool).
  - Ordered by `rule_code ASC, id ASC`. Returns `PaginatedResponse[FraudRuleOut]`.
- **`GET /api/v1/detection/rules/{rule_code}`** (`ANALYST` or `ADMIN`)
  - Returns `FraudRuleOut` for the specified `rule_code`, or `404 Not Found`.
- **`POST /api/v1/detection/rules/{rule_code}/evaluate`** (`ANALYST` or `ADMIN`)
  - Body (`SingleRuleEvaluateRequest`): `customer_id` (required `UUID`), `transaction_id` (`UUID | None`), `login_event_id` (`UUID | None`).
  - Evaluates a single registered rule. Returns `404` if `rule_code`, `customer_id`, `transaction_id`, or `login_event_id` is not found; `422` if `transaction_id` is passed to an `ACCOUNT_TAKEOVER` rule or `login_event_id` is passed to a `TRANSACTION` rule.

### Risk Scoring (`backend/app/api/v1/endpoints/risk.py`)
- **`POST /api/v1/risk/customers/{customer_id}/evaluate`** (`ANALYST` or `ADMIN`)
  - Optional Body (`RiskEvaluateRequest`): `transaction_limit` (`1..100`, default `20`), `correlation_window_minutes` (`1..10080 | None`, default `None`), `dedup_window_minutes` (`1..10080`, default `60`).
  - Runs transaction + account takeover detection, evaluates correlation patterns (`persist=True`), scores customer risk (`RiskScoringEngine`), persists `RiskAssessment`, and creates or deduplicates a `FraudAlert` (`AlertService`).
  - Returns `RiskEvaluateResponse` (`assessment`, `scoring`, `correlations`, `alert`, `alert_created`, `alert_deduplicated`). Returns `404` if `customer_id` is missing; `422` on invalid rule config or payload bounds.
- **`GET /api/v1/risk/customers/{customer_id}/latest`** (`ANALYST` or `ADMIN`)
  - Returns the most recent persisted `RiskAssessmentOut` ordered by `evaluated_at DESC, created_at DESC`, or `404 Not Found` if none exists for `customer_id`.
- **`GET /api/v1/risk/config`** (`ANALYST` or `ADMIN`)
  - Returns the active `RiskScoringConfigData` (loaded from `risk_scoring_configs` row `"default"`, or validated defaults if absent).
- **`PUT /api/v1/risk/config`** (`ADMIN` only)
  - Body (`RiskScoringConfigData`): `low_max`, `medium_max`, `high_max` (`0 <= low_max < medium_max < high_max < 100`), `category_cap` (`1..100`), `diminishing_factor` (`(0, 1.0]`), `cross_category_bonus` (`>= 0`), `correlation_bonus_per_pattern` (`>= 0`), `correlation_bonus_cap` (`>= 0`), `rule_weight_overrides` (`dict[str, int]` with values `0..100`).
  - Upserts the `"default"` `RiskScoringConfig` row and returns `RiskScoringConfigData` (`422` on invalid bounds, `403` for non-admin).

### Correlation (`backend/app/api/v1/endpoints/correlation.py`)
- **`POST /api/v1/correlation/customers/{customer_id}/evaluate`** (`ANALYST` or `ADMIN`)
  - Optional Body (`CorrelationEvaluateRequest`): `window_minutes` (`1..10080 | None`, default `None`).
  - Runs transaction + account takeover detection and evaluates all registered correlation patterns (`CORR_SUSPICIOUS_LOGIN_TO_TRANSFER`, `CORR_TRANSACTION_FRAUD_PATTERN`, `CORR_ATO_ACTIVITY`), persisting unique matches by `correlation_fingerprint`.
  - Returns `CorrelationEvaluateResponse` (`customer_id`, `evaluated_patterns`, `matched_count`, `results`). Returns `404` if `customer_id` is missing.
- **`GET /api/v1/correlation/customers/{customer_id}`** (`ANALYST` or `ADMIN`)
  - Query params: `limit`, `offset`.
  - Ordered newest-first: `correlation_timestamp DESC, id ASC`. Returns `PaginatedResponse[CorrelationResultOut]`, or `404` if `customer_id` is missing.

### Alerts (`backend/app/api/v1/endpoints/alerts.py`)
- **`GET /api/v1/alerts`** (`ANALYST` or `ADMIN`)
  - Query params: `status` (`NEW` | `ACKNOWLEDGED` | `RESOLVED`), `risk_level` (`LOW` | `MEDIUM` | `HIGH` | `CRITICAL`), `priority` (`LOW` | `MEDIUM` | `HIGH` | `CRITICAL`), `customer_id` (UUID), `start_date` (ISO 8601 datetime), `end_date` (ISO 8601 datetime), `limit`, `offset`.
  - Invalid enum values return `422 Unprocessable Entity`. Ordered newest-first: `created_at DESC, id ASC`. Returns `PaginatedResponse[AlertOut]`.
- **`GET /api/v1/alerts/{alert_id}`** (`ANALYST` or `ADMIN`)
  - Returns `AlertOut`, or `404 Not Found` if `alert_id` does not exist.
- **`POST /api/v1/alerts/{alert_id}/acknowledge`** (`ANALYST` or `ADMIN`)
  - Transitions a `NEW` alert to `ACKNOWLEDGED` (sets `acknowledged_by` and `acknowledged_at`) using `with_for_update()` row locking.
  - Returns `AlertOut`, `404` if missing, or `409 Conflict` if not in `NEW` status.
- **`POST /api/v1/alerts/{alert_id}/resolve`** (`ANALYST` or `ADMIN`)
  - Optional Body (`AlertResolveRequest`): `resolution_note` (`str | None`, max `1000` chars).
  - Transitions an `ACKNOWLEDGED` alert to `RESOLVED` (sets `resolved_by`, `resolved_at`, `resolution_note`) using `with_for_update()` row locking.
  - Returns `AlertOut`, `404` if missing, or `409 Conflict` if not in `ACKNOWLEDGED` status.

### Cases (`backend/app/api/v1/endpoints/cases.py`)

> **IDOR Scoping:** All single-case and sub-resource endpoints enforce `ensure_case_access(case, actor)` (`ADMIN` accesses all cases; `ANALYST` accesses unassigned cases or cases assigned to themselves, receiving `403 Forbidden` otherwise).

- **`POST /api/v1/cases`** (`ANALYST` or `ADMIN`)
  - Body (`CaseCreateRequest`): `alert_id` (`UUID`), optional `title` (`1..200`), `description` (`1..2000`), `priority` (`LOW` | `MEDIUM` | `HIGH` | `CRITICAL`), `assigned_analyst_id` (`UUID | None`).
  - Analysts may only leave `assigned_analyst_id` unset or set it to their own user ID (`403` if assigning to another analyst).
  - Returns `201 Created` (`CaseOut`), `404` if `alert_id` or `assigned_analyst_id` is missing, `409 Conflict` if `alert_id` is already linked to a case, or `422` if target analyst is inactive.
- **`GET /api/v1/cases`** (`ANALYST` or `ADMIN`)
  - Query params: `status` (`OPEN` | `IN_PROGRESS` | `PENDING_CUSTOMER` | `ESCALATED` | `RESOLVED` | `CLOSED`), `priority` (`LOW` | `MEDIUM` | `HIGH` | `CRITICAL`), `customer_id` (`UUID`), `assigned_analyst_id` (`UUID`), `search` (`str`, max `120`, matches `case_reference` `ILIKE` or exact `customer_id` UUID), `limit`, `offset`.
  - Analysts see only unassigned cases and cases assigned to themselves; `ADMIN` sees all cases. Ordered newest-first: `created_at DESC, id ASC`.
- **`GET /api/v1/cases/{case_id}`** (`ANALYST` or `ADMIN`)
  - Returns `CaseOut`, `403` on IDOR violation, or `404` if missing.
- **`PATCH /api/v1/cases/{case_id}`** (`ANALYST` or `ADMIN`)
  - Body (`CaseUpdateRequest`): optional `title` (`1..200`), `description` (`1..2000`), `priority` (`LOW` | `MEDIUM` | `HIGH` | `CRITICAL`).
  - Returns `CaseOut`, `403` on IDOR violation, `404` if missing, or `409 Conflict` if case is `CLOSED`.
- **`POST /api/v1/cases/{case_id}/assign`** (`ANALYST` or `ADMIN`)
  - Body (`CaseAssignRequest`): `assigned_analyst_id` (`UUID`), optional `reason` (`str | None`, max `500`).
  - Analysts can only self-claim an unassigned case (`assigned_analyst_id == current_user.id`); `ADMIN` can assign or reassign any non-closed case. Appends `CaseAssignmentHistory` and `CaseActivity`.
  - Returns `CaseOut`, `403` on unauthorized assignment/reassignment, `404` if missing, `409` if `CLOSED`, or `422` if target analyst is inactive.
- **`POST /api/v1/cases/{case_id}/status`** (`ANALYST` or `ADMIN`)
  - Body (`CaseStatusRequest`): `status` (`OPEN` | `IN_PROGRESS` | `PENDING_CUSTOMER` | `ESCALATED` | `RESOLVED` | `CLOSED`), optional `reason` (`str | None`, max `500`).
  - Enforces `CaseService.ALLOWED_TRANSITIONS` and requires `resolution_outcome` before `RESOLVED`/`CLOSED`. Returns `CaseOut`, or `409 Conflict` on invalid transition.
- **`POST /api/v1/cases/{case_id}/resolve`** (`ANALYST` or `ADMIN`)
  - Body (`CaseResolveRequest`): `resolution_outcome` (`FRAUD_CONFIRMED` | `FALSE_POSITIVE` | `LEGITIMATE_ACTIVITY` | `INSUFFICIENT_EVIDENCE` | `ESCALATED` | `CUSTOMER_UNREACHABLE`), `resolution_explanation` (`5..2000`), `close_immediately` (`bool`, default `false`).
  - Permitted from `IN_PROGRESS`, `PENDING_CUSTOMER`, or `ESCALATED`. Returns `CaseOut`, or `409 Conflict` if case is not in a resolvable status.
- **`POST /api/v1/cases/{case_id}/notes`** (`ANALYST` or `ADMIN`)
  - Body (`NoteCreateRequest`): `category` (`INITIAL_REVIEW` | `TRANSACTION_REVIEW` | `ACCOUNT_SECURITY_REVIEW` | `CUSTOMER_CONTACT` | `EVIDENCE_REVIEW` | `ESCALATION` | `FINAL_DECISION`), `content` (`1..4000`).
  - Appends an immutable `InvestigationNote` and `NOTE_ADDED` `CaseActivity`. Returns `201 Created` (`NoteOut`), or `409 Conflict` if `CLOSED`.
- **`GET /api/v1/cases/{case_id}/notes`** (`ANALYST` or `ADMIN`)
  - Query params: `limit`, `offset`. Ordered chronologically (`created_at ASC, id ASC`). Returns `PaginatedResponse[NoteOut]`.
- **`POST /api/v1/cases/{case_id}/evidence`** (`ANALYST` or `ADMIN`)
  - Body (`EvidenceCreateRequest`): `evidence_type` (`TRANSACTION` | `LOGIN_EVENT` | `DETECTION_RESULT` | `CORRELATION_RESULT` | `ALERT` | `SECURITY_EVENT`), `reference_id` (`1..64`), `summary` (`1..300`).
  - Validates referenced entity exists (`404`) and belongs to `case.customer_id` (`422` on cross-customer mismatch) for ORM-backed types. Returns `201 Created` (`EvidenceOut`), or `409 Conflict` if `CLOSED`.
- **`GET /api/v1/cases/{case_id}/evidence`** (`ANALYST` or `ADMIN`)
  - Query params: `limit`, `offset`. Ordered chronologically (`created_at ASC, id ASC`). Returns `PaginatedResponse[EvidenceOut]`.
- **`GET /api/v1/cases/{case_id}/timeline`** (`ANALYST` or `ADMIN`)
  - Query params: `limit`, `offset`. Ordered chronologically (`created_at ASC, id ASC`). Returns `PaginatedResponse[CaseActivityOut]`.
- **`POST /api/v1/cases/{case_id}/verifications`** (`ANALYST` or `ADMIN`)
  - Body (`VerificationInitiateRequest`): `verification_method` (`SIMULATED_PHONE_CALL` | `SIMULATED_EMAIL` | `SIMULATED_IN_APP_CONFIRMATION`), optional `analyst_notes` (`max 1000`).
  - Strictly simulation-only (no external calls). Returns `201 Created` (`VerificationOut`), or `409 Conflict` if `CLOSED`.
- **`GET /api/v1/cases/{case_id}/verifications`** (`ANALYST` or `ADMIN`)
  - Query params: `limit`, `offset`. Ordered chronologically (`initiated_at ASC, id ASC`). Returns `PaginatedResponse[VerificationOut]`.
- **`POST /api/v1/cases/{case_id}/verifications/{verification_id}/complete`** (`ANALYST` or `ADMIN`)
  - Body (`VerificationCompleteRequest`): `outcome` (`CONFIRMED_LEGITIMATE` | `CONFIRMED_FRAUD` | `CUSTOMER_UNREACHABLE` | `INCONCLUSIVE`), optional `analyst_notes` (`max 1000`), `update_case_status` (`bool`, default `false`).
  - Rejects `CLOSED` cases and already-`COMPLETED` verifications with `409 Conflict`. Returns `VerificationOut`.

### Dashboard (`backend/app/api/v1/endpoints/dashboard.py`)
- **`GET /api/v1/dashboard/summary`** (`ANALYST` or `ADMIN`)
  - Read-only operational aggregate endpoint returning `DashboardSummaryOut`:
    - KPI counts: `total_alerts`, `new_alerts`, `critical_alerts`, `high_risk_customers`, `open_cases`, `in_progress_cases`, `resolved_cases`, `total_transactions`, `total_login_events`.
    - Chart series: `alerts_by_risk_level` (`list[CountBucket]`), `alerts_over_time` (`list[TimeSeriesBucket]`), `cases_by_status` (`list[CountBucket]`).
    - Recent activity lists: `recent_alerts` (`list[AlertOut]`), `recent_cases` (`list[CaseOut]`).
  - Case counts, `cases_by_status`, and `recent_cases` enforce analyst IDOR scoping (`ADMIN` sees all cases; `ANALYST` sees unassigned cases and cases assigned to themselves).
