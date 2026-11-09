# FastAPI Authentication Architecture & Security Hardening

**Project:** FastAPI + Next.js learning application  
**Status:** Backend authentication and hardening implemented and manually exercised; frontend integration, automated security tests, and deployment validation remain pending.  
**Last updated:** 2026-11-09

> This is an implementation-oriented record based on the project's discussed code and manual checkpoints, not a source-code audit. Confirm exact function signatures, imports, routes, and schemas against the repository before using examples verbatim.

## 1. Architecture at a glance

- **Backend:** FastAPI, synchronous SQLAlchemy, PostgreSQL, Alembic.
- **Frontend:** Next.js App Router, TypeScript, Tailwind CSS.
- **Password hashing:** `pwdlib` with Argon2 via `PasswordHash.recommended()`.
- **Access credentials:** short-lived JWTs signed with the configured `SECRET_KEY` and `ALGORITHM`, containing `sub` (user ID), `sid` (database session UUID), and `exp`.
- **Refresh credentials:** cryptographically random opaque tokens; only SHA-256 hashes stored in PostgreSQL; raw tokens delivered through HttpOnly cookies.
- **Session control:** `user_sessions` database records; session revocation invalidates associated access JWTs on the next authenticated request.
- **Password recovery:** random reset tokens, hashed in PostgreSQL, 30-minute expiration, single-use enforcement, and revocation of other reset links and all sessions.
- **Email:** existing Celery email workflow and MailHog for local testing.

### Trust boundaries

1. The browser receives the **access JWT** in the login/refresh JSON response and explicitly sends it as `Authorization: Bearer ...`.
2. The browser stores the **refresh token** as an HttpOnly cookie. JavaScript cannot read it, but the browser automatically attaches it to eligible requests.
3. PostgreSQL stores only **hashes** of refresh and reset tokens, not their raw values.
4. FastAPI validates JWT signature, expiration, user status, and session status on protected endpoints.
5. UI role checks are only presentation controls. FastAPI authorization dependencies remain authoritative.

## 2. Key code locations

| File | Responsibility |
|---|---|
| `src/fastapi_tutorial/security.py` | Password hashing, JWT creation, random token generation, token hashing |
| `src/fastapi_tutorial/dependencies.py` | `get_current_user`, `CurrentUser`, JWT and session validation |
| `src/fastapi_tutorial/models.py` | `User`, `UserSession`, `RefreshToken`, `PasswordResetToken` and RBAC models |
| `src/fastapi_tutorial/services/auth_sessions.py` | Create, rotate, revoke one, and revoke all sessions |
| `src/fastapi_tutorial/services/password_resets.py` | Issue and atomically consume password-reset tokens |
| `src/fastapi_tutorial/routers/auth.py` | Authentication HTTP endpoints and cookie operations |
| `src/fastapi_tutorial/security_csrf.py` | Trusted-origin checks for cookie-authenticated refresh |
| `src/fastapi_tutorial/core/config.py` | Environment-driven authentication and cookie configuration |
| `src/fastapi_tutorial/events.py` | SQLAlchemy audit hooks and sensitive-field exclusions |
| `src/fastapi_tutorial/validators/password.py` | Reusable Pydantic password validation |

The frontend currently has an API client, login page, and dashboard. The move from `localStorage` to in-memory access tokens plus cookie-based refresh was requested for Copilot integration; do not assume it has been completed.

## 3. Database schema

### `user_sessions`

| Column | Purpose |
|---|---|
| `id` (UUID PK) | Session identifier included as JWT `sid` |
| `user_id` (FK) | Owner of session |
| `expires_at` | Absolute session expiration |
| `revoked_at` | Revocation timestamp; non-null means inactive |
| `created_at` | Creation timestamp |
| `last_used_at` | Last successful refresh |
| `user_agent` | Optional client metadata |
| `ip_address` | Optional client metadata |

### `refresh_tokens`

| Column | Purpose |
|---|---|
| `id` (UUID PK) | Token record ID |
| `session_id` (FK) | Parent user session |
| `token_hash` (unique) | SHA-256 digest of raw refresh token |
| `created_at`, `expires_at` | Lifetime tracking |
| `used_at` | Indicates token has been rotated/consumed |
| `revoked_at` | Explicit token revocation, where used |
| `replaced_by_id` | Points to successor refresh-token record |

