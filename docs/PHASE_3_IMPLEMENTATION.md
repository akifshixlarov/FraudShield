# FraudShield Phase 3 Implementation — Risk Scoring, Event Correlation & Alerting

**Milestone:** Phase 3 — Risk Scoring Engine, Event Correlation Engine & Alert Management System  
**Status:** Phase 3 Code, Tests & Documentation Complete; Live PostgreSQL / Docker Runtime Verification Pending  
**Phase 4 Status:** **NOT started** (case management, customer verification calls, card blocking, WebSockets, frontend dashboard, analytics, and shift handover remain out of scope and have not been started).

---

## 1. Implemented Components Overview

| Component | Module / Location | Purpose |
|---|---|---|
| Risk Scoring Engine | `backend/app/risk_scoring/engine.py`, `config.py`, `schemas.py` | Deterministic, explainable 0–100 customer risk scoring with configurable weights, diminishing returns, cross-category synergy, and correlation bonuses |
| Event Correlation Engine | `backend/app/correlation/base.py`, `engine.py`, `registry.py`, `patterns/` | Multi-event fraud pattern correlation across transactions, logins, security events, and beneficiaries with SHA-256 fingerprint idempotency |
| Alert Management System | `backend/app/alerts/service.py` | Deduplicated fraud alert creation, `NEW -> ACKNOWLEDGED -> RESOLVED` triage lifecycle, actor/timestamp tracking, and filtered pagination |
| Phase 3 ORM Models & Migration | `backend/app/models/risk_assessment.py`, `correlation_result.py`, `fraud_alert.py`, `backend/alembic/versions/0003_phase3_risk_correlation_alerts.py` | 4 new PostgreSQL tables (`risk_scoring_configs`, `correlation_results`, `risk_assessments`, `fraud_alerts`) |
| Phase 3 API Endpoints & Schemas | `backend/app/api/v1/endpoints/risk.py`, `correlation.py`, `alerts.py`, `backend/app/schemas/risk.py`, `correlation.py`, `alert.py` | 10 REST endpoints under `/api/v1/risk/*`, `/api/v1/correlation/*`, and `/api/v1/alerts/*` |
| Phase 3 Test Suite | `backend/tests/test_risk_scoring.py`, `test_correlation.py`, `test_alerts.py`, `test_phase3_api.py` | 50 unit and API tests covering scoring math, correlation windows/isolation, alert deduplication/lifecycle, and endpoint RBAC/validation |

---

## 2. Risk Scoring Methodology (`backend/app/risk_scoring/`)

`RiskScoringEngine.score()` (`backend/app/risk_scoring/engine.py`) produces a deterministic `RiskScoringResult` (`overall_score` in `0..100`) from matched `RuleEvaluationResult` items and `CorrelationPatternResult` items:

1. **Deduplication by `rule_code`:** Only `matched=True` detection results are considered, deduplicated by `rule_code`.
2. **Effective Rule Weight Resolution:** For each matched rule, weight is resolved in order:
   1. `RiskScoringConfigData.rule_weight_overrides[rule_code]`
   2. `FraudRule.default_risk_score` (from database)
   3. `DEFAULT_RULE_WEIGHT = 25`
   - Clamped to `0..100`.
3. **Per-Category Diminishing Returns & Cap (`TRANSACTION` and `ACCOUNT_TAKEOVER`):**
   - Rules within each category are sorted deterministically by `(-weight, rule_code)`.
   - For index `idx` (`0, 1, 2, ...`), `multiplier = diminishing_factor ** idx` (default `diminishing_factor = 0.70`), and `contribution = round(weight * multiplier)`.
   - Each category subtotal is capped at `category_cap` (default **`65`**).
4. **Cross-Category Synergy Bonus:**
   - If at least 1 `TRANSACTION` rule **and** at least 1 `ACCOUNT_TAKEOVER` rule matched, `cross_category_bonus` (default **`+15`**) is added.
