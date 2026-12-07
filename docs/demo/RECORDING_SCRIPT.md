# FraudShield Live Demo Recording Script (3–5 Minutes)

**Target Duration:** 4 minutes  
**Pre-flight:** Ensure Docker services are up, `python -m app.db.init_db` has been run, and browser is open to `http://localhost:5173`.

---

## 0:00 – 0:30 | Intro & SOC Dashboard Overview
- **Action:** Log in as `analyst1` (`AnalystDemo!2026`) and land on `/` (Dashboard).
- **Narration:**
  > "Welcome to FraudShield, a rule-based cyber-fraud detection and SOC investigation platform. From the main dashboard, analysts immediately see active critical alerts, open cases, risk distribution, and recent suspicious activity across customers."

## 0:30 – 1:15 | Scenarios 1 & 2: High-Value Wire & Velocity Anomalies
- **Action:**
  1. Navigate to `/transactions` and filter for `CUST-0001` (`TXN-00135`, `$18,500 USD` wire in Dubai).
  2. Filter for `CUST-0006` (`TXN-00141`–`TXN-00146`, 6 transactions in 7 minutes).
- **Narration:**
  > "FraudShield's detection engine flags both behavioral outliers and velocity bursts. Here we see `CUST-0001` sending an $18,500 cross-border wire from an untrusted device in Dubai, and `CUST-0006` executing six rapid payments within seven minutes."

## 1:15 – 2:00 | Scenario 3: Account Takeover (ATO) Triage
- **Action:**
  1. Navigate to `/alerts` and open **Suspected Account Takeover Sequence (CUST-0011)** (`DEMO-ALERT-SCENARIO-3-ATO`).
  2. Highlight the correlated ATO rule codes (`ATO_NEW_DEVICE`, `ATO_NEW_IP`, `ATO_FAILED_LOGIN_BURST`, `ATO_PASSWORD_CHANGE_ACTIVITY`) and evidence (`192.0.2.201`, Istanbul, `PASSWORD_CHANGE` + `MFA_CHANGE`).
- **Narration:**
  > "Next, our correlation engine links identity signals into a single deduplicated Critical alert. For `CUST-0011`, an untrusted Istanbul IP login was followed within minutes by both a password and MFA change—classic account takeover indicators."

## 2:00 – 2:55 | Scenario 4: Case Investigation & Verification
- **Action:**
  1. Navigate to `/cases` and open `CASE-2026-0001` (`IN_PROGRESS`).
  2. Walk through the linked alert, risk score (`86 / CRITICAL`), `INITIAL_REVIEW` note, and pending `SIMULATED_PHONE_CALL` verification.
  3. Add a brief follow-up note in the UI to show live persistence.
- **Narration:**
  > "Escalating an alert creates a structured investigation case. In `CASE-2026-0001`, the analyst has pinned the initial review, initiated a simulated customer verification call, and every action is recorded in the immutable case timeline."

## 2:55 – 3:35 | Scenario 5: False-Positive Resolution & Analytics
- **Action:**
  1. Open `CASE-2026-0002` (`RESOLVED` / `FALSE_POSITIVE`).
  2. Navigate to `/analytics` and `/reports` to show False Positive Rate and operational KPIs.
- **Narration:**
  > "Not every anomaly is fraud. In `CASE-2026-0002`, customer verification confirmed a legitimate business travel purchase, so the case was closed as `FALSE_POSITIVE`—feeding directly into our False Positive Rate and SOC reporting."

## 3:35 – 4:15 | Scenario 6: Analyst Shift Handover & Wrap-Up
- **Action:**
  1. Navigate to `/handovers` and open `HND-2026-0001` (`analyst1` -> `analyst2`).
  2. Point out the linked `NEW` ATO alert, `IN_PROGRESS` case, critical incidents summary, and outstanding actions.
- **Narration:**
  > "Finally, at shift change, `analyst1` hands off to `analyst2` with `HND-2026-0001`, linking all unresolved critical alerts and active cases so nothing falls through the cracks. Thank you for watching."
