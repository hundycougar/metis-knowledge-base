# Single-Owner Session Authentication Implementation Plan

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

**Goal:** Replace the browser-entered shared API bearer token with a secure single-owner username/password login and server-revocable cookie sessions.

**Architecture:** PostgreSQL remains the canonical system of record. A dedicated authentication repository/service owns a singleton owner account, Argon2id password verifier, and opaque session-token hashes; application services continue to own domain mutations. The same-origin React PWA authenticates through an `HttpOnly`, `Secure`, `SameSite=Strict` cookie and never reads or persists an access credential in JavaScript. The private stdio MCP identity remains independent.

**Tech Stack:** FastAPI, SQLAlchemy, Alembic, PostgreSQL, Argon2id (`argon2-cffi`), React/TypeScript, Vitest, pytest.

---

## Scope and constraint ledger

- Replace the temporary `API_ACCESS_TOKEN` browser/API boundary; do not retain bearer-token fallback after cutover.
- Implement exactly one owner account, not registration, email recovery, password-reset links, social login, multi-user authorization, MFA, or passkeys.
- Persist only password verifiers and one-way session-token hashes. Never persist/log raw passwords, raw tokens, reset tokens, or credentials in audit payloads.
- Use a database-backed opaque session so logout and operator password resets revoke access immediately.
- Secure same-origin cookie requests with `SameSite=Strict` and exact-origin checks on unsafe methods. Do not add CORS or credentialed cross-origin access.
- Add an interactive operator-only bootstrap/reset command for the existing private VPS/Tailscale administration path. It must use `getpass` and never accept a password through environment variables, command arguments, or a web endpoint.
- Preserve the FastAPI/service/repository boundary, PostgreSQL canonicality, auditability, and private MCP actor semantics.
- Defer passkeys/MFA, account recovery, multiple accounts/roles, trusted-device persistence, public password-reset email, and external identity providers.

## Tasks

### Task 1: Record the authentication decision and add the additive schema migration

**Files:**
- Create: `decisions/ADR-008-single-owner-session-authentication.md`
- Create: `apps/api/migrations/versions/0009_single_owner_sessions.py`
- Create: `apps/api/tests/test_auth_migration.py`
- Modify: `apps/api/pyproject.toml`
- Modify: `apps/api/uv.lock`

**Behavior:** Supersede ADR-006 for browser REST authentication. Create dedicated `auth_users`, `auth_sessions`, and bounded `auth_login_attempts` tables. Enforce a singleton owner in the database; retain only Argon2id hashes and SHA-256 session-token hashes. Ensure upgrade/downgrade is deterministic and revision IDs fit Alembic metadata constraints.

**TDD:** First add migration-contract tests for upgrade SQL, required tables/indexes/constraints, and downgrade SQL. Run the focused tests red, then write the smallest migration. Add the Argon2 dependency and regenerate the lockfile.

### Task 2: Add the isolated authentication service and interactive operator command

**Files:**
- Create: `apps/api/src/personal_assistant_api/auth_repository.py`
- Rewrite: `apps/api/src/personal_assistant_api/auth.py`
- Create: `apps/api/src/personal_assistant_api/auth_admin.py`
- Create/modify: focused `apps/api/tests/test_authentication.py` and `apps/api/tests/test_auth_admin.py`

**Behavior:** Normalize a bounded username, verify a sufficiently long password with Argon2id, create high-entropy opaque sessions, hash only the session value at rest, enforce 12-hour idle and 7-day absolute expiry, revoke a session on logout, and revoke all sessions on password reset. Enforce generic login failures and bounded database-backed login throttling. The operator command bootstraps exactly one owner or resets its password through TTY `getpass`; it must not print a password, hash, or token.

**TDD:** Demonstrate tests fail for bootstrap, successful verification, rejected wrong credentials, token-hash-only persistence, expiry, reset revocation, and throttling before implementing each behavior.

### Task 3: Expose cookie-session auth and bind authenticated identity to REST services

**Files:**
- Modify: `apps/api/src/personal_assistant_api/api.py`
- Modify as needed: `apps/api/src/personal_assistant_api/core.py`, `knowledge_service.py`, `ingestion_service.py`, `planning_service.py`, `retrieval_service.py`, `mcp_server.py`, `main.py`
- Modify: API contract test modules under `apps/api/tests/`

**Behavior:** Add public `POST /api/v1/auth/login`, `GET /api/v1/auth/session`, and `POST /api/v1/auth/logout`; retain health/readiness as public. Protect all other `/api/v1` routes with a session dependency, exact same-origin validation on unsafe methods, and a derived `AuditActor("USER", owner_id)` passed through the existing service boundary. Login sets an `HttpOnly; Secure; SameSite=Strict; Path=/` cookie. The session endpoint and all protected route failures return safe, generic unauthorized errors. MCP retains its independent `HERMES` actor and never depends on browser cookies.

**TDD:** Test unauthenticated protected requests, login, session check, cookie attributes, logout/revocation, unsafe cross-origin rejection, safe read behavior, authenticated canonical mutation actor identity, and MCP regression isolation.

### Task 4: Replace the token UI with a login/logout session UI

**Files:**
- Modify: `apps/web/src/App.tsx`
- Modify: `apps/web/src/App.test.tsx`
- Modify only if required: `apps/web/src/styles.css`

**Behavior:** Remove the API token state, `sessionStorage`, `Authorization` header, and token prompt. On load, call the safe session endpoint. Render an accessible username/password form when unauthenticated; keep the password only in transient component state and clear it after submission. Use cookie-backed same-origin fetches without authorization headers, show an authenticated refresh/log-out control, and return to the login view if a protected request returns 401.

**TDD:** First prove that the old token prompt/storage/header behavior is absent and that unauthenticated/authenticated/login/logout states render and interact correctly. Then implement the smallest UI change and retain tab/workflow accessibility coverage.

### Task 5: Remove obsolete bearer configuration and complete documentation

**Files:**
- Modify: `compose.yaml`, `.env.example`, `.github/workflows/ci.yml` if it sets the bearer token
- Modify: `README.md`, `infra/aws/README.md`, `docs/01-system-architecture.md`, `docs/09-api-contracts.md`, `docs/12-security-privacy.md`, `docs/14-testing-strategy.md`, `backlog/MVP.md`

**Behavior:** Remove the mandatory API bearer-token runtime variable and all user-facing token-entry guidance. Document the operator bootstrap/reset procedure without putting credentials in files; document session contract, CSRF/origin posture, expiration, logout/revocation, deferred MFA/passkeys, and the no-bearer-fallback cutover.

### Task 6: Verify, deploy, and provide a controlled cutover

**Verification:**
1. Run API formatting, lint, focused auth/migration tests, full pytest, and offline Alembic SQL generation.
2. Run web lint, typecheck, focused/full Vitest, and production build.
3. Rebuild/recreate affected local Compose images, apply migration without deleting canonical volumes, bootstrap a local disposable owner interactively, and smoke login → protected read → logout → rejected protected read.
4. Run `git diff --check`, independent spec and security/quality reviews, then commit the verified slice.
5. Transfer the source snapshot over private Tailscale, rebuild API/web, apply the additive production migration, remove legacy bearer configuration before the API restart, then bootstrap the production owner only through a private interactive terminal. Verify browser login/logout and protected application use over HTTPS. Do not place the chosen username or password in chat, shell history, source, or committed files.
6. Record only verified evidence in `backlog/MVP.md`; retain the existing untracked `var/imports/phase3-smoke/` artifact.
