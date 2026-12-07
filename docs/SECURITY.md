# FraudShield Security Posture (Phase 1)

## Implemented Security Controls

1. **Password Storage (`backend/app/core/security.py`)**:
   - Argon2id (`argon2-cffi`) with `time_cost=3`, `memory_cost=65536` (64 MiB), `parallelism=4`, `hash_len=32`, `salt_len=16`.
   - `password_hash` is never returned in `UserOut` or any API response.
2. **Authentication & Token Validation (`backend/app/core/dependencies.py`)**:
   - OAuth2 Bearer JWT signed with HS256 (`PyJWT`).
   - Strict required claims check (`sub`, `exp`, `iat`, `type`) and `type == "access"` validation.
   - Inactive user accounts (`is_active=False`) are blocked at both login and token verification (`403 Forbidden`).
3. **Production Secret Enforcement (`backend/app/core/config.py`)**:
   - `Settings.validate_production_secrets` raises a `ValueError` at startup if `ENVIRONMENT=production` and `JWT_SECRET_KEY` is still the default placeholder or shorter than 32 characters.
4. **Centralized RBAC (`backend/app/core/permissions.py`)**:
   - `require_admin` restricts `GET /api/v1/users`, `POST /api/v1/users`, `POST /api/v1/fraud-rules`, and `PATCH /api/v1/fraud-rules/{rule_id}` to `ADMIN`.
   - `require_analyst_or_admin` protects all operational read endpoints.
5. **Safe Seed Reset Guard (`backend/app/db/init_db.py`)**:
   - `seed_database(..., reset=True)` raises `RuntimeError` if `ENVIRONMENT=production`.
6. **Unhandled Exception Sanitization (`backend/app/main.py`)**:
   - Global exception handler logs the exception type and returns a generic `{"detail": "Internal server error"}` (`500`) without leaking stack traces or database internals.

---

## PCI / PII Hygiene

- **Payment Cards (`cards` table):** Stores only masked `card_reference` values (e.g., `**** **** **** 1001`). Full PAN, CVV, and PIN are never stored or accepted.
- **Authentication Telemetry (`login_events` table):** Records IP address, location, device link, method, and status; never stores passwords, secrets, or session tokens.
- **Synthetic Data Only:** All seeded customers, emails (`*@synthetic.fraudshield.local`), phone numbers, and IPs (RFC 5737 TEST-NET ranges `198.51.100.*`, `203.0.113.*`, `192.0.2.*`) are synthetic.

---

## Phase 1 Security Audit Results

- **Outcome:** **PASS**
- **Findings Summary:**
  - Critical: `0`
  - High: `0`
  - Medium: `0`
  - Low: `2` hardening improvements identified and applied during Phase 1:
    1. Enforced production `JWT_SECRET_KEY` validation (rejecting default placeholder and secrets `< 32` characters when `ENVIRONMENT=production`).
    2. Added global exception handler in `backend/app/main.py` to prevent internal error/stack-trace exposure to API clients.

---

## Known Phase 1 Security Limitations

- **Stateless JWT Logout:** `POST /api/v1/auth/logout` acknowledges logout and instructs the client to discard the token; there is no server-side token revocation denylist in Phase 1.
- **No Rate Limiting:** Login and API endpoints do not yet include rate limiting or account lockout middleware (planned for later phases).