5. **Correlation Contribution:**
   - Each matched correlation pattern adds `correlation_bonus_per_pattern` (default **`+10`** per pattern), capped at `correlation_bonus_cap` (default **`25`**).
6. **Final Score & Classification:**
   - `raw_total = tx_subtotal + ato_subtotal + synergy_bonus + correlation_contribution`
   - `overall_score = min(100, max(0, raw_total))`
   - Default `risk_level` thresholds (`0 <= low_max < medium_max < high_max < 100`):
     - `LOW`: `0–29` (`low_max = 29`)
     - `MEDIUM`: `30–59` (`medium_max = 59`)
     - `HIGH`: `60–79` (`high_max = 79`)
     - `CRITICAL`: `80–100`
7. **Configuration Persistence:** `load_scoring_config` / `save_scoring_config` (`backend/app/risk_scoring/config.py`) read and upsert the `"default"` row in `risk_scoring_configs`.

---

## 3. Event Correlation Engine (`backend/app/correlation/`)

`EventCorrelationEngine.evaluate_customer()` (`backend/app/correlation/engine.py`) evaluates all registered `BaseCorrelationPattern` implementations in `CORRELATION_PATTERN_REGISTRY` (`backend/app/correlation/registry.py`):

| Pattern Code | Pattern Name | Default Window | Module |
|---|---|---|---|
| `CORR_SUSPICIOUS_LOGIN_TO_TRANSFER` | Suspicious Login to Beneficiary & High-Value Transfer | `120` min | `backend/app/correlation/patterns/login_to_transfer.py` |
| `CORR_TRANSACTION_FRAUD_PATTERN` | Multi-Signal Transaction Fraud Pattern | `60` min | `backend/app/correlation/patterns/transaction_fraud_pattern.py` |
| `CORR_ATO_ACTIVITY` | Coordinated Account Takeover Activity | `120` min | `backend/app/correlation/patterns/ato_activity.py` |

### Idempotency & Fingerprinting
- `compute_correlation_fingerprint()` (`backend/app/correlation/base.py`) computes a deterministic **SHA-256** hex digest over canonical JSON containing `customer_id`, `pattern_code`, and sorted unique `tx_ids`, `login_ids`, `sec_ids`, and `ben_ids`.
- `correlation_results.correlation_fingerprint` has a `UNIQUE` constraint (`uq_correlation_results_correlation_fingerprint`).
- `_persist_if_new()` checks for an existing row and wraps `INSERT` in a savepoint (`with db.begin_nested():`), catching `IntegrityError` to remain idempotent under concurrent evaluations.

---

## 4. Alert Management System (`backend/app/alerts/service.py`)

