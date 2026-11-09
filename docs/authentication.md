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
| Password reset | Hashed, one-time, expiring token in the database |
| Logout / revocation | `POST /auth/logout`, `POST /auth/logout-all` |
| Refresh CSRF protection | Trusted `Origin`/`Referer` + `Sec-Fetch-Site` check |
| Access token session check | JWT `sid` validated against `user_sessions` on every request |

Core files:

- `src/fastapi_tutorial/routers/auth.py` — auth endpoints
- `src/fastapi_tutorial/security.py` — hashing and token primitives
- `src/fastapi_tutorial/security_csrf.py` — trusted-origin check for refresh
- `src/fastapi_tutorial/services/auth_sessions.py` — sessions, rotation, revocation
- `src/fastapi_tutorial/services/password_resets.py` — reset tokens and reset flow
- `src/fastapi_tutorial/dependencies.py` — bearer extraction and current user
- `src/fastapi_tutorial/core/rbac.py` — permission checks
- `src/fastapi_tutorial/models.py` — `User`, `UserSession`, `RefreshToken`, `PasswordResetToken`, RBAC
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

### `PasswordResetToken`

One row per requested password reset. The raw token is never stored.

| Field | Purpose |
|---|---|
| `id` | Primary key |
| `user_id` | Requesting user |
| `token_hash` | SHA-256 hash of the raw reset token |
| `created_at` | Issue time |
| `expires_at` | `PASSWORD_RESET_EXPIRE_MINUTES` after issuance |
| `used_at` | Set when the token is consumed |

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

Set by `/auth/login` and rotated by `/auth/refresh`:

| Attribute | Value |
|---|---|
| `key` | `refresh_token` |
| `httponly` | `true` |
| `secure` | `settings.COOKIE_SECURE` (`false` for local HTTP) |
| `samesite` | `settings.COOKIE_SAMESITE` (default `lax`) |
| `path` | `/auth` |
| `max_age` | Remaining lifetime of the `UserSession` (max 7 days) |

Because `path=/auth`, browsers only send it to `/auth/*` endpoints, so the
refresh cookie is not exposed to the rest of the API or to JavaScript.

For the browser to send this cookie, the frontend and API must be **same-site**.
With `SameSite=Lax` on local HTTP, use `localhost` for both
(e.g. `http://localhost:3000` and `http://localhost:8001`; different ports are
still same-site). `http://127.0.0.1` and `http://localhost` are different
sites and will not share the cookie.

### 4.5 Authenticated requests

`dependencies.py` defines:

```python
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")
```

`get_current_user()`:

1. Reads the `Authorization: Bearer <jwt>` header.
2. Decodes the JWT with `SECRET_KEY` and `ALGORITHM`, requiring `sub`, `sid`,
   and `exp` claims.
3. Parses `sid` as a UUID and loads the `UserSession`.
4. Rejects if the session is missing, belongs to a different user, is revoked,
   or is expired → `401`.
5. Loads the user; missing user → `401`.
6. `is_active=False` → `403`.

The resulting `User` is exposed as the `CurrentUser` dependency. Routes that
need the caller use it or `require_permission(...)`.

Because revocations are checked on every request, a logged-out or
reuse-detected session's access token stops working immediately instead of
waiting for `exp`.

### 4.6 Refresh rotation

`POST /auth/refresh` first passes `require_trusted_origin`:

- Rejects `Sec-Fetch-Site: cross-site` → `403`.
- Requires `Origin` (or `Referer`) to equal `FRONTEND_BASE_URL` → `403`
  otherwise.
- Requests without either header are rejected → `403`.

It then reads the `refresh_token` cookie and calls `rotate_refresh_token()`:

1. Look up the `RefreshToken` by hash.
2. Lock the related `UserSession` `FOR UPDATE` first.
3. Lock the token row `FOR UPDATE` and re-read its current state (consistent
   lock ordering prevents deadlocks).
4. Invalid token → `401` "Invalid refresh token".
5. Missing session → `401` "Invalid session".
6. **Reuse detection**: if `used_at` is already set, revoke the session
   (`revoked_at = now`) and return `401` "Refresh token reuse detected; session
   revoked".
7. Reject if the session or token is revoked or expired.
8. Re-check the user is present, active, and email-verified.
9. Issue a new opaque refresh token, mark the old one `used_at` and
   `replaced_by_id = new token`, update `last_used_at`.