A session can have **multiple refresh-token rows** due to rotation. This is intentional.

### `password_reset_tokens`

| Column | Purpose |
|---|---|
| `id` (integer PK) | Reset token record ID |
| `user_id` (FK) | Account being recovered |
| `token_hash` (unique) | SHA-256 digest of raw email-link token |
| `created_at`, `expires_at` | 30-minute validity window by default |
| `used_at` | Consumed or invalidated timestamp |

`used_at` is currently used both for successful consumption and invalidation of other outstanding reset tokens. A separate `revoked_at` would improve forensic clarity, but is not required for rejection logic.

## 4. Configuration

Example development settings:

```dotenv
APP_ENV=development
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=7
PASSWORD_RESET_EXPIRE_MINUTES=30
COOKIE_SECURE=false
COOKIE_SAMESITE=lax
FRONTEND_BASE_URL=http://localhost:3000
```

Production requirements include HTTPS, `COOKIE_SECURE=true`, a strong randomly generated signing secret, correctly scoped CORS, and secure secret distribution. Never commit `.env` or real tokens.

A Pydantic `model_validator(mode="after")` rejects certain unsafe production settings, including `COOKIE_SECURE=false`, too-short `SECRET_KEY`, and non-HTTPS `FRONTEND_BASE_URL`. The user verified that production startup fails with `COOKIE_SECURE=false`. This is a **baseline guard**, not comprehensive deployment validation.

**Cookie:** `HttpOnly`, `SameSite=Lax`, `path=/auth`, `Secure` in production. Login and refresh set the cookie; logout endpoints delete it with matching path. The refresh response must not extend the original absolute session expiry.

**CORS:** Allow the actual frontend origin explicitly, and enable credentials when browser requests need cookies. Do not use wildcard origins with credentialed requests. Check the deployed frontend/API site relationship: `SameSite=Lax` may not work for genuinely cross-site architectures, which require a separate cookie/CSRF design review.

## 5. Password hashing and JWT creation

Passwords are hashed using `PasswordHash.recommended()` (Argon2). Never store plaintext passwords or password hashes in audit change payloads.

```python
from datetime import datetime, timedelta, timezone
import jwt


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    duration = (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload = data.copy()
    payload["exp"] = datetime.now(timezone.utc) + duration
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
```

Use `is not None` instead of `expires_delta or ...`, because `timedelta(0)` is falsy and should not silently select the default.

At login, create an access JWT with at least:

```python
{"sub": str(user.id), "sid": str(user_session.id)}
```

### JWT validation

`get_current_user` validates the JWT using PyJWT with required claims `sub`, `sid`, and `exp`. It parses `sid` as a UUID, loads the session, checks session ownership, revocation and expiry, and verifies the user still exists and is active.

**Security trade-off:** The DB lookup on every authenticated request makes access JWTs promptly revocable, but means access authentication is not purely stateless and adds database load. This is intentional.

## 6. HTTP authentication contract

Confirm precise route response bodies against the current router.

| Route | Auth input | Core behavior |
|---|---|---|
| `POST /auth/register` | Registration schema | Create user, assign default role, send email verification |
| `POST /auth/login` | Form fields `username`, `password` | Verify credentials and email; create DB session; return access JWT and roles; set refresh cookie |
| `POST /auth/refresh` | Refresh cookie + trusted Origin | Rotate refresh token; return new access JWT; set replacement cookie |
| `POST /auth/logout` | Access JWT | Revoke current session; clear refresh cookie |
| `POST /auth/logout-all` | Access JWT | Revoke all user's sessions; clear refresh cookie |
| `POST /auth/forgot-password` | JSON `email` | Send reset link when account eligible; return generic response |
| `POST /auth/reset-password` | JSON `token`, `new_password` | Single-use token validation, password update, other reset-token invalidation, all-session revocation |
| `GET /auth/verify-email` | Signed email verification token | Verify account email according to existing endpoint |

The refresh endpoint is cookie-authenticated and requires `Origin: <trusted frontend origin>` or an accepted same-origin `Referer` per `require_trusted_origin`. A bare curl request without these headers is intentionally rejected with `403`.

### Login example

