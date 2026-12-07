# FraudShield Phase 2 Implementation Summary

## Milestone Overview

Phase 2 implements the **Deterministic Detection Engine** for both **Transaction Fraud (`TXN_*`)** and **Account Takeover (`ATO_*`)** signals on top of the Phase 1 backend foundation:
- **Schema & Migration (`0002_phase2_detection_schema`):** Added `fraud_rules.parameters` (`JSONB`, default `'{}'::jsonb`) and the `customer_security_events` table (`backend/app/models/security_event.py`).
- **Detection Architecture (`backend/app/detection/`):** Defined `BaseDetectionRule`, `RuleEvaluationResult`, `InvalidRuleConfigError`, central `RULE_REGISTRY`, `TransactionDetectionEngine`, `AccountTakeoverDetectionEngine`, and unified `DetectionService` facade.
- **14 Deterministic Rules:** Implemented 7 transaction rules (`TXN_*`) and 7 account takeover rules (`ATO_*`), each with configurable parameters, positive-bound/type validation, disabled-rule handling, and structured explainable evidence.
- **API v1 Detection Surface:** Added 6 `/api/v1/detection/*` endpoints (`backend/app/api/v1/endpoints/detection.py`) and enforced parameter validation on `POST /api/v1/fraud-rules` and `PATCH /api/v1/fraud-rules/{rule_id}`.
- **Deterministic Seed Scenarios:** Extended `backend/app/db/init_db.py` with 14 canonical `FraudRule` records, untrusted secondary devices, scenario beneficiaries, suspicious transactions, ATO login events, and 6 `CustomerSecurityEvent` records.
- **Automated Tests:** Expanded the suite from 56 to **93 collected tests** across 8 test modules.

> **Phase 3 Boundary Confirmation:** Phase 3 (alert generation, risk scoring aggregation, analyst case/triage workflows, real-time ingestion, JWT revocation denylist, or ML scoring) has **NOT** been started.

---

## Phase 2 Workstream Responsibilities & Deliverables

| Workstream | Responsibilities & Verified Deliverables |
|---|---|
| **Detection Core & Service Facade** | `backend/app/detection/__init__.py`, `base.py` (`BaseDetectionRule`, `RuleEvaluationResult`, `InvalidRuleConfigError`), `registry.py` (`RULE_REGISTRY`, `get_registered_rule`, `validate_rule_parameters`), `engine.py` (`DetectionService`, `ResourceNotFoundError`, `UnsupportedRuleTargetError`) |
| **Transaction Detection Engine & Rules** | `backend/app/detection/transaction/engine.py` (`TransactionDetectionEngine`) and 7 rules under `backend/app/detection/transaction/rules/` (`base.py`, `high_amount_deviation.py`, `velocity.py`, `card_testing.py`, `new_beneficiary.py`, `geo_anomaly.py`, `repeated_declines.py`, `unusual_merchant_activity.py`) |
| **Account Takeover Engine & Rules** | `backend/app/detection/account_takeover/engine.py` (`AccountTakeoverDetectionEngine`) and 7 rules + helpers under `backend/app/detection/account_takeover/rules/` (`_helpers.py`, `new_device.py`, `new_ip.py`, `failed_login_burst.py`, `geo_anomaly.py`, `password_change.py`, `new_beneficiary_after_login.py`, `high_value_transfer_after_new_login.py`) |
| **Database, Migrations & Seed Scenarios** | `backend/app/models/fraud_rule.py`, `backend/app/models/security_event.py` (`CustomerSecurityEvent`), `backend/alembic/versions/0002_phase2_detection_schema.py`, `backend/app/db/init_db.py` |
| **API Endpoints & Schemas** | `backend/app/api/v1/endpoints/detection.py`, `backend/app/api/v1/endpoints/fraud_rules.py`, `backend/app/api/v1/router.py`, `backend/app/schemas/detection.py`, `backend/app/schemas/fraud_rule.py` |
| **Automated Tests** | `backend/tests/test_txn_detection.py` (16 tests), `backend/tests/test_ato_detection.py` (15 tests), `backend/tests/test_detection_api.py` (6 tests) |
| **Security Audit** | Static & design review: **PASS WITH FINDINGS** (`0` Critical, `0` High, `1` Medium fixed in `base.py`, `1` Low fixed in `fraud_rules.py`) |
| **Documentation** | `PROJECT_STATUS.md`, `docs/PHASE_2_IMPLEMENTATION.md`, `docs/PHASE_2_VERIFICATION_REPORT.md`, `docs/API_REFERENCE.md`, `docs/DATABASE_SCHEMA.md` |

