# FraudShield Phase 4 Implementation — Fraud Case Management, Investigation & Customer Verification

**Milestone:** Phase 4 — Fraud Case Management, Investigation Workflow & Customer Verification Simulation  
**Status:** Phase 4 Code, Tests & Documentation Complete; Live PostgreSQL / Docker Runtime Verification Pending  
**Phase 5 Status:** **NOT started** (card/account containment actions, real-time WebSockets, analyst frontend dashboard, operational analytics, and shift handover workflows remain out of scope and have not been started).

---

## 1. Implemented Components Overview

| Component | Module / Location | Purpose |
|---|---|---|
| Case Management Service | `backend/app/cases/case_service.py` | Case creation from `FraudAlert`, duplicate case prevention, analyst assignment/reassignment with `CaseAssignmentHistory`, lifecycle transitions, and structured resolution/closure |
| Investigation Service | `backend/app/cases/investigation_service.py` | Append-only categorized `InvestigationNote` records, customer-validated `CaseEvidence` linking, and chronological `CaseActivity` timeline |
| Customer Verification Simulation | `backend/app/cases/verification_service.py` | Simulation-only customer verification (`SIMULATED_PHONE_CALL`, `SIMULATED_EMAIL`, `SIMULATED_IN_APP_CONFIRMATION`) with structured outcomes and optional case status sync |
| Case Access & Domain Errors | `backend/app/cases/__init__.py` | `ensure_case_access()` IDOR guard and typed domain exceptions (`CaseNotFoundError`, `DuplicateCaseForAlertError`, `InvalidCaseTransitionError`, `CasePermissionError`, `CaseValidationError`, `VerificationNotFoundError`, `InvalidVerificationStateError`) |
| Phase 4 ORM Models & Migration | `backend/app/models/fraud_case.py`, `backend/alembic/versions/0004_phase4_case_management.py` | 7 new PostgreSQL tables (`fraud_cases`, `case_alert_links`, `case_assignment_history`, `investigation_notes`, `case_evidence`, `customer_verifications`, `case_activities`) |
| Phase 4 API Endpoints & Schemas | `backend/app/api/v1/endpoints/cases.py`, `backend/app/schemas/case.py`, `backend/app/api/v1/router.py` | 15 REST endpoints under `/api/v1/cases/*` |
| Phase 4 Test Suite | `backend/tests/test_cases.py`, `backend/tests/test_phase4_api.py` | 10 unit and API tests covering case lifecycle, assignment, duplicate prevention, investigation notes/evidence/timeline, verification simulation, and RBAC/IDOR enforcement |

---

## 2. Case Lifecycle, Assignment & Duplicate Prevention (`backend/app/cases/case_service.py`)

### Case Lifecycle State Machine
Cases progress through six validated statuses (`FraudCase.status`):
- **`OPEN`** -> `IN_PROGRESS`, `PENDING_CUSTOMER`, `ESCALATED`
- **`IN_PROGRESS`** -> `PENDING_CUSTOMER`, `ESCALATED`, `RESOLVED`
- **`PENDING_CUSTOMER`** -> `IN_PROGRESS`, `ESCALATED`, `RESOLVED`
- **`ESCALATED`** -> `IN_PROGRESS`, `RESOLVED`
- **`RESOLVED`** -> `CLOSED`
- **`CLOSED`** -> terminal state (no further transitions; notes, evidence, edits, assignments, and verifications are rejected with `InvalidCaseTransitionError` -> HTTP `409 Conflict`)

Resolution (`resolve_case()`) is permitted only from `IN_PROGRESS`, `PENDING_CUSTOMER`, or `ESCALATED`, requires a non-empty `resolution_explanation` and a valid `resolution_outcome` (`FRAUD_CONFIRMED`, `FALSE_POSITIVE`, `LEGITIMATE_ACTIVITY`, `INSUFFICIENT_EVIDENCE`, `ESCALATED`, `CUSTOMER_UNREACHABLE`), records `resolved_by` and `resolved_at`, and optionally sets `status = "CLOSED"` and `closed_at` when `close_immediately=True`. Transitioning directly via `transition_status()` to `RESOLVED` or `CLOSED` is blocked unless `resolution_outcome` is already populated.

### Duplicate Case Prevention
- `create_case_from_alert()` checks `CaseAlertLink` for an existing link to `alert_id` and creates the `FraudCase` + `CaseAlertLink` inside a `db.begin_nested()` savepoint.
- `case_alert_links.alert_id` enforces a database-level `UNIQUE` constraint (`uq_case_alert_links_alert_id`).
- Both pre-check hits and concurrent `IntegrityError` violations raise `DuplicateCaseForAlertError` (HTTP `409 Conflict`).