```bash
curl -i -c cookies.txt \
  -X POST http://localhost:8001/auth/login \
  -d 'username=YOUR_EMAIL' \
  -d 'password=YOUR_PASSWORD'
```

### Refresh example

```bash
curl -i -b cookies.txt -c cookies.txt \
  -H 'Origin: http://localhost:3000' \
  -X POST http://localhost:8001/auth/refresh
```

### CSRF rejection tests

```bash
curl -i -b cookies.txt \
  -H 'Origin: https://malicious.example' \
  -X POST http://localhost:8001/auth/refresh

curl -i -b cookies.txt \
  -X POST http://localhost:8001/auth/refresh
```

Both should return `403` with the current strict Origin/Referer policy. `cookies.txt` contains a sensitive raw refresh token: add it to `.gitignore`, avoid sharing it, and delete it after testing.

## 7. Refresh rotation and replay detection

1. Hash the submitted opaque refresh token with SHA-256.
2. Look up its database record.
3. Lock the associated session and token rows using PostgreSQL `FOR UPDATE` and refresh ORM state as appropriate.
4. Reject revoked/expired sessions and tokens, inactive/unverified users, and invalid tokens.
5. If a previously used token is submitted, mark the entire session revoked and reject the request (`401`).
6. Otherwise generate a new random token, store its hash, mark the prior token `used_at`, set `replaced_by_id`, update session `last_used_at`, and commit.
7. Return a new access JWT and set the new raw refresh token as an HttpOnly cookie.

**Important concurrency behavior:** Two refreshes using the same old token can cause the second request to be treated as replay, revoking the session. A single-flight refresh Promise within a browser tab helps, but **does not coordinate separate tabs**. Cross-tab refresh coordination must be designed and tested during frontend integration. Do not weaken backend replay detection as a quick workaround.

## 8. Logout and session revocation

- **Logout:** revoke the current `UserSession` using JWT `sid`, and delete the browser refresh cookie.
- **Logout all:** mark all active sessions for the user revoked, then delete the current browser cookie.
- **Password reset:** update the password and revoke all sessions within the same database transaction.

Because protected routes consult `user_sessions`, old access JWTs are rejected after session revocation even if their cryptographic expiration has not yet passed.

A frontend cannot honestly claim remote revocation succeeded if its logout request failed (for example, an expired access JWT). It can clear local state, but should distinguish that from confirmed server-side logout.

## 9. Password-reset lifecycle

### Issue token (`POST /auth/forgot-password`)

1. Accept email and return a generic response to reduce account enumeration.
2. If eligible, generate `secrets.token_urlsafe(48)`.
3. Store `sha256(raw_token).hexdigest()` with `user_id` and `expires_at` (30 minutes by default).
4. Email a frontend reset URL containing the **raw** token through the existing notification/Celery workflow.
5. Do not place raw tokens in logs or database records.

**Common testing mistake:** Copying the database `token_hash` into the reset request does not work: the service hashes the supplied token again. Submit the raw token from the email link.

### Consume token (`POST /auth/reset-password`)

1. Hash submitted raw token and locate its record.
2. Lock the **User row** to serialize reset attempts using different tokens for the same account.
3. Re-read and lock the submitted reset-token row after acquiring the user lock (`populate_existing=True` as used in the implementation).
4. Reject unknown, expired, or already-consumed tokens, or inactive accounts.
5. Hash and update the new password.
6. Mark the submitted token consumed and mark all other outstanding reset tokens for the user invalidated (`used_at`).
7. Revoke all user sessions.
8. Commit all changes atomically.

Expected: first use `200`; reuse `400`; other previously issued links `400`; old access JWT and refresh cookie `401`; new-password login succeeds.

**Concurrency requirement:** The user-row locking convention must be followed by any other code that modifies these reset tokens. Automated parallel-request tests remain pending.

### Old versus new password-reset mechanism

| Property | Previous `itsdangerous` timed signature | Current database-backed token |
|---|---|---|
| Expiration | `URLSafeTimedSerializer.loads(..., max_age=1800)` | Database `expires_at` |
| Token type | Signed timestamped payload | Random opaque secret |
| Single use | Not inherently | Enforced with `used_at` and locking |
| Individually revocable | Not inherently | Database-controlled |
| Database record | Not required | Required; only hash stored |