---

## Architecture Decisions

1. **`fraud_rules.parameters` JSONB Column:**
   - Added `parameters` (`JSONB`, `nullable=False`, `server_default='{}'::jsonb`) to `fraud_rules` so rule thresholds and lookback windows are persisted in PostgreSQL and editable by `ADMIN` users via `PATCH /api/v1/fraud-rules/{rule_id}` without code deployments.
2. **`customer_security_events` Table:**
   - Added `customer_security_events` (`backend/app/models/security_event.py`) to record account security actions (`PASSWORD_CHANGE`, `MFA_CHANGE`) with `customer_id`, optional `device_id`, `ip_address`, `country_code`, `city`, and `event_timestamp`—supporting `ATO_PASSWORD_CHANGE_ACTIVITY` without storing secrets.
3. **`BaseDetectionRule` & `RuleEvaluationResult` Contract (`backend/app/detection/base.py`):**
   - Every rule inherits from `BaseDetectionRule`, declares `rule_code`, `default_rule_name`, `rule_category` (`"TRANSACTION"` or `"ACCOUNT_TAKEOVER"`), and `default_parameters`.
   - Every evaluation returns a Pydantic `RuleEvaluationResult` containing:
     - `rule_code`, `rule_name`, `rule_category`, `matched` (`bool`)
     - `customer_id`, `related_transaction_id` (`UUID | None`), `related_login_event_id` (`UUID | None`)
     - `detection_timestamp` (`datetime`)
     - `evidence` (`dict[str, Any]`), `explanation` (`str`), `evaluated_parameters` (`dict[str, Any]`)
   - Disabled rules (`FraudRule.is_enabled == False`) return a standardized non-matching result via `BaseDetectionRule.disabled_result(...)` with `evidence={"rule_enabled": False}`.
4. **Unified `DetectionService` Facade (`backend/app/detection/engine.py`):**
   - Coordinates `TransactionDetectionEngine` and `AccountTakeoverDetectionEngine`, validates target existence (`ResourceNotFoundError` -> HTTP `404`), and enforces rule category compatibility (`UnsupportedRuleTargetError` -> HTTP `422`).

---

## Detection Engine Directory Structure

```text
backend/app/detection/
├── __init__.py
├── base.py                              # BaseDetectionRule, RuleEvaluationResult, InvalidRuleConfigError
├── engine.py                            # DetectionService, ResourceNotFoundError, UnsupportedRuleTargetError
├── registry.py                          # RULE_REGISTRY (14 rules), get_registered_rule, validate_rule_parameters
├── transaction/
│   ├── __init__.py
│   ├── engine.py                        # TransactionDetectionEngine
│   └── rules/
│       ├── __init__.py                  # ALL_TRANSACTION_RULES
│       ├── base.py                      # BaseTransactionRule
│       ├── high_amount_deviation.py     # TXN_HIGH_AMOUNT_DEVIATION
│       ├── velocity.py                  # TXN_VELOCITY
│       ├── card_testing.py              # TXN_CARD_TESTING
│       ├── new_beneficiary.py           # TXN_NEW_BENEFICIARY
│       ├── geo_anomaly.py               # TXN_GEO_ANOMALY
│       ├── repeated_declines.py         # TXN_REPEATED_DECLINES
│       └── unusual_merchant_activity.py # TXN_UNUSUAL_MERCHANT_ACTIVITY
└── account_takeover/
    ├── __init__.py
    ├── engine.py                        # AccountTakeoverDetectionEngine
    └── rules/
        ├── __init__.py                  # ALL_ATO_RULES
        ├── _helpers.py                  # Shared ATO query & target-resolution helpers
        ├── new_device.py                # ATO_NEW_DEVICE
        ├── new_ip.py                    # ATO_NEW_IP
        ├── failed_login_burst.py        # ATO_FAILED_LOGIN_BURST
        ├── geo_anomaly.py               # ATO_GEO_ANOMALY
        ├── password_change.py           # ATO_PASSWORD_CHANGE_ACTIVITY
        ├── new_beneficiary_after_login.py # ATO_NEW_BENEFICIARY_AFTER_LOGIN
        └── high_value_transfer_after_new_login.py # ATO_HIGH_VALUE_TRANSFER_AFTER_NEW_LOGIN
```

