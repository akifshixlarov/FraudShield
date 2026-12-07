# FraudShield Database Schema (Phase 1, Phase 2, Phase 3 & Phase 4)

## Overview

The relational schema consists of **22 PostgreSQL 16 tables** managed by SQLAlchemy 2.x (`backend/app/models/`) and Alembic (`0001_initial_schema.py`, `0002_phase2_detection_schema.py`, `0003_phase3_risk_correlation_alerts.py`, and `0004_phase4_case_management.py`).

### Global Schema Conventions
- **Primary Keys:** PostgreSQL `UUID(as_uuid=True)` with `uuid.uuid4` defaults.
- **Timestamps:** All date/time columns use `DateTime(timezone=True)` (`TIMESTAMP WITH TIME ZONE`) stored in UTC via `utc_now()`.
- **Monetary Precision:** Transaction amounts use `Numeric(18, 2)` (`DECIMAL(18, 2)`) with a `CHECK (amount > 0)` constraint (`ck_transactions_amount_positive`).
- **Naming Convention:** Deterministic constraint/index names (`pk_`, `fk_`, `uq_`, `ck_`, `ix_`) configured in `backend/app/db/base.py`.
- **PCI / PII Hygiene:** `cards` stores only masked `card_reference` strings (e.g., `**** **** **** 1001`); `users` stores only Argon2id `password_hash`; `login_events` never stores passwords or session tokens.

---

## Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--o| analysts : "has optional profile"
    customers ||--o{ accounts : "owns"
    customers ||--o{ devices : "uses"
    customers ||--o{ beneficiaries : "registers"
    customers ||--o{ transactions : "initiates"
    customers ||--o{ login_events : "generates"
    customers ||--o{ customer_security_events : "generates"
    accounts ||--o{ cards : "issues"
    accounts ||--o{ transactions : "settles"
    cards ||--o{ transactions : "used in (nullable)"
    beneficiaries ||--o{ transactions : "receives (nullable)"
    devices ||--o{ transactions : "originates (nullable)"
    devices ||--o{ login_events : "used in (nullable)"
    devices ||--o{ customer_security_events : "used in (nullable)"
    customers ||--o{ correlation_results : "triggers"
    customers ||--o{ risk_assessments : "assessed by"
    customers ||--o{ fraud_alerts : "flagged in"
    risk_assessments ||--o{ fraud_alerts : "generates (nullable)"
    correlation_results ||--o{ fraud_alerts : "corroborates (nullable)"
    users ||--o{ fraud_alerts : "acknowledges / resolves"
    customers ||--o{ fraud_cases : "subject of"
    fraud_alerts ||--o| case_alert_links : "linked to at most one case"
    fraud_cases ||--o{ case_alert_links : "links"
    fraud_cases ||--o{ case_assignment_history : "tracks assignments"
    fraud_cases ||--o{ investigation_notes : "contains"
    fraud_cases ||--o{ case_evidence : "pins"
    fraud_cases ||--o{ customer_verifications : "initiates"
    customers ||--o{ customer_verifications : "verified in"
    fraud_cases ||--o{ case_activities : "logs timeline"
    users ||--o{ fraud_cases : "assigned / creates / resolves"
    users ||--o{ case_assignment_history : "assigns / assigned"
    users ||--o{ investigation_notes : "authors"
    users ||--o{ case_evidence : "adds"
    users ||--o{ customer_verifications : "initiates"
    users ||--o{ case_activities : "performs"

    users {
        uuid id PK
        varchar(64) username UK
        varchar(255) email UK
        varchar(255) password_hash
        user_role_enum role
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }

    analysts {
        uuid id PK
        uuid user_id FK,UK
        varchar(32) employee_code UK
        varchar(120) display_name
        varchar(120) department
        timestamptz created_at
    }

    customers {
        uuid id PK
        varchar(32) customer_reference UK
        varchar(80) first_name
        varchar(80) last_name
        varchar(255) email UK
        varchar(32) phone_number
        varchar(32) customer_status
        timestamptz created_at
        timestamptz updated_at
    }

    accounts {
        uuid id PK
        uuid customer_id FK
        varchar(40) account_reference UK
        varchar(32) account_type
        varchar(3) currency
        varchar(32) account_status
        timestamptz created_at
        timestamptz updated_at
    }

    cards {
        uuid id PK
        uuid account_id FK
        varchar(32) card_reference UK
        varchar(32) card_type
        varchar(32) card_status
        timestamptz issued_at
        timestamptz expires_at
        timestamptz created_at
    }

    devices {
        uuid id PK
        uuid customer_id FK
        varchar(64) device_reference UK
        varchar(32) device_type
        varchar(64) operating_system
        varchar(64) browser
        timestamptz first_seen_at
        timestamptz last_seen_at
        boolean is_trusted
        timestamptz created_at
        timestamptz updated_at
    }

    beneficiaries {
        uuid id PK
        uuid customer_id FK
        varchar(40) beneficiary_reference UK
        varchar(120) beneficiary_name
        varchar(120) bank_name
        varchar(2) country_code
        boolean is_active
        timestamptz created_at
    }

    transactions {
        uuid id PK
        varchar(48) transaction_reference UK
        uuid customer_id FK
        uuid account_id FK
        uuid card_id FK
        uuid beneficiary_id FK
        uuid device_id FK
        numeric(18,2) amount
        varchar(3) currency
        varchar(120) merchant_name
        varchar(64) merchant_category
        varchar(32) transaction_type
        varchar(32) transaction_channel
        varchar(32) transaction_status
        varchar(2) country_code
        varchar(80) city
        timestamptz transaction_timestamp
        timestamptz created_at
    }

    login_events {
        uuid id PK
        uuid customer_id FK
        uuid device_id FK
        varchar(45) ip_address
        varchar(2) country_code
        varchar(80) city
        varchar(32) authentication_method
        varchar(32) authentication_status
        timestamptz event_timestamp
        timestamptz created_at
    }

    fraud_rules {
        uuid id PK
        varchar(48) rule_code UK
        varchar(120) rule_name
        text description
        varchar(64) rule_category
        integer default_risk_score
        boolean is_enabled
        jsonb parameters
        timestamptz created_at
        timestamptz updated_at
    }

    customer_security_events {
        uuid id PK
        uuid customer_id FK
        uuid device_id FK
        varchar(45) ip_address
        varchar(2) country_code
        varchar(80) city
        varchar(48) event_type
        timestamptz event_timestamp
        timestamptz created_at
    }

    risk_scoring_configs {
        uuid id PK
        varchar(64) config_name UK
        integer low_max
        integer medium_max
        integer high_max
        integer category_cap
        numeric(4,2) diminishing_factor
        integer cross_category_bonus
        integer correlation_bonus_per_pattern
        integer correlation_bonus_cap
        jsonb rule_weight_overrides
        timestamptz created_at
        timestamptz updated_at
    }

    correlation_results {
        uuid id PK
        uuid customer_id FK
        varchar(64) pattern_code
        varchar(120) pattern_name
        varchar(128) correlation_fingerprint UK
        integer window_minutes
        jsonb matched_rule_codes
        jsonb source_transaction_ids
        jsonb source_login_event_ids
        jsonb source_security_event_ids
        jsonb source_beneficiary_ids
        jsonb evidence
        text explanation
        timestamptz correlation_timestamp
        timestamptz created_at
    }

    risk_assessments {
        uuid id PK
        uuid customer_id FK
        integer overall_score
        varchar(16) risk_level
        jsonb contributing_rule_codes
        jsonb rule_contributions
        integer correlation_contribution
        jsonb correlation_ids
        text explanation
        timestamptz evaluated_at
        timestamptz created_at
    }

    fraud_alerts {
        uuid id PK
        uuid customer_id FK
        uuid risk_assessment_id FK
        uuid correlation_result_id FK
        varchar(128) dedup_key
        jsonb related_transaction_ids
        jsonb related_rule_codes
        integer risk_score
        varchar(16) risk_level
        varchar(16) priority
        varchar(24) status
        varchar(200) title
        text description
        jsonb evidence
        uuid acknowledged_by FK
        timestamptz acknowledged_at
        uuid resolved_by FK
        timestamptz resolved_at
        text resolution_note
        timestamptz created_at
        timestamptz updated_at
    }

    fraud_cases {
        uuid id PK
        varchar(40) case_reference UK
        uuid customer_id FK
        uuid primary_alert_id FK
        uuid assigned_analyst_id FK
        uuid created_by FK
        varchar(200) title
        text description
        varchar(16) priority
        varchar(24) status
        varchar(32) resolution_outcome
        text resolution_explanation
        uuid resolved_by FK
        timestamptz resolved_at
        timestamptz closed_at
        timestamptz created_at
        timestamptz updated_at
    }

    case_alert_links {
        uuid id PK
        uuid case_id FK
        uuid alert_id FK,UK
        timestamptz linked_at
    }

    case_assignment_history {
        uuid id PK
        uuid case_id FK
        uuid previous_analyst_id FK
        uuid assigned_analyst_id FK
        uuid assigned_by FK
        text reason
        timestamptz assigned_at
    }

    investigation_notes {
        uuid id PK
        uuid case_id FK
        uuid author_id FK
        varchar(32) category
        text content
        timestamptz created_at
    }

    case_evidence {
        uuid id PK
        uuid case_id FK
        uuid added_by FK
        varchar(32) evidence_type
        varchar(64) reference_id
        varchar(300) summary
        timestamptz created_at
    }

    customer_verifications {
        uuid id PK
        uuid case_id FK
        uuid customer_id FK
        uuid initiated_by FK
        varchar(40) verification_method
        varchar(24) verification_status
        varchar(32) outcome
        text analyst_notes
        timestamptz initiated_at
        timestamptz completed_at
    }

    case_activities {
        uuid id PK
        uuid case_id FK
        uuid actor_id FK
        varchar(40) activity_type
        text description
        jsonb details
        timestamptz created_at
    }
```

---

## Table Specifications

### 1. `users` (`backend/app/models/user.py`)
- **Purpose:** Application authentication & RBAC (`ADMIN`, `ANALYST`).
- **Enum:** `user_role_enum` (`ADMIN`, `ANALYST`), default `ANALYST`.
- **Unique & Indexed Columns:** `username` (unique, indexed), `email` (unique, indexed).
- **Timestamps:** `created_at`, `updated_at` (`TimestampMixin`).

### 2. `analysts` (`backend/app/models/analyst.py`)
- **Purpose:** Operational profile linked 1:1 with `users`.
- **Foreign Keys:** `user_id -> users.id` (`ON DELETE CASCADE`, `UNIQUE`).
- **Unique & Indexed Columns:** `employee_code` (unique, indexed).

### 3. `customers` (`backend/app/models/customer.py`)
- **Purpose:** Synthetic bank customer master records.
- **Unique & Indexed Columns:** `customer_reference` (unique, indexed), `email` (unique, indexed).
- **Timestamps:** `created_at`, `updated_at`.

### 4. `accounts` (`backend/app/models/account.py`)
- **Purpose:** Bank accounts owned by customers.
- **Foreign Keys:** `customer_id -> customers.id` (`ON DELETE CASCADE`, indexed).
- **Unique & Indexed Columns:** `account_reference` (unique, indexed).
- **Timestamps:** `created_at`, `updated_at`.

### 5. `cards` (`backend/app/models/card.py`)
- **Purpose:** Payment cards linked to accounts (masked reference only).
- **Foreign Keys:** `account_id -> accounts.id` (`ON DELETE CASCADE`, indexed).
- **Unique & Indexed Columns:** `card_reference` (unique, indexed).

### 6. `devices` (`backend/app/models/device.py`)
- **Purpose:** Customer device metadata and trust flag (`is_trusted`).
- **Foreign Keys:** `customer_id -> customers.id` (`ON DELETE CASCADE`, indexed).
- **Unique & Indexed Columns:** `device_reference` (unique, indexed).
- **Timestamps:** `created_at`, `updated_at`.

### 7. `beneficiaries` (`backend/app/models/beneficiary.py`)
- **Purpose:** Registered transfer recipients for customers.
- **Foreign Keys:** `customer_id -> customers.id` (`ON DELETE CASCADE`, indexed).
- **Unique & Indexed Columns:** `beneficiary_reference` (unique, indexed).

### 8. `transactions` (`backend/app/models/transaction.py`)
- **Purpose:** Financial transaction telemetry across `POS`, `WEB`, `MOBILE_APP`, `ATM`, and `SWIFT` channels.
- **Foreign Keys:**
  - `customer_id -> customers.id` (`ON DELETE RESTRICT`)
  - `account_id -> accounts.id` (`ON DELETE RESTRICT`)
  - `card_id -> cards.id` (`ON DELETE SET NULL`, nullable)
  - `beneficiary_id -> beneficiaries.id` (`ON DELETE SET NULL`, nullable)
  - `device_id -> devices.id` (`ON DELETE SET NULL`, nullable)
- **Constraints:**
  - `CHECK (amount > 0)` (`ck_transactions_amount_positive`)
  - `UNIQUE (transaction_reference)`
- **Indexes:** `ix_transactions_customer_id`, `ix_transactions_account_id`, `ix_transactions_transaction_timestamp`, `ix_transactions_transaction_reference`.

### 9. `login_events` (`backend/app/models/login_event.py`)
- **Purpose:** Customer authentication telemetry (`ip_address` up to 45 chars for IPv4/IPv6).
- **Foreign Keys:**
  - `customer_id -> customers.id` (`ON DELETE CASCADE`)
  - `device_id -> devices.id` (`ON DELETE SET NULL`, nullable)
- **Indexes:** `ix_login_events_customer_id`, `ix_login_events_event_timestamp`.

### 10. `fraud_rules` (`backend/app/models/fraud_rule.py`)
- **Purpose:** Extensible fraud rule configuration metadata and JSONB parameter overrides (`parameters`, added in Phase 2 migration `0002_phase2_detection_schema`).
- **Columns Added in Phase 2:** `parameters` (`JSONB`, `NOT NULL`, default `'{}'::jsonb`).
- **Constraints:**
  - `CHECK (default_risk_score >= 0 AND default_risk_score <= 100)` (`ck_fraud_rules_risk_score_range`)
  - `UNIQUE (rule_code)` (indexed)
- **Timestamps:** `created_at`, `updated_at`.

### 11. `customer_security_events` (`backend/app/models/security_event.py`)
- **Purpose:** Customer account security telemetry (`PASSWORD_CHANGE`, `MFA_CHANGE`) added in Phase 2 migration `0002_phase2_detection_schema`; never stores passwords or secrets.
- **Foreign Keys:**
  - `customer_id -> customers.id` (`ON DELETE CASCADE`)
  - `device_id -> devices.id` (`ON DELETE SET NULL`, nullable)
- **Indexes:** `ix_customer_security_events_customer_id`, `ix_customer_security_events_event_timestamp`.
- **Timestamps:** `event_timestamp`, `created_at`.

### 12. `risk_scoring_configs` (`backend/app/models/risk_assessment.py`)
- **Purpose:** Configurable deterministic risk scoring thresholds, diminishing-returns factor (`Numeric(4, 2)`), caps, bonuses, and `rule_weight_overrides` (`JSONB`) added in Phase 3 migration `0003_phase3_risk_correlation_alerts`.
- **Unique Constraints:** `UNIQUE (config_name)` (`uq_risk_scoring_configs_config_name`).
- **Timestamps:** `created_at`, `updated_at` (`TimestampMixin`).

### 13. `correlation_results` (`backend/app/models/correlation_result.py`)
- **Purpose:** Persisted multi-event fraud correlation pattern matches (`CORR_SUSPICIOUS_LOGIN_TO_TRANSFER`, `CORR_TRANSACTION_FRAUD_PATTERN`, `CORR_ATO_ACTIVITY`) added in Phase 3 migration `0003_phase3_risk_correlation_alerts`.
- **Foreign Keys:** `customer_id -> customers.id` (`ON DELETE CASCADE`).
- **Unique Constraints:** `UNIQUE (correlation_fingerprint)` (`uq_correlation_results_correlation_fingerprint`, SHA-256 hex digest).
- **Indexes:** `ix_correlation_results_customer_id`, `ix_correlation_results_correlation_timestamp`.
- **Timestamps:** `correlation_timestamp`, `created_at`.

### 14. `risk_assessments` (`backend/app/models/risk_assessment.py`)
- **Purpose:** Persisted customer risk score snapshots with rule-level explainability (`contributing_rule_codes`, `rule_contributions`) and correlation links (`correlation_contribution`, `correlation_ids`) added in Phase 3 migration `0003_phase3_risk_correlation_alerts`.
- **Foreign Keys:** `customer_id -> customers.id` (`ON DELETE CASCADE`).
- **Constraints:**
  - `CHECK (overall_score >= 0 AND overall_score <= 100)` (`ck_risk_assessments_overall_score_range`)
  - `CHECK (risk_level IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL'))` (`ck_risk_assessments_valid_risk_level`)
- **Indexes:** `ix_risk_assessments_customer_id`, `ix_risk_assessments_evaluated_at`.
- **Timestamps:** `evaluated_at`, `created_at`.

### 15. `fraud_alerts` (`backend/app/models/fraud_alert.py`)
- **Purpose:** Deduplicated fraud alerts generated from risk assessments and correlation matches with analyst triage lifecycle (`NEW -> ACKNOWLEDGED -> RESOLVED`) added in Phase 3 migration `0003_phase3_risk_correlation_alerts`.
- **Foreign Keys:**
  - `customer_id -> customers.id` (`ON DELETE CASCADE`)
  - `risk_assessment_id -> risk_assessments.id` (`ON DELETE SET NULL`, nullable)
  - `correlation_result_id -> correlation_results.id` (`ON DELETE SET NULL`, nullable)
  - `acknowledged_by -> users.id` (`ON DELETE SET NULL`, nullable)
  - `resolved_by -> users.id` (`ON DELETE SET NULL`, nullable)
- **Constraints:**
  - `CHECK (risk_score >= 0 AND risk_score <= 100)` (`ck_fraud_alerts_risk_score_range`)
  - `CHECK (risk_level IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL'))` (`ck_fraud_alerts_valid_risk_level`)
  - `CHECK (priority IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL'))` (`ck_fraud_alerts_valid_priority`)
  - `CHECK (status IN ('NEW', 'ACKNOWLEDGED', 'RESOLVED'))` (`ck_fraud_alerts_valid_status`)
- **Indexes:** `ix_fraud_alerts_customer_id`, `ix_fraud_alerts_dedup_key`, `ix_fraud_alerts_status`.
- **Timestamps:** `acknowledged_at`, `resolved_at`, `created_at`, `updated_at` (`TimestampMixin`).

### 16. `fraud_cases` (`backend/app/models/fraud_case.py`)
- **Purpose:** Core fraud investigation case records with lifecycle status, assignment, and structured resolution fields added in Phase 4 migration `0004_phase4_case_management`.
- **Foreign Keys:**
  - `customer_id -> customers.id` (`ON DELETE CASCADE`)
  - `primary_alert_id -> fraud_alerts.id` (`ON DELETE SET NULL`, nullable)
  - `assigned_analyst_id -> users.id` (`ON DELETE SET NULL`, nullable)
  - `created_by -> users.id` (`ON DELETE SET NULL`, nullable)
  - `resolved_by -> users.id` (`ON DELETE SET NULL`, nullable)
- **Constraints:**
  - `UNIQUE (case_reference)` (`uq_fraud_cases_case_reference`)
  - `CHECK (priority IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL'))` (`ck_fraud_cases_valid_priority`)
  - `CHECK (status IN ('OPEN', 'IN_PROGRESS', 'PENDING_CUSTOMER', 'ESCALATED', 'RESOLVED', 'CLOSED'))` (`ck_fraud_cases_valid_status`)
  - `CHECK (resolution_outcome IS NULL OR resolution_outcome IN ('FRAUD_CONFIRMED', 'FALSE_POSITIVE', 'LEGITIMATE_ACTIVITY', 'INSUFFICIENT_EVIDENCE', 'ESCALATED', 'CUSTOMER_UNREACHABLE'))` (`ck_fraud_cases_valid_resolution_outcome`)
- **Indexes:** `ix_fraud_cases_case_reference`, `ix_fraud_cases_customer_id`, `ix_fraud_cases_assigned_analyst_id`, `ix_fraud_cases_status`.
- **Timestamps:** `resolved_at`, `closed_at`, `created_at`, `updated_at` (`TimestampMixin`).

### 17. `case_alert_links` (`backend/app/models/fraud_case.py`)
- **Purpose:** Links a `FraudAlert` to at most one `FraudCase` (duplicate case prevention) added in Phase 4 migration `0004_phase4_case_management`.
- **Foreign Keys:**
  - `case_id -> fraud_cases.id` (`ON DELETE CASCADE`)
  - `alert_id -> fraud_alerts.id` (`ON DELETE CASCADE`)
- **Unique Constraints:** `UNIQUE (alert_id)` (`uq_case_alert_links_alert_id`).
- **Indexes:** `ix_case_alert_links_case_id`.
- **Timestamps:** `linked_at`.

### 18. `case_assignment_history` (`backend/app/models/fraud_case.py`)
- **Purpose:** Immutable audit trail of analyst assignments and reassignments added in Phase 4 migration `0004_phase4_case_management`.
- **Foreign Keys:**
  - `case_id -> fraud_cases.id` (`ON DELETE CASCADE`)
  - `previous_analyst_id -> users.id` (`ON DELETE SET NULL`, nullable)
  - `assigned_analyst_id -> users.id` (`ON DELETE SET NULL`, nullable)
  - `assigned_by -> users.id` (`ON DELETE SET NULL`, nullable)
- **Indexes:** `ix_case_assignment_history_case_id`, `ix_case_assignment_history_assigned_at`.
- **Timestamps:** `assigned_at`.

### 19. `investigation_notes` (`backend/app/models/fraud_case.py`)
- **Purpose:** Append-only categorized analyst investigation notes added in Phase 4 migration `0004_phase4_case_management`.
- **Foreign Keys:**
  - `case_id -> fraud_cases.id` (`ON DELETE CASCADE`)
  - `author_id -> users.id` (`ON DELETE SET NULL`, nullable)
- **Constraints:** `CHECK (category IN ('INITIAL_REVIEW', 'TRANSACTION_REVIEW', 'ACCOUNT_SECURITY_REVIEW', 'CUSTOMER_CONTACT', 'EVIDENCE_REVIEW', 'ESCALATION', 'FINAL_DECISION'))` (`ck_investigation_notes_valid_category`).
- **Indexes:** `ix_investigation_notes_case_id`, `ix_investigation_notes_created_at`.
- **Timestamps:** `created_at`.

### 20. `case_evidence` (`backend/app/models/fraud_case.py`)
- **Purpose:** Pinned forensic evidence references linked to a case added in Phase 4 migration `0004_phase4_case_management`.
- **Foreign Keys:**
  - `case_id -> fraud_cases.id` (`ON DELETE CASCADE`)
  - `added_by -> users.id` (`ON DELETE SET NULL`, nullable)
- **Constraints:** `CHECK (evidence_type IN ('TRANSACTION', 'LOGIN_EVENT', 'DETECTION_RESULT', 'CORRELATION_RESULT', 'ALERT', 'SECURITY_EVENT'))` (`ck_case_evidence_valid_evidence_type`).
- **Indexes:** `ix_case_evidence_case_id`, `ix_case_evidence_created_at`.
- **Timestamps:** `created_at`.

### 21. `customer_verifications` (`backend/app/models/fraud_case.py`)
- **Purpose:** Simulation-only customer verification outreach and outcomes added in Phase 4 migration `0004_phase4_case_management`.
- **Foreign Keys:**
  - `case_id -> fraud_cases.id` (`ON DELETE CASCADE`)
  - `customer_id -> customers.id` (`ON DELETE CASCADE`)
  - `initiated_by -> users.id` (`ON DELETE SET NULL`, nullable)
- **Constraints:**
  - `CHECK (verification_method IN ('SIMULATED_PHONE_CALL', 'SIMULATED_EMAIL', 'SIMULATED_IN_APP_CONFIRMATION'))` (`ck_customer_verifications_valid_verification_method`)
  - `CHECK (verification_status IN ('PENDING', 'COMPLETED'))` (`ck_customer_verifications_valid_verification_status`)
  - `CHECK (outcome IN ('PENDING', 'CONFIRMED_LEGITIMATE', 'CONFIRMED_FRAUD', 'CUSTOMER_UNREACHABLE', 'INCONCLUSIVE'))` (`ck_customer_verifications_valid_outcome`)
- **Indexes:** `ix_customer_verifications_case_id`, `ix_customer_verifications_customer_id`, `ix_customer_verifications_initiated_at`.
- **Timestamps:** `initiated_at`, `completed_at`.

### 22. `case_activities` (`backend/app/models/fraud_case.py`)
- **Purpose:** Immutable chronological timeline activity log (`details` JSONB) added in Phase 4 migration `0004_phase4_case_management`.
- **Foreign Keys:**
  - `case_id -> fraud_cases.id` (`ON DELETE CASCADE`)
  - `actor_id -> users.id` (`ON DELETE SET NULL`, nullable)
- **Indexes:** `ix_case_activities_case_id`, `ix_case_activities_created_at`.
- **Timestamps:** `created_at`.