The previous token **did expire** on verification. The new design adds consumption, revocation, and concurrency control.

## 10. Password validation

A reusable Pydantic `StrongPassword` type uses `AfterValidator` to enforce:

- Minimum length: 12 characters.
- Maximum length: 128 characters.
- Small local denylist of common passwords.

Apply it to both registration and password-reset request schemas. Invalid input is rejected with `422` before the reset token is consumed.

The small denylist is **not** comprehensive breached-password screening. Add a maintained breached-password check in a later security pass. Also consider resource-abuse protection for expensive Argon2 operations.

## 11. CSRF, CORS, cookies, and XSS

**CSRF:** The refresh cookie is attached automatically by the browser, so `/auth/refresh` checks trusted `Origin`/`Referer` and Fetch Metadata (`Sec-Fetch-Site`). An attacker-controlled cross-site request should not rotate the cookie. Apply appropriate CSRF controls to **every endpoint authenticated through cookies**, not just refresh. Bearer JWTs supplied explicitly in `Authorization` headers are generally not automatically sent cross-site.

**CORS:** Browser access requires an explicit frontend origin and credentials support. CORS is not a substitute for CSRF protection or authentication.

**HttpOnly:** Prevents JavaScript from reading the refresh token directly, but does not eliminate XSS risks; injected scripts can still act within the user's browser. Use framework escaping, CSP where appropriate, and careful third-party scripts.

**SameSite:** `Lax` is useful defense in depth, not a complete CSRF solution. Cookie domain, path, site relationship, HTTPS, and reverse-proxy behavior must be tested in deployment.

## 12. Audit logging and sensitive fields

The SQLAlchemy `before_flush` audit listener iterates over `mapper.column_attrs` for created and updated records. Exclude sensitive keys, e.g.:

```python
AUDIT_SENSITIVE_FIELDS = frozenset({
    "password_hash",
    "token_hash",
    "secret_key",
    "access_token",
    "refresh_token",
})
```

- **Create:** filter `attr.key != "id" and attr.key not in AUDIT_SENSITIVE_FIELDS` in the comprehension.
- **Update:** skip sensitive attributes before accessing their history.
- **Delete:** current implementation records `changes=None`, so it does not capture field values.
- **Models excluded entirely:** `AuditLog`, `UserSession`, `RefreshToken`, `PasswordResetToken`.

A password-only update produces no generic audit entry once `password_hash` is excluded. Consider a separate `password_changed` **security event without sensitive values**.

Historical logs may already contain hashes. Check them using the actual schema, for example:

```sql
SELECT id, changes
FROM audit_logs
WHERE changes::text ILIKE '%password_hash%';
```

Redact any historical sensitive values found, preserving unrelated audit history. A displayed audit entry containing only `is_active` does not by itself prove all historical records are clean.

## 13. Next.js integration specification (pending)

**Target:** In-memory access JWT plus HttpOnly refresh cookie. Remove access-token persistence in `localStorage` and `sessionStorage`.

### Required frontend behavior

1. **Login:** send `username`/`password` in the format expected by `OAuth2PasswordRequestForm`; include credentials; keep returned access token in memory and roles in auth state.
2. **Bootstrap after reload:** call `/auth/refresh` with `credentials: 'include'`; wait for completion before protected-route redirects.
3. **Authenticated API requests:** attach `Authorization: Bearer <access_token>`.
4. **Expired access JWT:** on confirmed auth-related `401`, refresh once and retry the original request once. Preserve method, headers, body, and error handling. No infinite loops.
5. **Single-flight:** share one in-flight refresh Promise among requests in the same tab.
6. **Cross-tab coordination:** account for cookie rotation shared between tabs; a tab-local Promise is insufficient. Implement and test a robust strategy or explicitly document limitations.
7. **Logout/logout all:** call the actual backend endpoint with bearer token; clear local state appropriately; distinguish local cleanup from successful server revocation.
8. **Protected routes:** wait for auth initialization; hide admin navigation based on roles but keep backend RBAC authoritative.
9. **Forgot/reset pages:** request reset email, read raw token from URL, submit `{token, new_password}`, surface `400` and `422` errors, and navigate to login on success.
10. **Email verification:** respect existing backend verification gate.
11. **Security:** never read or store refresh token in JS; never disable CSRF checks or loosen CORS to bypass integration failures.