---

## Implemented Detection Rules (14 Total)

### Transaction Rules (`TRANSACTION` — 7 Rules)

| `rule_code` | Default Rule Name | Default Parameters (`default_parameters`) |
|---|---|---|
| `TXN_HIGH_AMOUNT_DEVIATION` | High Amount Deviation | `{"multiplier": 3.0, "min_baseline_count": 3, "fallback_threshold": 5000.0}` |
| `TXN_VELOCITY` | High Transaction Velocity | `{"window_minutes": 10, "max_transactions": 5}` |
| `TXN_CARD_TESTING` | Card Testing Pattern | `{"window_minutes": 15, "max_small_amount": 15.0, "min_attempts": 3, "min_distinct_merchants": 2}` |
| `TXN_NEW_BENEFICIARY` | Transfer to Newly Added Beneficiary | `{"new_beneficiary_hours": 24, "min_amount": 500.0}` |
| `TXN_GEO_ANOMALY` | Transaction Geographic Anomaly | `{"lookback_days": 30, "impossible_travel_minutes": 120}` |
| `TXN_REPEATED_DECLINES` | Repeated Transaction Declines | `{"window_minutes": 30, "min_declines": 3}` |
| `TXN_UNUSUAL_MERCHANT_ACTIVITY` | Unusual High-Risk Merchant Activity | `{"lookback_days": 30, "high_risk_categories": ["WIRE_TRANSFER", "ELECTRONICS", "CRYPTO", "GAMBLING"], "min_amount": 1000.0}` |

### Account Takeover Rules (`ACCOUNT_TAKEOVER` — 7 Rules)

| `rule_code` | Default Rule Name | Default Parameters (`default_parameters`) |
|---|---|---|
| `ATO_NEW_DEVICE` | Login from New or Untrusted Device | `{"require_trusted": True}` |
| `ATO_NEW_IP` | Login from Unfamiliar IP Address | `{"lookback_days": 30}` |
| `ATO_FAILED_LOGIN_BURST` | Failed Login Burst | `{"window_minutes": 15, "min_failed_attempts": 4}` |
| `ATO_GEO_ANOMALY` | Login Geographic Anomaly | `{"lookback_days": 30, "impossible_travel_minutes": 120}` |
| `ATO_PASSWORD_CHANGE_ACTIVITY` | Suspicious Post-Password-Change Activity | `{"window_minutes": 60, "event_types": ["PASSWORD_CHANGE", "MFA_CHANGE"]}` |
| `ATO_NEW_BENEFICIARY_AFTER_LOGIN` | New Beneficiary Added After Suspicious Login | `{"window_minutes": 60}` |
| `ATO_HIGH_VALUE_TRANSFER_AFTER_NEW_LOGIN` | High-Value Transfer After New Login | `{"window_minutes": 60, "min_amount": 3000.0}` |

---

## Rule Configuration & Parameter Validation

1. **Resolution & Merging (`BaseDetectionRule.resolve_parameters`):**
   - Starts with a copy of the rule's `default_parameters` and merges any stored overrides from `fraud_rules.parameters`.
   - Rejects any unknown parameter key with `InvalidRuleConfigError`.