### Assignment & Reassignment (`CaseAssignmentHistory`)
- `assign_case()` validates that the target `assigned_analyst_id` exists and `is_active` is `True` (`_validate_active_analyst()`).
- Every initial assignment (including during `create_case_from_alert()`) and reassignment appends an immutable `CaseAssignmentHistory` row recording `previous_analyst_id`, `assigned_analyst_id`, `assigned_by`, `reason`, and `assigned_at`, plus a `CaseActivity` entry (`ANALYST_ASSIGNED` or `ANALYST_REASSIGNED`).

---

## 3. Investigation Workflow (`backend/app/cases/investigation_service.py`)

- **Append-Only Investigation Notes (`InvestigationNote`):**
  - `add_note()` appends immutable notes (no update/delete endpoints) categorized into 7 allowed values:
    `INITIAL_REVIEW`, `TRANSACTION_REVIEW`, `ACCOUNT_SECURITY_REVIEW`, `CUSTOMER_CONTACT`, `EVIDENCE_REVIEW`, `ESCALATION`, `FINAL_DECISION`.
  - Records a `NOTE_ADDED` entry in `CaseActivity`.
- **Forensic Evidence Linking (`CaseEvidence`):**
  - `add_evidence()` supports 6 `evidence_type` values: `TRANSACTION`, `LOGIN_EVENT`, `DETECTION_RESULT`, `CORRELATION_RESULT`, `ALERT`, `SECURITY_EVENT`.
  - For ORM-backed types (`Transaction`, `LoginEvent`, `CorrelationResult`, `FraudAlert`, `CustomerSecurityEvent`), `_validate_evidence_reference()` parses `reference_id` as UUID, verifies the entity exists (`404` if missing), and verifies `entity.customer_id == case.customer_id` (`422` on cross-customer mismatch). `DETECTION_RESULT` accepts a string evaluation/rule identifier (`1..64` chars).
  - Records an `EVIDENCE_LINKED` entry in `CaseActivity`.
- **Append-Only Activity Timeline (`CaseActivity`):**
  - Every mutation (`CASE_CREATED`, `CASE_UPDATED`, `PRIORITY_CHANGED`, `ANALYST_ASSIGNED`, `ANALYST_REASSIGNED`, `STATUS_CHANGED`, `CASE_RESOLVED`, `CASE_CLOSED`, `NOTE_ADDED`, `EVIDENCE_LINKED`, `VERIFICATION_INITIATED`, `VERIFICATION_COMPLETED`) appends an immutable `CaseActivity` record with `actor_id`, `activity_type`, `description`, JSONB `details`, and `created_at`.
  - `get_timeline()`, `list_notes()`, and `list_evidence()` return records ordered chronologically (`created_at ASC, id ASC`).

---

## 4. Customer Verification Simulation (`backend/app/cases/verification_service.py`)

> **Strictly Simulation-Only:** `VerificationService` performs no external telephony, SMS, email, or push-notification calls. All verification attempts are recorded strictly as internal database workflow state (`details["simulated"] = True`).

- **Supported Methods (`VALID_VERIFICATION_METHODS`):**
  - `SIMULATED_PHONE_CALL`
  - `SIMULATED_EMAIL`
  - `SIMULATED_IN_APP_CONFIRMATION`
- **Initiation (`initiate_verification()`):**
  - Rejects `CLOSED` cases (`InvalidCaseTransitionError` -> `409 Conflict`).
  - Creates a `CustomerVerification` row with `verification_status = "PENDING"`, `outcome = "PENDING"`, `initiated_by`, and `initiated_at`, and appends a `VERIFICATION_INITIATED` `CaseActivity`.
- **Completion (`complete_verification()`):**
  - Acquires `with_for_update()` row locks on both `FraudCase` and `CustomerVerification`.
  - Rejects `CLOSED` cases (`InvalidCaseTransitionError` -> `409 Conflict`) and already-`COMPLETED` verifications (`InvalidVerificationStateError` -> `409 Conflict`).
  - Supported completion outcomes (`VALID_COMPLETION_OUTCOMES`):
    - `CONFIRMED_LEGITIMATE`
    - `CONFIRMED_FRAUD`
    - `CUSTOMER_UNREACHABLE`
    - `INCONCLUSIVE`
  - Sets `verification_status = "COMPLETED"`, `outcome`, `completed_at`, and appends `VERIFICATION_COMPLETED` to `CaseActivity`.
  - When `update_case_status=True` and `case.status` is in `{"OPEN", "IN_PROGRESS", "PENDING_CUSTOMER"}`:
    - `CUSTOMER_UNREACHABLE` (when not already `PENDING_CUSTOMER`) transitions case status to `PENDING_CUSTOMER`.
    - `CONFIRMED_LEGITIMATE` or `CONFIRMED_FRAUD` (when `case.status == "PENDING_CUSTOMER"`) transitions case status to `IN_PROGRESS`.

---

## 5. RBAC & IDOR Protection (`backend/app/cases/__init__.py` & `case_service.py`)

All `/api/v1/cases/*` endpoints require `require_analyst_or_admin` (`ANALYST` or `ADMIN`, returning `401` if unauthenticated). Case-level ownership/IDOR rules are enforced in the service layer:

- **`ensure_case_access(case, actor)`:**
  - `ADMIN` users can access and modify all cases.
  - `ANALYST` users can access and modify only **unassigned** cases (`assigned_analyst_id IS NULL`) or cases **assigned to themselves** (`assigned_analyst_id == actor.id`). Accessing or mutating another analyst's assigned case raises `CasePermissionError` (HTTP `403 Forbidden`).
- **`list_cases()` Scoping:**
  - For non-`ADMIN` actors, `list_cases()` automatically applies `OR(assigned_analyst_id IS NULL, assigned_analyst_id == actor.id)` so analysts never see cases assigned to other analysts in paginated listings or totals.
- **Analyst Self-Claim vs. Admin Reassignment:**
  - On `create_case_from_alert()`: analysts may leave `assigned_analyst_id=None` or set `assigned_analyst_id=actor.id`; setting another analyst's ID raises `CasePermissionError` (`403`).
  - On `assign_case()`: analysts may only self-claim an **unassigned** case (`assigned_analyst_id is None` and `assigned_analyst_id == actor.id`). Reassigning an already-assigned case or assigning to another analyst requires `ADMIN` (`403` for non-admin).

---

## 6. Database Migration (`0004_phase4_case_management.py`)

Alembic revision `0004_phase4_case_management` (`backend/alembic/versions/0004_phase4_case_management.py`, `down_revision = "0003_phase3_risk_correlation_alerts"`) creates **7 tables**:

1. `fraud_cases` — core case record with `case_reference` (`UNIQUE`), `priority`/`status`/`resolution_outcome` `CHECK` constraints, and foreign keys to `customers`, `fraud_alerts`, and `users`.
2. `case_alert_links` — alert-to-case mapping with `UNIQUE(alert_id)` (`uq_case_alert_links_alert_id`) preventing duplicate cases per alert.
3. `case_assignment_history` — immutable audit trail of analyst assignments and reassignments.
4. `investigation_notes` — append-only categorized analyst notes (`7` allowed `category` values).
5. `case_evidence` — pinned forensic evidence references (`6` allowed `evidence_type` values).
6. `customer_verifications` — simulation-only customer outreach records (`verification_method`, `verification_status`, `outcome` `CHECK` constraints).
7. `case_activities` — immutable chronological timeline log with JSONB `details`.

See [docs/DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) for the full Mermaid `erDiagram` and table specifications.

---

## 7. Phase 4 API Contracts (`/api/v1/cases/*`)

All 15 endpoints are mounted under `/api/v1` via `backend/app/api/v1/router.py` (`backend/app/api/v1/endpoints/cases.py`):

1. `POST /api/v1/cases` — Create case from alert (`201 Created`, `CaseOut`)
2. `GET /api/v1/cases` — List cases with RBAC/IDOR scoping, filters, search, pagination (`PaginatedResponse[CaseOut]`)
3. `GET /api/v1/cases/{case_id}` — Get case detail (`CaseOut`)
4. `PATCH /api/v1/cases/{case_id}` — Update `title`, `description`, `priority` (`CaseOut`)
5. `POST /api/v1/cases/{case_id}/assign` — Self-claim (analyst) or assign/reassign (admin) (`CaseOut`)
6. `POST /api/v1/cases/{case_id}/status` — Transition case status along `ALLOWED_TRANSITIONS` (`CaseOut`)
7. `POST /api/v1/cases/{case_id}/resolve` — Resolve (and optionally close) case (`CaseOut`)
8. `POST /api/v1/cases/{case_id}/notes` — Append categorized investigation note (`201 Created`, `NoteOut`)
9. `GET /api/v1/cases/{case_id}/notes` — List case notes chronologically (`PaginatedResponse[NoteOut]`)
10. `POST /api/v1/cases/{case_id}/evidence` — Pin validated forensic evidence (`201 Created`, `EvidenceOut`)
11. `GET /api/v1/cases/{case_id}/evidence` — List pinned evidence chronologically (`PaginatedResponse[EvidenceOut]`)
12. `GET /api/v1/cases/{case_id}/timeline` — Get immutable `CaseActivity` timeline (`PaginatedResponse[CaseActivityOut]`)
13. `POST /api/v1/cases/{case_id}/verifications` — Initiate simulated customer verification (`201 Created`, `VerificationOut`)
14. `GET /api/v1/cases/{case_id}/verifications` — List case verifications chronologically (`PaginatedResponse[VerificationOut]`)
15. `POST /api/v1/cases/{case_id}/verifications/{verification_id}/complete` — Complete pending verification and optionally sync case status (`VerificationOut`)

See [docs/API_REFERENCE.md](API_REFERENCE.md) for complete request/response schemas and query parameters.

---

## 8. Phase 5 Scope Confirmation (Not Started)

Phase 5 has **NOT** been started. Card/account containment actions, real-time WebSockets, analyst frontend dashboard, operational analytics, and shift handover workflows remain out of scope for Phase 4 and unimplemented.
