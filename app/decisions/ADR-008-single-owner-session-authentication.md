# ADR-008: Single-Owner Session Authentication

**Status:** Accepted

## Context

ADR-006 introduced a temporary shared bearer token for Phase 1 local development. A browser-entered bearer credential is not an acceptable long-term boundary: JavaScript can access it, it cannot be individually revoked as a browser session, and it does not provide a secure owner login lifecycle for remote HTTPS use.

This harness is private and has exactly one owner. Its browser REST boundary needs a small, server-controlled authentication design without adding a user directory or public account-recovery surface.

## Decision

This ADR supersedes ADR-006 for browser REST authentication. The private stdio MCP identity remains independent of browser authentication.

After private bootstrap, the PostgreSQL system of record permits at most one singleton owner account. A migration cannot guarantee that a row is nonempty at every instant, but the database enforces normalized username uniqueness and prevents a second owner. The password is stored only as an Argon2id PHC verifier; raw passwords are never persisted, logged, placed in audit payloads, accepted from environment variables or command arguments, or exposed through web endpoints.

Browser login creates a high-entropy opaque session. The database stores only a SHA-256 hash of that session value, plus issuance, activity, expiration, and revocation metadata. Server-side session records permit immediate logout and password-reset revocation. There is no shared bearer-token fallback after cutover.

Initial owner bootstrap and password reset are private, interactive operator actions on the VPS/Tailscale administration path. They use TTY password entry and do not create a public registration or recovery flow.

The same-origin PWA receives its session in an `HttpOnly`, `Secure`, `SameSite=Strict` cookie. Unsafe same-origin requests require exact-origin validation as CSRF defense. The application will not add CORS or credentialed cross-origin browser access for this authentication design.

## Consequences

The authentication schema is additive and is deliberately isolated from domain tables. Login rate limiting uses bounded, database-backed attempt records keyed by normalized username and time; operational code is responsible for retaining only the configured bounded window.

Passkeys, MFA, account recovery, password-reset email links, multiple accounts or roles, trusted-device persistence, external identity providers, and public registration are deferred. Adding any of them requires a new design decision and a security review.

Existing browser clients must migrate from the ADR-006 bearer token to the session login flow. MCP continues to identify its private actor independently and does not consume browser cookies.