10. Any exception rolls back the transaction.
11. Set the new refresh cookie and return a new access token (same `sub` + `sid`)
    plus the user's roles.

This means every refresh consumes the previous token. Presenting a consumed
token is treated as theft and kills the whole session.

### 4.7 Password reset

`POST /auth/forgot-password` (`ForgotPasswordRequest`: `email`)

- Always returns the same message to prevent account enumeration.
- If the user exists, generates an opaque random token, stores only its SHA-256
  hash in `password_reset_tokens` with `PASSWORD_RESET_EXPIRE_MINUTES` (default
  30) expiry, builds a `FRONTEND_BASE_URL/reset-password?token=...` link, and
  queues the email.

`POST /auth/reset-password` (`ResetPasswordRequest`: `token`, `new_password`)

- Unknown, expired, or already-used token → `400` (same generic message).
- Locks the user, then re-reads and locks the token to serialize concurrent
  requests.
- Rehashes and saves the new password.
- Marks the token used and invalidates every other outstanding reset token for
  that user.
- Revokes **all** existing user sessions, forcing re-login everywhere.
- Any exception rolls back the transaction.

### 4.8 Logout

`POST /auth/logout` requires a valid access token (`CurrentUser`). It decodes
`sid` from the bearer token, revokes that session, and deletes the refresh
cookie.

`POST /auth/logout-all` requires a valid access token and revokes every active
session for the authenticated user. Both endpoints return a message; the
refresh cookie is cleared in either case.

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
| `POST /auth/{register,login,forgot-password,reset-password}` | Public |
| `POST /auth/refresh` | Refresh cookie + trusted origin |
| `POST /auth/{logout,logout-all}` | Bearer (`CurrentUser`) |
| `GET /auth/verify-email` | Signed token |
| `GET /posts`, `GET /posts/{id}` | Public |
| `GET/POST/PUT/DELETE /my/posts` | `CurrentUser` + `post.*` permissions |
| `GET/POST/PUT/DELETE /users` | `user.*` permissions |
| `GET/PATCH /notifications` | `CurrentUser` (scoped to owner) |
| `/admin/roles/*` | RBAC management permissions |
| `GET /health`, `GET /` | Public |
| `/tasks/*`, `/email-test/send` | Public (see gaps) |

`CurrentUser` alone enforces a valid bearer token, an existing unrevoked
session, and an active account. `require_permission` additionally enforces
fine-grained capabilities.

---

## 6. Configuration

Auth-relevant settings in `core/config.py` (values from `.env`):

| Setting | Purpose |
|---|---|
| `SECRET_KEY` | JWT signing and itsdangerous signing |
| `ALGORITHM` | JWT algorithm, default `HS256` |
| `APP_ENV` | Enables production security validation when `production` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access token lifetime (default 15) |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Session/refresh lifetime (default 7) |
| `PASSWORD_RESET_EXPIRE_MINUTES` | Reset token lifetime (default 30) |
| `COOKIE_SECURE` | Adds `Secure` to the refresh cookie |
| `COOKIE_SAMESITE` | `lax`, `strict`, or `none`; `none` requires `Secure` |
| `API_BASE_URL` | Base URL used in verification links |
| `FRONTEND_BASE_URL` | Trusted origin, reset links, verification UI |
| `DATABASE_URL` | Persistent store for users/sessions/tokens |

When `APP_ENV=production`, startup fails unless `COOKIE_SECURE=true`,
`SECRET_KEY` is at least 32 characters, `FRONTEND_BASE_URL` uses HTTPS, and
`SameSite=None` is paired with `Secure`.

Email-verification max age is still a function default (3600s).

CORS allows `http://localhost:3000` with credentials. The refresh endpoint also
requires the request `Origin` to match `FRONTEND_BASE_URL`.

---

## 7. Error responses

| Status | Meaning in auth context |
|---|---|
| `400` | Invalid, expired, or already-used verification/reset token |
| `401` | Bad credentials, missing/invalid bearer, revoked session, invalid/expired/reused refresh token |
| `403` | Inactive account, unverified email, missing permission, or untrusted/cross-site refresh |
| `404` | User not found (verification) |
| `409` | Email already registered |
| `500` | Default role not configured |

`401` responses for bearer auth include `WWW-Authenticate: Bearer`.

---

## 8. Known gaps

