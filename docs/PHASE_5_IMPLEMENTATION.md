# FraudShield — Phase 5 Implementation Summary

**Milestone:** Phase 5 — Analyst & Admin Frontend Dashboard (`React` + `TypeScript` + `Vite` + `Tailwind CSS`)  
**Status:** Phase 5 Code, Unit/UI Tests, Production Build & Security Audit Complete; Live PostgreSQL / Docker Runtime Verification Pending  
**Phase 6 Status:** **Not Started** (no Phase 6 files, workflows, or hardening features have been implemented)

---

## 1. Frontend Architecture (`frontend/`)

The Phase 5 web console is a single-page application located under `frontend/`, built with React 18, TypeScript, Vite 6, Tailwind CSS, React Router v6, TanStack React Query v5, Axios, Recharts, and Lucide React (`frontend/package.json`).

### Directory Layout (`frontend/src/`)

| Path | Purpose |
|---|---|
| `frontend/src/api/client.ts` | Axios instance (`apiClient`), `ApiError` normalization, `inMemoryToken` + `sessionStorage` token lifecycle, request `Authorization: Bearer` injection, and `401` expiry handler |
| `frontend/src/api/endpoints.ts` | Typed API client modules (`authApi`, `dashboardApi`, `healthApi`, `alertsApi`, `riskApi`, `correlationApi`, `detectionApi`, `casesApi`, `customersApi`, `transactionsApi`, `fraudRulesApi`, `usersApi`) |
| `frontend/src/types/api.ts` | TypeScript interfaces mirroring backend Pydantic v2 schemas (`PaginatedResponse<T>`, `UserOut`, `DashboardSummaryOut`, `AlertOut`, `CaseOut`, `CustomerOut`, `TransactionOut`, `FraudRuleOut`, etc.) |
| `frontend/src/features/auth/AuthContext.tsx` | `AuthProvider` and `useAuth()` hook managing session bootstrap (`/auth/me`), `login()`, `logout()`, `isAuthenticated`, `isAdmin`, and 401 expiry callbacks |
| `frontend/src/components/ui.tsx` | Reusable UI primitives (`Badge`, `Card`, `EmptyState`, `ErrorBanner`, `LoadingState`, confirmation dialogs, and status/risk tone helpers) |
| `frontend/src/layouts/AppLayout.tsx` | Authenticated SOC console shell with responsive sidebar (`NAV_ITEMS`), mobile drawer, user identity/role badge, and logout action |
| `frontend/src/pages/LoginPage.tsx` | OAuth2 Password Flow login form (`POST /api/v1/auth/login`) |
| `frontend/src/pages/DashboardPage.tsx` | Operational overview with 8 KPI cards, 3 Recharts visualizations, Recent Alerts, and Recent Cases |
| `frontend/src/pages/AlertsPage.tsx` | Paginated alert queue with `status`, `risk_level`, and `priority` filters |
| `frontend/src/pages/AlertDetailPage.tsx` | Alert inspection with risk score, rule codes, evidence, Acknowledge, Resolve, and Create Case workflows |
| `frontend/src/pages/CasesPage.tsx` | Paginated case queue with search (`case_reference` / `customer_id`), `status`, and `priority` filters |
| `frontend/src/pages/CaseDetailPage.tsx` | 5-tab investigation workspace (`Overview`, `Investigation Notes`, `Evidence`, `Customer Verification`, `Activity Timeline`) |
| `frontend/src/pages/CustomersPage.tsx` | Searchable customer directory with status filter |
| `frontend/src/pages/CustomerDetailPage.tsx` | Customer profile, accounts, masked `card_reference` cards, devices, beneficiaries, transactions, login events, and risk/detection evaluation triggers |
| `frontend/src/pages/TransactionsPage.tsx` | Transaction monitoring table with status/type filters |
| `frontend/src/pages/FraudRulesPage.tsx` | `ADMIN`-only fraud rule configuration table and parameter editor |
| `frontend/src/pages/SettingsPage.tsx` | Session/profile details, health check, and `ADMIN`-only Risk Scoring Configuration editor |
| `frontend/src/App.tsx` | React Router tree with `ProtectedRoute` and `AdminRoute` guards |

---

## 2. API Integration Matrix

The frontend integrates with all Phase 1–4 `/api/v1` endpoints plus the minimal Phase 5 backend additions:

### Phase 5 Backend Additions