### Alert Creation & Deduplication
- **Trigger Threshold:** `AlertService.create_or_deduplicate_alert()` skips alert creation (`returns (None, False)`) if `risk_assessment.overall_score < 30` **and** no correlation patterns matched. Any `MEDIUM`/`HIGH`/`CRITICAL` score (`>= 30`) or any matched correlation pattern produces/deduplicates an alert.
- **Priority Mapping:** `priority` is set equal to `risk_assessment.risk_level` (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`).
- **Deterministic `dedup_key`:** `compute_alert_dedup_key()` computes a SHA-256 hex digest over `customer_id`, sorted `rule_codes`, sorted `correlation_fingerprints`, and sorted `tx_ids`.
- **Deduplication Window:** Within `dedup_window_minutes` (default `60`, configurable `1..10080` on `/api/v1/risk/customers/{customer_id}/evaluate`), if an unresolved (`status != 'RESOLVED'`) `FraudAlert` with the same `customer_id` and `dedup_key` exists (`created_at >= utc_now() - timedelta(minutes=dedup_window_minutes)`), that alert is returned instead of creating a duplicate.
- **Concurrency Safety:** On PostgreSQL, `create_or_deduplicate_alert()` acquires `SELECT pg_advisory_xact_lock(hashtext(:key))` keyed on `dedup_key` before checking for existing alerts.

### Alert Lifecycle (`NEW -> ACKNOWLEDGED -> RESOLVED`)
- `NEW` -> `ACKNOWLEDGED` via `acknowledge_alert()` (sets `acknowledged_by`, `acknowledged_at`).
- `ACKNOWLEDGED` -> `RESOLVED` via `resolve_alert()` (sets `resolved_by`, `resolved_at`, optional `resolution_note`).
- Invalid transitions raise `InvalidAlertTransitionError` (mapped to HTTP `409 Conflict`).
- Both `acknowledge_alert()` and `resolve_alert()` load the target row with `with_for_update()` row locking (`get_alert(..., for_update=True)`).

---

## 5. Database Changes & Alembic Migration

Alembic revision `0003_phase3_risk_correlation_alerts` (`backend/alembic/versions/0003_phase3_risk_correlation_alerts.py`, `down_revision = "0002_phase2_detection_schema"`) adds 4 tables:
1. `correlation_results` — persisted pattern matches with unique `correlation_fingerprint` and JSONB source ID arrays (`source_transaction_ids`, `source_login_event_ids`, `source_security_event_ids`, `source_beneficiary_ids`).
2. `risk_scoring_configs` — scoring parameters (`low_max`, `medium_max`, `high_max`, `category_cap`, `diminishing_factor`, `cross_category_bonus`, `correlation_bonus_per_pattern`, `correlation_bonus_cap`, `rule_weight_overrides`).
3. `risk_assessments` — persisted customer risk snapshots with `overall_score` (`0..100` check), `risk_level` (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`), `contributing_rule_codes`, `rule_contributions`, `correlation_contribution`, `correlation_ids`, and `explanation`.
4. `fraud_alerts` — deduplicated alerts with `dedup_key`, `status` (`NEW`, `ACKNOWLEDGED`, `RESOLVED`), `risk_level`/`priority` (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`), triage actor/timestamp columns (`acknowledged_by`, `acknowledged_at`, `resolved_by`, `resolved_at`, `resolution_note`), and foreign keys to `customers`, `risk_assessments`, `correlation_results`, and `users`.

See [docs/DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) for the full Mermaid `erDiagram` and table specifications.

---

## 6. Phase 3 API Endpoints

Mounted under `/api/v1` via `backend/app/api/v1/router.py`:

- **Risk Scoring (`backend/app/api/v1/endpoints/risk.py`):**
  - `POST /api/v1/risk/customers/{customer_id}/evaluate` (`ANALYST` or `ADMIN`)
  - `GET /api/v1/risk/customers/{customer_id}/latest` (`ANALYST` or `ADMIN`)
  - `GET /api/v1/risk/config` (`ANALYST` or `ADMIN`)
  - `PUT /api/v1/risk/config` (`ADMIN` only)
- **Correlation (`backend/app/api/v1/endpoints/correlation.py`):**
  - `POST /api/v1/correlation/customers/{customer_id}/evaluate` (`ANALYST` or `ADMIN`)
  - `GET /api/v1/correlation/customers/{customer_id}` (`ANALYST` or `ADMIN`)
- **Alerts (`backend/app/api/v1/endpoints/alerts.py`):**
  - `GET /api/v1/alerts` (`ANALYST` or `ADMIN`)
  - `GET /api/v1/alerts/{alert_id}` (`ANALYST` or `ADMIN`)
  - `POST /api/v1/alerts/{alert_id}/acknowledge` (`ANALYST` or `ADMIN`)
  - `POST /api/v1/alerts/{alert_id}/resolve` (`ANALYST` or `ADMIN`)

See [docs/API_REFERENCE.md](API_REFERENCE.md) for full request/response schemas and query parameters.

---

## 7. Phase 4 Scope Confirmation (Not Started)

Phase 4 has **NOT** been started. The following capabilities remain unimplemented and deferred to Phase 4:
- Case management (multi-alert cases, case assignment, investigation notes)
- Customer verification calls & outreach workflows
- Automated/manual card blocking actions
- Real-time WebSocket alert streaming
- Analyst frontend dashboard & visualizations
- Operational analytics & reporting
- Shift handover workflows