Still open and relevant to a security review:

1. **No scheduled cleanup** for expired `user_sessions`, `refresh_tokens`, and
   `password_reset_tokens` rows.
2. **Hard-coded, unused API key.** `verify_api_key()` in `dependencies.py`
   compares against `"my-secret-key"` and is not used by any route. Remove it or
   replace it with managed secrets before relying on API-key auth.
3. **Unauthenticated operational endpoints.** `/tasks/*` and
   `/email-test/send` are public and can trigger work or send email.
4. **No rate limiting** on login, refresh, forgot-password, verification, or
   logout (planned in the roadmap).
5. **Refresh token is only protected by the cookie.** There is no per-token
   device binding beyond captured user-agent/IP metadata (which is stored but
   not enforced).
6. **Production cookie settings depend on configuration.** `COOKIE_SECURE` must
   be enabled behind HTTPS; the non-production default is `false`.
7. **Frontend access token lives in `localStorage`.** This is exposed to XSS;
   the HttpOnly refresh cookie limits the blast radius because refresh rotation
   revokes the session on reuse, but moving to an in-memory/access-cookie
   strategy would be stronger.

---

## 9. Frontend integration

The Next.js client (`fastapi-tutorial-frontend`) integrates with this contract
in `lib/api.ts` and `lib/AuthProvider.tsx`:

| Concern | Implementation |
|---|---|
| Access token | Kept in `localStorage` and sent as `Authorization: Bearer` |
| Roles | Cached in `localStorage` for admin navigation |
| Refresh cookie | HttpOnly; the client never reads it |
| Silent restore | `restoreSession()` refreshes when the access token is missing or expired |
| 401 recovery | `apiFetch()` refreshes once, then retries the original request |
| Concurrent refreshes | A single shared `refreshPromise` prevents rotation races |
| Logout | `logoutRequest()` revokes the server session, then clears local state |
| Unauthorized events | `AuthProvider` redirects to `/login` after a failed refresh |

Required client configuration:

- `NEXT_PUBLIC_API_URL` must use the same site as the app, e.g.
  `http://localhost:8001` for an app at `http://localhost:3000`. A
  `127.0.0.1` API URL is cross-site and will break the `SameSite=Lax` cookie.
- Requests to `/auth/refresh`, `/auth/login`, and `/auth/logout` use
  `credentials: "include"` so cookies are sent and stored.
- The API's `FRONTEND_BASE_URL` must match the browser origin exactly for the
  refresh endpoint's trusted-origin check.
- Restart the Next.js dev server after changing `NEXT_PUBLIC_*` variables,
  because they are inlined into the client bundle.

---

## 10. Quick reference

```text
Register ──► verify email ──► Login
                                 │
                    ┌────────────┴────────────┐
                    ▼                         ▼
             access JWT (Bearer)      refresh cookie (opaque)
             15 min (config)          session lifetime, path=/auth
                    │                         │
                    ▼                         ▼
             API requests              POST /auth/refresh
                    │                         │
                    │                  rotate token (old consumed)
                    │                         │
                    │                  reuse ──► revoke session, 401
                    ▼
              POST /auth/logout
              (Bearer, revokes sid)
```

### Endpoints

| Method | Path | Auth required |
|---|---|---|
| `POST` | `/auth/register` | No |
| `GET` | `/auth/verify-email` | Signed token |
| `POST` | `/auth/login` | Credentials |
| `POST` | `/auth/refresh` | Refresh cookie + trusted origin |
| `POST` | `/auth/forgot-password` | No |
| `POST` | `/auth/reset-password` | Reset token |
| `POST` | `/auth/logout` | Bearer |
| `POST` | `/auth/logout-all` | Bearer |
| `GET` | `/auth/me` | Not implemented |

### Files at a glance

```text
security.py            hash/verify passwords, JWT, opaque refresh tokens
security_csrf.py       trusted Origin/Referer check for refresh
auth_sessions.py       sessions, rotation, reuse detection, revocation
password_resets.py     hashed one-time reset tokens, session revocation
email_tokens.py        email-verification signed tokens (1h)
routers/auth.py        register, verify, login, refresh, reset, logout
dependencies.py        OAuth2 bearer, get_current_user, CurrentUser
core/rbac.py           permissions, require_permission
models.py              User, UserSession, RefreshToken, PasswordResetToken, RBAC
```
