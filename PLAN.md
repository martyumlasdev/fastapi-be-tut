# FastAPI + Next.js Learning Roadmap

A step-by-step learning project for building a production-style FastAPI + Next.js application.

The roadmap is ordered by **implementation dependencies**, so each topic builds on concepts learned earlier.

---

## Phase 1 — Core API Architecture

* [x] Project setup
* [x] Routers
* [x] Users CRUD
* [x] Relationships
* [x] Dependencies / `Depends()`
* [x] Authentication & authorization
* [x] `Annotated` dependency patterns
* [x] Application configuration
* [x] Services / business logic layer

---

## Phase 2 — Frontend Integration

* [x] Next.js + TypeScript setup
* [x] API client
* [x] Generic `apiFetch<T>`
* [x] Authentication flow
* [x] JWT storage
* [x] Protected routes / dashboard
* [x] CRUD integration
* [x] Global 401 handling

---

## Phase 3 — Application Lifecycle & Database

* [x] Lifespan / startup & shutdown
* [x] Alembic migrations
* [x] Seeders & factories
* [x] PostgreSQL setup and configuration
* [x] Migrate the application from SQLite to PostgreSQL
* [ ] Verify Alembic migrations against PostgreSQL
* [ ] Verify existing relationships, constraints, and queries
* [ ] SQLAlchemy ORM Events (Laravel model observer equivalent)

### Goal

Learn how to reliably create test/development data instead of manually inserting records.

---

## Phase 4 — Files & User Accounts

* [x] File uploads
* [x] Static/media file serving
* [x] Email infrastructure
* [x] Email verification
* [x] Password reset

### Dependency

```text
Email infrastructure
        ↓
Email verification
        ↓
Password reset
```

File uploads are mostly independent of email, so they are introduced first.

---

## Phase 5 — Background Processing

* [x] FastAPI `BackgroundTasks`
* [x] Task queues
* [x] Queue workers
* [x] Notifications

### Dependency

```text
BackgroundTasks
        ↓
Task queues
        ↓
Workers
        ↓
Notifications
```

Email will provide a practical example of why background processing is useful.

Example:

```text
User registers
      ↓
Create account
      ↓
Queue verification email
      ↓
Worker sends email
      ↓
User verifies account
```

---

## Authentication Hardening

* [x] Authentication architecture review
* [x] Database-backed user sessions
* [x] Access and refresh token implementation
* [x] Refresh token rotation and reuse detection
* [x] Logout and session revocation
* [x] Password and email token hardening
* [x] Frontend integration and security configuration
* [x] Swagger verification

---

## Phase 6 — Performance & Abuse Protection

* [x] Rate limiting
* [x] Caching
* [x] Cache invalidation / cache strategies

### Completed implementation

* [x] Global Redis-backed rate limiting
* [x] Endpoint-specific authentication rate limits
* [x] Public paginated posts cache with search-aware keys
* [x] Version-based invalidation after create, update, and delete commits
* [x] Individual post detail caching, including cover-image URLs
* [x] Manual cache creation, expiration, and repopulation checks (60-second TTL)

### Follow-up verification (Phase 8 / Phase 9)

* [ ] Automated cache-hit and fresh-response assertions after mutations
* [ ] Verify Redis failure behavior and initial cache-version handling
* [ ] Review cache concurrency, eviction, and invalidation failure handling

### Dependency

Rate limiting comes before caching because rate limiting is primarily an API protection/security concern, while caching is primarily a performance concern.

Rate limiting applies to global API traffic and selected authentication endpoints. Areas to review during security hardening include:

```text
/login
/password-reset
/email-verification
/API endpoints
```

---

## Phase 7 — Real-Time Features

* [ ] WebSocket fundamentals
* [ ] Connection management and disconnect handling
* [ ] WebSocket authentication and user-specific delivery
* [ ] Real-time notifications
* [ ] Next.js WebSocket integration and reconnection
* [ ] Verify end-to-end notification delivery
* [ ] Redis Pub/Sub for cross-process delivery, if needed

### Dependency