### Suggested verification matrix

| Scenario | Expected |
|---|---|
| Valid login | Access token in memory, refresh cookie set |
| Reload authenticated page | Refresh restores access without localStorage |
| Access JWT expires | Single refresh, one retry, request succeeds |
| Many simultaneous 401s in one tab | One refresh request |
| Multiple browser tabs | No accidental replay-triggered revocation under designed coordination |
| Logout | Current session revoked; protected requests rejected |
| Logout all | All prior sessions rejected |
| Password reset | Old sessions rejected; new login succeeds |
| Reset token replay | `400` |
| Unauthenticated dashboard | Redirect after initialization, no protected data leak |
| Disabled or unverified user | Backend denies authentication |

## 14. Manual test results recorded during the lessons

- Login, refresh, and logout flows were reported working.
- Trusted-origin refresh succeeded; malicious or missing Origin tests were reported rejected.
- Password reset revoked all existing sessions; database rows showed populated `revoked_at`.
- Database-backed reset token generation and migration worked.
- Submitting a stored token hash was correctly rejected; submitting the raw email token worked.
- Reusing reset tokens and using alternate outstanding tokens after a reset returned `400`.
- User-row locking refactor passed sequential functional checks; **true simultaneous-request testing is not yet evidenced**.
- Password validation passed manual tests.
- Audit sensitive-field filtering was implemented; one safe `is_active` audit record was shown. **Historical audit cleanup not confirmed.**
- Production settings validation correctly failed startup with `APP_ENV=production` and `COOKIE_SECURE=false`.
- Settings-driven login/refresh/reset were reported working.

## 15. Remaining security work and roadmap

| Priority | Work | Roadmap |
|---|---|---|
| High | Redis-backed rate limiting on login, refresh, registration, forgot-password | Phase 6 |
| High | Automated tests for auth lifecycle, replay, cross-tab behavior, and concurrent reset | Phase 8 |
| High | Finish frontend in-memory token and coordinated refresh integration | Frontend follow-up |
| High | Review deployed HTTPS, cookie domain/SameSite, CSRF, CORS, secret handling | Phase 9–10 |
| Medium | Inspect and redact historical sensitive audit values | Phase 9 |
| Medium | Breached-password screening and additional input validation | Phase 9 |
| Medium | OpenAPI response documentation (`400`, `401`, `403`, `422`) | Phase 9 |
| Medium | Security event logs, monitoring, session management UI if needed | Later |

### Known design cautions

- Token replay detection is intentionally strict; concurrency across tabs can log users out unless coordinated.
- The current CSRF origin checker is tailored to a single trusted frontend origin; deployment topology changes require review.
- A 32-character length check does not prove signing-secret entropy; generate secrets cryptographically.
- Authentication code is custom and needs a test suite and security review before production use.
- User-session lookup per request adds DB load but enables immediate revocation.
- The old `itsdangerous` email-verification path remains separate from the new database-backed password-reset system.
- The project's general API-key example (`verify_api_key` with a hardcoded demonstration value) must not be treated as production authentication.

## 16. Laravel comparison

| Laravel concept | Current FastAPI equivalent |
|---|---|
| Password hashing (`Hash`) | `pwdlib` Argon2 helpers |
| Authentication guards/middleware | FastAPI dependencies and JWT/session validation |
| Sanctum SPA cookie session | Different model: our access JWT plus HttpOnly refresh cookie |
| Passport OAuth2 refresh grant | Similar refresh-token lifecycle, **not** a full OAuth2 authorization server |
| Password broker/reset tokens | `password_reset_tokens` service and database |
| Policies/gates | Custom RBAC dependencies (`require_permission`) |
| Events/listeners | SQLAlchemy session event listeners and application services |
| Rate limiter | Planned Redis-backed Phase 6 implementation |

**Takeaway:** This project deliberately implements authentication internals for learning. For production client work, evaluate mature, maintained authentication solutions against the actual requirements rather than assuming custom code is safer.

---

**Next development action:** Complete and verify the Next.js authentication integration, then proceed to Phase 6 Redis-backed rate limiting.
