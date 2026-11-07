# Authentication

This document describes the authentication and authorization currently
implemented in the FastAPI application: credential storage, token issuance,
session management, refresh-token rotation, email verification, password
reset, and how protected routes consume the authenticated user.

> Scope: this reflects the code as implemented today. Planned but not yet
> implemented items are called out in [Known gaps](#known-gaps).

---

## 1. Summary

| Concern | Current implementation |
|---|---|
| Password storage | Argon2 via `pwdlib.PasswordHash.recommended()` |
| Login input | `OAuth2PasswordRequestForm` (`username` = email) |
| Access token | JWT, `HS256` by default, short-lived |
| Refresh token | Opaque random token in an HttpOnly cookie |
| Refresh token storage | SHA-256 hash only (`refresh_tokens.token_hash`) |
| Session model | Database-backed `user_sessions` + `refresh_tokens` |
| Refresh rotation | One-time-use tokens with reuse detection |
| Authorization | RBAC (`users` → `roles` → `permissions`) |
| Email verification | Signed, time-limited token (itsdangerous) |
| Password reset | Signed, time-limited token (itsdangerous) |
| Logout / revocation API | Not implemented yet |

Core files:

- `src/fastapi_tutorial/routers/auth.py` — auth endpoints
- `src/fastapi_tutorial/security.py` — hashing and token primitives
- `src/fastapi_tutorial/services/auth_sessions.py` — sessions and rotation
- `src/fastapi_tutorial/dependencies.py` — bearer extraction and current user
- `src/fastapi_tutorial/core/rbac.py` — permission checks
- `src/fastapi_tutorial/models.py` — `User`, `UserSession`, `RefreshToken`, RBAC
- `src/fastapi_tutorial/core/config.py` — auth-related settings

---

## 2. Credentials and secrets

### Password hashing

`security.py` uses:

```python
password_hash = PasswordHash.recommended()
```

`get_password_hash()` and `verify_password()` wrap this. The recommended
algorithm is Argon2. Only the hash is stored in `users.password_hash`; plain
passwords are never persisted.

### JWT signing

`create_access_token()` signs a JWT with:

- `SECRET_KEY` from settings
- `ALGORITHM` from settings (default `HS256`)
- `exp` = now + `ACCESS_TOKEN_EXPIRE_MINUTES`
- caller-supplied claims

The app relies on `SECRET_KEY` being strong and secret; it is loaded from `.env`
via `pydantic-settings`. Rotating it invalidates all outstanding access tokens.

### Refresh tokens

Refresh tokens are opaque, not JWTs:

```python
secrets.token_urlsafe(48)   # generate_refresh_token()
sha256(token).hexdigest()   # hash_refresh_token()
```

Only the SHA-256 hash is stored. The raw value exists only in the cookie sent
to the client. Lookup is by hash, so a database leak does not expose usable
refresh tokens.

---

## 3. Data model

### `User`

| Field | Purpose |
|---|---|
| `id` | Primary key |
| `email` | Unique login identifier |
| `password_hash` | Argon2 hash |
| `is_active` | Deactivated accounts cannot log in or refresh |
| `is_email_verified` | Must be `True` to log in |
| `roles` | Many-to-many via `user_roles` |

### `UserSession`

One row per login/device. UUID primary key. Written to the access token as `sid`.

| Field | Purpose |
|---|---|
| `id` | Session UUID (`sid` claim) |
| `user_id` | Owner (`ON DELETE CASCADE`) |
| `expires_at` | Absolute session lifetime (7 days from creation) |
| `revoked_at` | Non-null once revoked |
| `created_at` | Creation time |
| `last_used_at` | Updated on successful refresh |
| `user_agent` | Captured from request header |
| `ip_address` | Captured from request client |

### `RefreshToken`

One row per issued refresh token. Rotation creates a new row and marks the old
one used.

| Field | Purpose |
|---|---|
| `id` | UUID primary key |
| `session_id` | Parent `UserSession` |
| `token_hash` | Unique SHA-256 hash of the raw token |
| `created_at` | Issue time |
| `expires_at` | Matches the session expiry |
| `used_at` | Set when rotated |
| `revoked_at` | Set when revoked |
| `replaced_by_id` | Points to the rotated-in token |

Relationship: a user has many sessions; a session has many refresh tokens.

---

## 4. Authentication flows

### 4.1 Registration

`POST /auth/register` (`RegisterUser`: `email`, `first_name`, `last_name`,
`password`)

1. Reject duplicate email with `409 Conflict`.
2. Look up the default `user` role; if missing, return `500`.
3. Create the user with `is_active=True`, `is_email_verified=False`, hashed
   password, and the `user` role.
4. Create a welcome notification.
5. Generate an email-verification token and queue a verification email through
   Celery (`queue_email_notification`).
6. Return `201` with a generic "check your email" message.

Login is blocked until the email is verified.

### 4.2 Email verification

`GET /auth/verify-email?token=...`

- Token is an itsdangerous `URLSafeTimedSerializer` value salted with
  `email-verification`, default max age **3600 seconds (1 hour)**.
- `SignatureExpired` → `400` "Verification link has expired."
- `BadSignature` → `400` "Invalid verification link."
- Unknown user → `404`.
- Already verified → `200` "Email already verified." (idempotent).
- Otherwise sets `is_email_verified=True`.

### 4.3 Login

`POST /auth/login` (form-encoded: `username` = email, `password`)

1. Look up user by email and verify the password. Missing user or wrong
   password → `401` with `WWW-Authenticate: Bearer`.
2. `is_active=False` → `403` "Your account is inactive."
3. `is_email_verified=False` → `403` "Please verify your email before logging
   in."
4. `create_user_session()` creates:
   - a `UserSession` (7-day absolute expiry, user-agent, IP), and
   - an initial `RefreshToken` (raw token + its SHA-256 hash).
5. Issue an access token with claims:
   - `sub` = user id (string)
   - `sid` = session UUID (string)
   - `exp` = now + `ACCESS_TOKEN_EXPIRE_MINUTES`
6. Set the refresh token cookie and return:

```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "roles": ["user"]
}
```

### 4.4 Refresh cookie

Set by both `/auth/login` and `/auth/refresh`:

| Attribute | Value |
|---|---|
| `key` | `refresh_token` |
| `httponly` | `true` |
| `secure` | `false` (local HTTP development only) |
| `samesite` | `lax` |
| `path` | `/auth` |
| `max_age` | 7 days |

Because `path=/auth`, browsers only send it to `/auth/*` endpoints, so the
refresh cookie is not exposed to the rest of the API or to JavaScript.

### 4.5 Authenticated requests

`dependencies.py` defines:

```python
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")
```

`get_current_user()`:

1. Reads the `Authorization: Bearer <jwt>` header.
2. Decodes the JWT with `SECRET_KEY` and `ALGORITHM`.
3. Requires `sub` to be a digit string.
4. Loads the user; missing user → `401`.
5. `is_active=False` → `403`.

The resulting `User` is exposed as the `CurrentUser` dependency. Routes that
need the caller use it or `require_permission(...)`.

> Note: `get_current_user()` does **not** currently check `sid` against
> `user_sessions.revoked_at`, nor re-check `is_email_verified`. See
> [Known gaps](#known-gaps).

### 4.6 Refresh rotation

`POST /auth/refresh` reads the `refresh_token` cookie and calls
`rotate_refresh_token()`:

1. Hash the presented token and select the `RefreshToken` row `FOR UPDATE`.
2. Lock the related `UserSession` `FOR UPDATE` to serialize concurrent refreshes.
3. Invalid token → `401` "Invalid refresh token".
4. Missing session → `401` "Invalid session".
5. **Reuse detection**: if `used_at` is already set, revoke the session
   (`revoked_at = now`) and return `401` "Refresh token reuse detected; session
   revoked".
6. Reject if the session or token is revoked or expired.
7. Re-check the user is present, active, and email-verified.
8. Issue a new opaque refresh token, mark the old one `used_at` and
   `replaced_by_id = new token`, update `last_used_at`.
9. Set the new refresh cookie and return a new access token (same `sub` + `sid`).

This means every refresh consumes the previous token. Presenting a consumed
token is treated as theft and kills the whole session.

### 4.7 Password reset

`POST /auth/forgot-password` (`ForgotPasswordRequest`: `email`)

- Always returns the same message to prevent account enumeration.
- If the user exists, creates an itsdangerous token salted with
  `password-reset` (max age **1800 seconds / 30 minutes**), builds a
  `FRONTEND_BASE_URL/reset-password?token=...` link, and queues the email.

`POST /auth/reset-password` (`ResetPasswordRequest`: `token`, `new_password`)

- `SignatureExpired` → `400` expired.
- `BadSignature` → `400` invalid.
- Unknown user → `404`.
- Otherwise rehashes and saves the new password.

> Note: reset tokens are not stored or marked used, so a token can be replayed
> within its 30-minute window. Existing sessions are not revoked on reset.

---

## 5. Authorization (RBAC)

Authentication answers *who* the caller is; RBAC answers *what they may do*.

- `User` ↔ `Role` many-to-many (`user_roles`).
- `Role` ↔ `Permission` many-to-many (`role_permissions`).
- Permissions are generated from models opting in via `__rbac_resource__`
  (e.g. `user`, `post`, `tag`) plus management permissions such as
  `role_permission.assign`, `user_role.assign`, `role.read`, `permission.read`.
- Default actions: `read`, `create`, `update`, `delete`.

`require_permission("user.read")` is a dependency factory. It iterates the
current user's roles and their permissions and returns the user if a match
exists, otherwise raises `403` "Permission denied".

### Endpoint protection

| Router | Protection |
|---|---|
| `POST /auth/*` | Public (login/register/refresh/reset) |
| `GET /auth/verify-email` | Public (signed token) |
| `GET /posts`, `GET /posts/{id}` | Public |
| `GET/POST/PUT/DELETE /my/posts` | `CurrentUser` + `post.*` permissions |
| `GET/POST/PUT/DELETE /users` | `user.*` permissions |
| `GET/PATCH /notifications` | `CurrentUser` (scoped to owner) |
| `/admin/roles/*` | RBAC management permissions |
| `GET /health`, `GET /` | Public |
| `/tasks/*`, `/email-test/send` | Public (see gaps) |

`CurrentUser` alone enforces a valid bearer token and an active account.
`require_permission` additionally enforces fine-grained capabilities.

---

## 6. Configuration

Auth-relevant settings in `core/config.py` (values from `.env`):

| Setting | Purpose |
|---|---|
| `SECRET_KEY` | JWT signing and itsdangerous signing |
| `ALGORITHM` | JWT algorithm, default `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access token lifetime |
| `API_BASE_URL` | Base URL used in verification links |
| `FRONTEND_BASE_URL` | Base URL used in password-reset links |
| `DATABASE_URL` | Persistent store for users/sessions/tokens |

Refresh/session lifetime is a constant: `REFRESH_TOKEN_EXPIRE_DAYS = 7` in
`services/auth_sessions.py`. Email-verification max age (3600s) and
password-reset max age (1800s) are function defaults.

CORS is configured for `http://localhost:3000` with credentials allowed, which
is required for the browser to send the refresh cookie cross-origin.

---

## 7. Error responses

| Status | Meaning in auth context |
|---|---|
| `400` | Invalid or expired verification/reset token |
| `401` | Bad credentials, missing/invalid bearer, invalid/expired/reused refresh token |
| `403` | Inactive account, unverified email, or missing permission |
| `404` | User not found (verification/reset) |
| `409` | Email already registered |
| `500` | Default role not configured |

`401` responses for bearer auth include `WWW-Authenticate: Bearer`.

---

## 8. Known gaps

These are not yet implemented and are relevant to a security review:

1. **No logout / session revocation endpoint.** `UserSession.revoked_at` exists
   and is set by reuse detection, but there is no `POST /auth/logout` and no
   admin endpoint to revoke sessions. The client can only delete the cookie
   locally; the refresh token stays valid server-side until expiry.
2. **Access tokens ignore session revocation.** `get_current_user()` checks the
   JWT signature and `is_active` but not `sid`/`revoked_at` or
   `is_email_verified`, so a revoked session's access token keeps working until
   `exp`.
3. **Access token expires but is not refreshed automatically server-side.** The
   client must call `/auth/refresh`; there is no sliding-window access token.
4. **Password reset tokens are reusable** within 30 minutes and do not revoke
   existing sessions.
5. **Password reset does not invalidate refresh sessions**, so an attacker with
   a stolen refresh token may retain access after a reset.
6. **Cookie `secure=False`.** Fine for local HTTP; must be `True` behind HTTPS
   in production.
7. **Hard-coded, unused API key.** `verify_api_key()` in `dependencies.py`
   compares against `"my-secret-key"` and is not used by any route. Remove it or
   replace with managed secrets before relying on API-key auth.
8. **Unauthenticated operational endpoints.** `/tasks/*` and
   `/email-test/send` are public and can trigger work or send email.
9. **No rate limiting** on login, refresh, forgot-password, or verification
   (planned in the roadmap).
10. **No refresh/session cleanup job** for expired `user_sessions` and
    `refresh_tokens` rows.

---

## 9. Quick reference

```text
Register ──► verify email ──► Login
                                 │
                    ┌────────────┴────────────┐
                    ▼                         ▼
             access JWT (Bearer)      refresh cookie (opaque)
             15 min (config)          7 days, path=/auth
                    │                         │
                    ▼                         ▼
             API requests              POST /auth/refresh
                                              │
                                              ▼
                                     rotate token (old consumed)
                                              │
                                     reuse ──► revoke session, 401
```

### Endpoints

| Method | Path | Auth required |
|---|---|---|
| `POST` | `/auth/register` | No |
| `GET` | `/auth/verify-email` | Signed token |
| `POST` | `/auth/login` | Credentials |
| `POST` | `/auth/refresh` | Refresh cookie |
| `POST` | `/auth/forgot-password` | No |
| `POST` | `/auth/reset-password` | Signed token |
| `GET` | `/auth/me` | Not implemented |
| `POST` | `/auth/logout` | Not implemented |

### Files at a glance

```text
security.py            hash/verify passwords, JWT, opaque refresh tokens
auth_sessions.py       create session, rotate refresh token, reuse detection
email_tokens.py        email-verification signed tokens (1h)
routers/auth.py        register, verify, login, refresh, reset endpoints
dependencies.py        OAuth2 bearer, get_current_user, CurrentUser
core/rbac.py           permissions, require_permission
models.py              User, UserSession, RefreshToken, Role, Permission
```