The notification system is learned first, then WebSockets can be used to deliver notifications in real time.

```text
Notification
      ↓
WebSocket
      ↓
Real-time notification
```

---

## Phase 8 — Quality & Maintainability

* [ ] Testing
* [ ] Unit tests
* [ ] API / integration tests
* [ ] Authentication tests
* [ ] File upload tests
* [ ] Background-job tests
* [ ] Logging
* [ ] Error handling
* [ ] Structured application logging

---

## Phase 9 — API & Security

* [ ] OpenAPI / API documentation
* [ ] Security hardening
* [ ] Input validation
* [x] Authentication hardening
* [ ] CORS / security configuration
* [ ] Rate-limit hardening
* [ ] Production secrets / configuration

---

## Phase 10 — Deployment

* [ ] Docker
* [ ] Docker Compose / multi-service development
* [ ] Production configuration
* [ ] Production database
* [ ] Reverse proxy / HTTPS
* [ ] AWS deployment
* [ ] Monitoring / health checks
* [ ] Production deployment workflow
* [ ] Production PostgreSQL configuration
* [ ] Production database credentials and environment variables
* [ ] Database backups and recovery

---

## Phase 11 — Advanced Database

* [ ] Async SQLAlchemy
* [ ] Async database dependencies
* [ ] Async services
* [ ] Async performance / concurrency considerations

Async SQLAlchemy is intentionally placed near the end because it changes the database access pattern throughout the application.

The project will remain **synchronous SQLAlchemy** until this phase.

---

# Overall Dependency Chain

```text
Core FastAPI
    ↓
Authentication
    ↓
Services
    ↓
Frontend
    ↓
Alembic
    ↓
Seeders / Factories
    ↓
File Uploads
    ↓
Email
    ↓
Email Verification
    ↓
Password Reset
    ↓
Background Tasks
    ↓
Task Queues
    ↓
Notifications
    ↓
Rate Limiting
    ↓
Caching
    ↓
WebSockets
    ↓
Testing / Logging / Error Handling
    ↓
Security
    ↓
Docker
    ↓
AWS
    ↓
Async SQLAlchemy
```

---

# Current Progress

Last updated: 2026-11-25

| Phase | Status |
| --- | --- |
| 1 — Core API Architecture | Complete |
| 2 — Frontend Integration | Complete |
| 3 — Application Lifecycle & Database | PostgreSQL in use; remaining verification and ORM events pending confirmation |
| 4 — Files & User Accounts | Complete |
| 5 — Background Processing | Complete per existing checklist |
| Authentication Hardening | Complete per existing checklist |
| 6 — Performance & Abuse Protection | Implementation complete; automated verification deferred |
| 7 — Real-Time Features | Next |
| 8 — Quality & Maintainability | Pending |
| 9 — API & Security | Pending |
| 10 — Deployment | Pending |
| 11 — Advanced Database | Pending |

## Immediate next topic

**Phase 7.1 — WebSocket Fundamentals**

Continue with connection management, authentication, real-time notifications, and frontend integration before Phase 8.

## Outstanding checkpoints

* Phase 3: Confirm PostgreSQL migration verification, relationship/constraint checks, and SQLAlchemy ORM events. These are not marked complete without confirmation.
* Phase 6: Redis version increments were manually verified (create: 3 → 4, update: 4 → 5, delete: 5 → 6). Detail cache creation, TTL, and repopulation were observed. Actual cache-hit instrumentation and fresh-response assertions remain pending.
* Phase 7: Confirm whether persistent in-app notifications already exist before integrating real-time delivery.

## Remaining learning order

1. Real-time features
2. Testing, logging, and error handling
3. API and security hardening
4. Docker and AWS deployment
5. Async SQLAlchemy

Keep SQLAlchemy synchronous until Phase 11. Use idiomatic Python and FastAPI patterns and `uv` for dependency management.

---

# Learning Rule

For this project:

> **Learn the concept → implement it → use it in the application → move to the next dependency.**

Avoid introducing advanced infrastructure before the project actually needs it.
