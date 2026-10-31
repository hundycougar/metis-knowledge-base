# ADR-006: Phase 1 Local Development API Authentication

**Status:** Superseded by ADR-008 for browser REST authentication

> Historical Phase 1 record only. The former environment bearer setting, browser bearer headers, and browser token storage are not current configuration or supported behavior.

## Context

The API contract requires every non-health endpoint to authenticate. Phase 1 introduces the first write-capable endpoints, while the production identity mechanism and deployment topology remain intentionally deferred.

## Decision

Phase 1 used a fail-closed bearer credential supplied through an environment variable. This replaced behavior is retained only for decision history; no current request may use it. Its value was compared safely and was never committed, stored in application tables, recorded in audit payloads, or logged.

The PWA accepts the token interactively and retains it only for the current browser session. Audit records identify the authenticated Phase 1 actor as the local user rather than recording the credential.

## Consequences

This permits secure-enough local development and validates the required authenticated transport boundary without prematurely selecting a user directory, hosted identity provider, password database, or production session architecture. This is not a substitute for the strong production authentication, secure cookie, CSRF, and MFA/passkey posture described in the security design. Those decisions must be made before public/remote production access.