| Addition | Location | Description |
|---|---|---|
| `GET /api/v1/dashboard/summary` | `backend/app/api/v1/endpoints/dashboard.py`, `backend/app/schemas/dashboard.py`, `backend/app/api/v1/router.py` | Read-only operational aggregate endpoint returning KPI counts, `alerts_by_risk_level`, `alerts_over_time`, `cases_by_status`, `recent_alerts`, and `recent_cases` with analyst IDOR case scoping |
| `CORSMiddleware` | `backend/app/main.py`, `backend/app/core/config.py` | Configured via `settings.cors_origins` (default `["http://localhost:5173", "http://127.0.0.1:5173"]`), allowing `GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `OPTIONS` and `Authorization`, `Content-Type` headers |

### Frontend-to-Backend Integration

| Domain | Endpoints Consumed (`frontend/src/api/endpoints.ts`) |
|---|---|
| Auth & Health | `POST /api/v1/auth/login`, `GET /api/v1/auth/me`, `POST /api/v1/auth/logout`, `GET /api/v1/health` |
| Dashboard | `GET /api/v1/dashboard/summary` |
| Alerts | `GET /api/v1/alerts`, `GET /api/v1/alerts/{alert_id}`, `POST /api/v1/alerts/{alert_id}/acknowledge`, `POST /api/v1/alerts/{alert_id}/resolve` |
| Cases & Investigation | `POST /api/v1/cases`, `GET /api/v1/cases`, `GET /api/v1/cases/{case_id}`, `PATCH /api/v1/cases/{case_id}`, `POST /api/v1/cases/{case_id}/assign`, `POST /api/v1/cases/{case_id}/status`, `POST /api/v1/cases/{case_id}/resolve`, `POST/GET /api/v1/cases/{case_id}/notes`, `POST/GET /api/v1/cases/{case_id}/evidence`, `GET /api/v1/cases/{case_id}/timeline`, `POST/GET /api/v1/cases/{case_id}/verifications`, `POST /api/v1/cases/{case_id}/verifications/{verification_id}/complete` |
| Customers & Entities | `GET /api/v1/customers`, `GET /api/v1/customers/{customer_id}`, `GET /api/v1/accounts`, `GET /api/v1/cards`, `GET /api/v1/devices`, `GET /api/v1/beneficiaries`, `GET /api/v1/transactions`, `GET /api/v1/login-events` |
| Detection, Risk & Correlation | `POST /api/v1/detection/transactions/{transaction_id}/evaluate`, `POST /api/v1/detection/customers/{customer_id}/transactions/evaluate`, `POST /api/v1/detection/customers/{customer_id}/account-security/evaluate`, `POST /api/v1/risk/customers/{customer_id}/evaluate`, `GET /api/v1/risk/customers/{customer_id}/latest`, `GET /api/v1/risk/config`, `PUT /api/v1/risk/config`, `POST /api/v1/correlation/customers/{customer_id}/evaluate`, `GET /api/v1/correlation/customers/{customer_id}` |
| Admin Rules & Users | `GET /api/v1/fraud-rules`, `POST /api/v1/fraud-rules`, `PATCH /api/v1/fraud-rules/{rule_id}`, `GET /api/v1/users`, `POST /api/v1/users` |

---

## 3. Authentication & Client-Side Token Lifecycle

- **Login (`AuthContext.tsx` & `endpoints.ts`):** Submits `application/x-www-form-urlencoded` credentials to `POST /api/v1/auth/login`, stores the returned `access_token`, and immediately hydrates the user profile via `GET /api/v1/auth/me`.
- **Storage (`client.ts`):** Uses an in-memory variable (`inMemoryToken`) backed by `sessionStorage` under key `'fraudshield_access_token'`. **`localStorage` is never used.**
- **Request Injection:** The Axios request interceptor reads `getAccessToken()` and attaches `Authorization: Bearer <token>`.
- **401 Expiry & Logout:** Any HTTP `401` response triggers `clearAccessToken()` and `onAuthExpiredCallback()`, resetting `AuthContext` state and redirecting via `ProtectedRoute` to `/login`. Explicit logout calls `POST /api/v1/auth/logout` and clears both `inMemoryToken` and `sessionStorage`.
- **Stateless Logout Limitation:** Backend JWT logout uses `strategy: "stateless_client_discard"` (no server-side token denylist). Client-side discard removes the token from browser memory and `sessionStorage`, while an already-issued JWT remains cryptographically valid until its `exp` timestamp (`jwt_access_token_expire_minutes`, default `60`).

---

## 4. Role-Based UI Behavior (`ADMIN` vs `ANALYST`)

- **Sidebar Navigation (`AppLayout.tsx`):** `NAV_ITEMS` marks `{ label: 'Fraud Rules', to: '/fraud-rules', adminOnly: true }`. Non-admin (`ANALYST`) users do not see the Fraud Rules link.
- **Route Guard (`App.tsx`):** `AdminRoute` checks `isAdmin` (`user?.role === 'ADMIN'`) and redirects non-admin users to `/`.
- **Settings & Rules:** `SettingsPage.tsx` and `FraudRulesPage.tsx` gate admin-only mutations (`PUT /api/v1/risk/config`, `POST/PATCH /api/v1/fraud-rules`, `GET/POST /api/v1/users`) to `ADMIN` users.
- **Backend Enforcement:** UI hiding is convenience-only; all authorization and IDOR scoping (`require_admin`, `require_analyst_or_admin`, `ensure_case_access`, and `_case_scope_filters` in `/dashboard/summary`) remain enforced server-side by FastAPI.

---

## 5. Dashboard Components (`DashboardPage.tsx`)

- **8 KPI Cards:**
  1. `Total Alerts`
  2. `New Alerts`
  3. `Critical Alerts`
  4. `High-Risk Customers`
  5. `Open Cases`
  6. `In Progress Cases`
  7. `Resolved Cases`
  8. `Transactions / Logins`
- **3 Recharts Visualizations (with `EmptyState` fallbacks when counts are zero):**
  1. **Alerts by Risk Level** (`BarChart` across `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`)
  2. **Alerts Over Time** (`AreaChart` of daily UTC alert volume)
  3. **Case Status Distribution** (`PieChart` breakdown across `OPEN`, `IN_PROGRESS`, `PENDING_CUSTOMER`, `ESCALATED`, `RESOLVED`, `CLOSED`)
- **Activity Lists:** `Recent Alerts` and `Recent Cases` panels with direct links to `/alerts/:alertId` and `/cases/:caseId` and empty-state fallbacks.

---

## 6. Alert & Case Workflows

- **Alerts (`AlertsPage.tsx`, `AlertDetailPage.tsx`):**
  - Filterable alert queue (`status`, `risk_level`, `priority`).
  - `AlertDetailPage` displays risk score, matched rule codes, and evidence JSON, and provides confirmation-dialog workflows for **Acknowledge Alert** (`NEW` -> `ACKNOWLEDGED`), **Resolve Alert** (`ACKNOWLEDGED` -> `RESOLVED` with optional `resolution_note`), and **Create Case from Alert** (`POST /api/v1/cases`).
- **Cases (`CasesPage.tsx`, `CaseDetailPage.tsx`):**
  - Filterable/searchable case queue (`case_reference` / `customer_id`, `status`, `priority`).
  - `CaseDetailPage` provides a **5-tab workspace**:
    1. **Overview** (`OverviewTab`): Case metadata, assignment, status transitions, and resolution actions.
    2. **Investigation Notes** (`NotesTab`): Append-only note creation across all 7 backend categories.
    3. **Evidence** (`EvidenceTab`): Linked evidence table and evidence attachment form.
    4. **Customer Verification** (`VerificationTab`): Displays an explicit **`SIMULATION ONLY — No real phone, email, or SMS contact occurs`** banner above simulated verification initiation and completion controls.
    5. **Activity Timeline** (`TimelineTab`): Chronological `CaseActivity` audit feed.

---

## 7. Local Startup & Production Build Instructions

### Environment Variable

Configure `frontend/.env` (see `frontend/.env.example`):

```env
VITE_API_BASE_URL=/api/v1
```

In development, `frontend/vite.config.ts` proxies `/api` to `http://localhost:8000`. For standalone deployments where the frontend is served from a separate origin, set `VITE_API_BASE_URL` to the backend URL (e.g. `http://localhost:8000/api/v1`) and ensure `CORS_ORIGINS` in the backend includes the frontend origin.

### Local Development & Production Build

```powershell
cd frontend
npm install
npm run dev      # Starts Vite dev server at http://localhost:5173
npm run build    # Runs tsc -b && vite build -> dist/
npm test         # Runs vitest run
```

---

## 8. Phase 6 Confirmation

**Phase 6 has NOT been started.** No Phase 6 containment actions, WebSockets, rate limiting, token revocation denylist, or ML scoring modules exist in this repository.