2. **Type & Bound Validation (`BaseDetectionRule._validate_parameters` + rule-level overrides):**
   - Validates each parameter against the type in `default_parameters`:
     - `bool`: must be `bool`.
     - `int`: must be `int` (explicitly rejecting `bool`, which subclasses `int` in Python) and `> 0`.
     - `float`: must be `int` or `float` (explicitly rejecting `bool`) and `> 0`.
     - `list`: must be `list` (with rule-specific non-empty string list checks where applicable, e.g., `high_risk_categories` and `event_types`).
3. **API-Level Validation (`backend/app/api/v1/endpoints/fraud_rules.py`):**
   - `POST /api/v1/fraud-rules` and `PATCH /api/v1/fraud-rules/{rule_id}` call `_validate_registered_parameters(...)` when `rule_code` is in `RULE_REGISTRY`, returning HTTP `422 Unprocessable Entity` on invalid parameters.
   - `PATCH /api/v1/fraud-rules/{rule_id}` explicitly rejects `"parameters": null` with HTTP `422 Unprocessable Entity`.

---

## API Endpoints Summary (Phase 2 Additions)

Mounted under `/api/v1/detection` (`backend/app/api/v1/endpoints/detection.py`), all requiring `ANALYST` or `ADMIN` (`require_analyst_or_admin`):
- `POST /api/v1/detection/transactions/{transaction_id}/evaluate`
- `POST /api/v1/detection/customers/{customer_id}/transactions/evaluate`
- `POST /api/v1/detection/customers/{customer_id}/account-security/evaluate`
- `GET /api/v1/detection/rules`
- `GET /api/v1/detection/rules/{rule_code}`
- `POST /api/v1/detection/rules/{rule_code}/evaluate`

See [docs/API_REFERENCE.md](API_REFERENCE.md) for full request/response schemas and query parameters.

---

## Database Changes & Alembic Migration

Migration `backend/alembic/versions/0002_phase2_detection_schema.py` (`revision = "0002_phase2_detection_schema"`, `down_revision = "0001_initial_schema"`):
- **`fraud_rules`:** Adds `parameters` (`JSONB`, `nullable=False`, `server_default='{}'::jsonb`).
- **`customer_security_events`:** Creates table with `id` (UUID PK), `customer_id` (FK -> `customers.id`, `ON DELETE CASCADE`), `device_id` (FK -> `devices.id`, `ON DELETE SET NULL`, nullable), `ip_address` (`VARCHAR(45)`), `country_code` (`VARCHAR(2)`), `city` (`VARCHAR(80)`), `event_type` (`VARCHAR(48)`), `event_timestamp` (`TIMESTAMPTZ`), `created_at` (`TIMESTAMPTZ`), plus indexes `ix_customer_security_events_customer_id` and `ix_customer_security_events_event_timestamp`.

---

## Synthetic Test Scenarios (`backend/app/db/init_db.py`)

`seed_database()` deterministically seeds:
- **14 `FraudRule` records:** All 7 `TXN_*` and 7 `ATO_*` canonical rules with default parameters.
- **Untrusted Secondary Devices:** Devices above index `26` are seeded with `is_trusted=False` for `ATO_NEW_DEVICE` evaluation.
- **Scenario Beneficiaries:** 3 Phase 2 scenario beneficiaries created shortly before suspicious transfers (`TXN_NEW_BENEFICIARY`, `ATO_NEW_BENEFICIARY_AFTER_LOGIN`).
- **Suspicious Transactions:** Deterministic Phase 2 scenario transactions covering high amount deviation, velocity bursts, card testing, new beneficiary transfers, geo anomalies, repeated declines, and high-risk merchant activity.
- **ATO Login Events & 6 `CustomerSecurityEvent` Records (`SEC-0001`..`SEC-0006`):** Password and MFA change events (`PASSWORD_CHANGE`, `MFA_CHANGE`) linked to customers and untrusted/trusted devices for post-login and post-password-change ATO rule testing.

---

## Phase 3 Status

**Phase 3 has NOT been started.** Fraud alert persistence, composite risk scoring, analyst case management/triage workflows, real-time streaming ingestion, JWT revocation denylist, and frontend UI remain out of scope for Phase 2.
