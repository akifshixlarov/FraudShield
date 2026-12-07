# FraudShield Demo Scenarios (Deterministic Seed Data)

All 6 scenarios below are deterministically seeded by `python -m app.db.init_db` (idempotent on repeat runs; use `--reset` in non-production environments to restore a clean baseline).

## Quick Start & Demo Credentials

- **Backend API:** `http://localhost:8000` (Swagger UI at `/docs`)
- **Frontend UI:** `http://localhost:5173`
- **Seed command:**
  ```bash
  docker compose exec -T backend python -m app.db.init_db
  ```
- **Demo Accounts:**
  - **Analyst 1 (Aysel Mammadova):** `analyst1` / `AnalystDemo!2026`
  - **Analyst 2 (Kamran Aliyev):** `analyst2` / `AnalystDemo!2026`
  - **Admin:** `admin` / `AdminDemo!2026`

Get a bearer token for API calls:
```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"analyst1","password":"AnalystDemo!2026"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
```

---

## Scenario 1: Suspicious High-Value Transaction

- **Customer:** `CUST-0001` (Elvin Aliyev)
- **Seeded Record:** `TXN-00135` — `USD 18,500.00` `BANK_TRANSFER` at `Global Wire Clearing` (Dubai, `AE`) on an untrusted device at ~03:00 UTC, shortly after `PASSWORD_CHANGE` (`SEC-0003`).
- **Triggered Rules:** `TXN_HIGH_AMOUNT_DEVIATION`, `TXN_GEO_ANOMALY`, `ATO_PASSWORD_CHANGE_ACTIVITY`

**UI Flow:**
1. Open `/transactions` and filter/search for `CUST-0001` or `18500`.
2. Open `/customers` -> select `CUST-0001` -> inspect recent transactions, untrusted device, and `SEC-0003` security event.

**API Check:**
```bash
curl -s "http://localhost:8000/api/v1/transactions?search=TXN-00135" \
  -H "Authorization: Bearer $TOKEN"
```

---

## Scenario 2: Transaction Velocity Anomaly

- **Customer:** `CUST-0006` (Sabina Karimova)
- **Seeded Records:** `TXN-00141` through `TXN-00146` — 6 rapid online payments within a 7-minute window.
- **Triggered Rule:** `TXN_VELOCITY` (threshold: 5 transactions in 10 minutes).

**UI Flow:**
1. Open `/transactions` and filter by `CUST-0006`.
2. Open `/customers` -> select `CUST-0006` -> review the 7-minute transaction burst in the customer timeline.

**API Check:**
```bash
curl -s "http://localhost:8000/api/v1/transactions?search=CUST-0006&limit=10" \
  -H "Authorization: Bearer $TOKEN"
```

---

## Scenario 3: Account Takeover (ATO) Indicators

- **Customer:** `CUST-0011` (Rashad Suleymanov)
- **Seeded Records:**
  - Untrusted Istanbul login (`192.0.2.201`, `TR` / `Istanbul`)
  - `PASSWORD_CHANGE` (`SEC-0001`) and `MFA_CHANGE` (`SEC-0002`) from the same untrusted device/IP within 5 minutes
  - Pre-seeded critical alert: `DEMO-ALERT-SCENARIO-3-ATO` (`status=NEW`, `risk_score=88`, `risk_level=CRITICAL`)
- **Triggered Rules:** `ATO_NEW_DEVICE`, `ATO_NEW_IP`, `ATO_FAILED_LOGIN_BURST`, `ATO_PASSWORD_CHANGE_ACTIVITY`

**UI Flow:**
1. Open `/alerts` -> filter by `NEW` / `CRITICAL` -> click **Suspected Account Takeover Sequence (CUST-0011)**.
2. Review the ATO rule codes, evidence (`192.0.2.201`, `PASSWORD_CHANGE`, `MFA_CHANGE`), and click **Acknowledge** or **Escalate to Case**.

**API Check:**
```bash
curl -s "http://localhost:8000/api/v1/alerts?status=NEW&priority=CRITICAL" \
  -H "Authorization: Bearer $TOKEN"
```

---

## Scenario 4: Risk-Scored Alert & Case Investigation

- **Customer:** `CUST-0001` (Elvin Aliyev)
- **Seeded Records:**
  - `RiskAssessment` (`overall_score=86`, `risk_level=CRITICAL`)
  - `FraudAlert` (`DEMO-ALERT-SCENARIO-4-WIRE`, `status=ACKNOWLEDGED`)
  - `FraudCase` (`CASE-2026-0001`, `status=IN_PROGRESS`, assigned to `analyst1`)
  - Linked `CaseAlertLink`, `InvestigationNote` (`INITIAL_REVIEW`), `CustomerVerification` (`SIMULATED_PHONE_CALL`, `PENDING`), and `CaseActivity`

**UI Flow:**
1. Open `/cases` -> click `CASE-2026-0001`.
2. Inspect the linked alert, risk score breakdown, initial investigation note, and pending simulated phone verification.
3. Add a new investigation note or complete the verification outcome in the Case Detail view.

**API Check:**
```bash
curl -s "http://localhost:8000/api/v1/cases?search=CASE-2026-0001" \
  -H "Authorization: Bearer $TOKEN"
```

---

## Scenario 5: False-Positive Resolution & Reporting

- **Customer:** `CUST-0002` (Nigar Mammadova)
- **Seeded Records:**
  - `TXN-00136` (`EUR 6,400.00` at `Metro Electronics Hub`, New York)
  - `FraudAlert` (`DEMO-ALERT-SCENARIO-5-FP`, `status=RESOLVED`)
  - `FraudCase` (`CASE-2026-0002`, `status=RESOLVED`, `resolution_outcome=FALSE_POSITIVE`)
  - Completed `CustomerVerification` (`CONFIRMED_LEGITIMATE`) and `FINAL_DECISION` note

**UI Flow:**
1. Open `/cases` -> filter by `RESOLVED` -> inspect `CASE-2026-0002` to see the `FALSE_POSITIVE` resolution and verification audit trail.
2. Open `/analytics` and `/reports` to view the False Positive Rate, alert-to-case conversion, and exportable summary metrics.

**API Check:**
```bash
curl -s "http://localhost:8000/api/v1/analytics/overview" \
  -H "Authorization: Bearer $TOKEN"
```

---

## Scenario 6: Analyst Shift Handover

- **Seeded Record:** `HND-2026-0001`
  - **Outgoing:** `analyst1` (Aysel Mammadova) -> **Incoming:** `analyst2` (Kamran Aliyev)
  - **Linked Alerts:** `DEMO-ALERT-SCENARIO-3-ATO` (`NEW`), `DEMO-ALERT-SCENARIO-4-WIRE` (`ACKNOWLEDGED`)
  - **Linked Case:** `CASE-2026-0001` (`IN_PROGRESS`)

**UI Flow:**
1. Log in as `analyst2` (`AnalystDemo!2026`) or stay logged in as `analyst1` and open `/handovers`.
2. Inspect `HND-2026-0001` to review the shift summary, critical incidents, outstanding actions, and clickable links to the open ATO alert and in-progress case.
3. Optionally create a new handover using the **Create Handover** form to demonstrate live shift transition.

**API Check:**
```bash
curl -s "http://localhost:8000/api/v1/handovers" \
  -H "Authorization: Bearer $TOKEN"
```
