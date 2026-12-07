# Authentication and Role-Based Access Control (Phase 1)

## OAuth2 Bearer JWT Flow

FraudShield implements OAuth2 Password Flow with stateless JWT bearer tokens (`backend/app/core/security.py`, `backend/app/core/dependencies.py`, `backend/app/api/v1/endpoints/auth.py`):

1. **Login (`POST /api/v1/auth/login`)**:
   - Client submits `username` and `password` via `OAuth2PasswordRequestForm` (`application/x-www-form-urlencoded`).
   - `auth_service.authenticate_user()` looks up the `User` by `username` and verifies `password` against `password_hash` using Argon2id.
   - Inactive users (`is_active=False`) are rejected with HTTP `403 Forbidden`.
   - Invalid credentials return HTTP `401 Unauthorized` with `WWW-Authenticate: Bearer`.
2. **Token Issuance (`create_access_token`)**:
   - Signed with `HS256` (`JWT_ALGORITHM`) using `JWT_SECRET_KEY`.
   - Default expiration: `60` minutes (`JWT_ACCESS_TOKEN_EXPIRE_MINUTES`, configurable `5..1440`).
   - Claims payload:
     - `sub`: User UUID string
     - `role`: `"ADMIN"` or `"ANALYST"`
     - `iat`: Issued-at UTC epoch seconds
     - `exp`: Expiration UTC epoch seconds
     - `type`: `"access"`
3. **Request Verification (`get_current_user` & `get_current_active_user`)**:
   - `OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")` extracts the `Authorization: Bearer <token>` header.
   - `decode_access_token()` requires `["sub", "exp", "iat", "type"]` and verifies `type == "access"`.
   - Loads `User` from PostgreSQL by UUID and verifies `user.is_active` is `True`.

---

## Password Hashing (Argon2id)

Configured in `backend/app/core/security.py` using `argon2-cffi`:

| Parameter | Value |
|---|---|
| Algorithm | Argon2id (`PasswordHasher`) |
| `time_cost` | `3` |
| `memory_cost` | `65536` (64 MiB) |
| `parallelism` | `4` |
| `hash_len` | `32` bytes |
| `salt_len` | `16` bytes |

- Plaintext passwords are never persisted or returned by any schema (`UserOut` excludes `password_hash`).
- `UserCreate` enforces a minimum password length of `10` characters (`max_length=128`).

---

## Stateless Logout Strategy

`POST /api/v1/auth/logout` returns:
```json
{
  "message": "Logout acknowledged for user '<username>'. Discard the bearer token on the client.",
  "strategy": "stateless_client_discard"
}
```
- **Phase 1 Limitation:** Phase 1 uses stateless JWT access tokens without a server-side token revocation store or denylist. Clients must discard the bearer token locally on logout. Server-side revocation (e.g., Redis denylist) is deferred to a later phase.

---

## RBAC Permissions Matrix (`ADMIN` vs `ANALYST`)

Centralized in `backend/app/core/permissions.py`:
- `require_admin = require_roles(UserRole.ADMIN)`
- `require_analyst_or_admin = require_roles(UserRole.ADMIN, UserRole.ANALYST)`

| Endpoint | Unauthenticated | `ANALYST` | `ADMIN` |
|---|---|---|---|
| `GET /api/v1/health` | `200` / `503` | `200` / `503` | `200` / `503` |
| `POST /api/v1/auth/login` | `200` (valid creds) | `200` | `200` |
| `GET /api/v1/auth/me` | `401` | `200` | `200` |
| `POST /api/v1/auth/logout` | `401` | `200` | `200` |
| `GET /api/v1/users` | `401` | `403` | `200` |
| `POST /api/v1/users` | `401` | `403` | `201` |
| `GET /api/v1/customers` & `/{id}` | `401` | `200` | `200` |
| `GET /api/v1/accounts` & `/{id}` | `401` | `200` | `200` |
| `GET /api/v1/cards` & `/{id}` | `401` | `200` | `200` |
| `GET /api/v1/devices` & `/{id}` | `401` | `200` | `200` |
| `GET /api/v1/beneficiaries` & `/{id}` | `401` | `200` | `200` |
| `GET /api/v1/transactions` & `/{id}` | `401` | `200` | `200` |
| `GET /api/v1/login-events` & `/{id}` | `401` | `200` | `200` |
| `GET /api/v1/fraud-rules` & `/{id}` | `401` | `200` | `200` |
| `POST /api/v1/fraud-rules` | `401` | `403` | `201` |
| `PATCH /api/v1/fraud-rules/{rule_id}` | `401` | `403` | `200` |
