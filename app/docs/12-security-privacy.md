# Security and Privacy

## Threat Model

The assistant may eventually contain:

- personal notes;
- work notes;
- schedules;
- contacts;
- project information;
- imported documents;
- model-provider credentials;
- integrations.

Treat compromise as high impact.

## Core Controls

- HTTPS only;
- strong authentication;
- single-owner password authentication with server-revocable sessions (MFA/passkeys are deferred, not currently provided);
- least-privilege IAM;
- no public databases;
- secret manager/parameter store;
- dependency/container patching;
- rate limiting;
- audit logging;
- encrypted backups;
- secure session cookies;
- CSRF protection where applicable;
- input validation;
- upload size/type limits.

## Scope

Entities support:

- PERSONAL
- WORK
- SHARED

Provider policy must be capable of saying:

```text
WORK content -> approved providers only
PERSONAL content -> user-configured provider set
```

V1 may implement a simple policy table/service but must not make provider choice impossible to govern later.

## Secrets

Never store credentials in:

- Git;
- Markdown design files;
- normal application tables;
- agent prompts;
- audit event payloads.

Persist a secret reference instead.

## Browser Authentication and Operator Recovery

The browser boundary is one private owner account, bootstrapped and reset only through a private interactive operator terminal. The exact commands require a TTY and accept credentials only from prompts:

```bash
docker compose exec -it api uv run python -m personal_assistant_api.auth_admin bootstrap
docker compose exec -it api uv run python -m personal_assistant_api.auth_admin reset-password
```

The owner passphrase is stored only as an Argon2id verifier. Login creates a high-entropy opaque session; PostgreSQL stores only its SHA-256 hash and expiration/revocation metadata. The PWA receives `pa_session` as `HttpOnly; Secure; SameSite=Strict; Path=/`; JavaScript cannot read it and must not store a credential. Sessions expire after 12 hours idle or seven days absolute, whichever comes first. Logout revokes its record, and an operator password reset revokes all records.

Unsafe same-origin requests require an exact `Origin` match to the public origin. Together with `SameSite=Strict` and no credentialed CORS, this protects cookie-authenticated mutations from cross-site requests. Authentication failures deliberately use a generic unauthorized response, including malformed, unknown, wrong, and throttled login attempts.

This replaces the temporary browser bearer boundary completely: do not configure a legacy application bearer setting or accept bearer fallback. The private MCP service has a separate server-owned actor and does not consume browser cookies. Browser mutations are audited under the owner identity; authentication storage and audit payloads never contain raw passwords or raw session values.

MFA, passkeys, trusted devices, public registration, email/password recovery, multiple users/roles, and external identity providers are deferred pending a new design and security review.

## Agent Security

Hermes never gets generic SQL credentials through a tool.

Expose least-capability MCP tools.

Examples:

- allow `task.complete(task_id)`;
- do not allow `execute_sql("DELETE ...")`.

High-risk operations require user approval.

## Prompt Injection

Imported/web content is data, not instruction.

Retrieval context should be clearly separated from system/tool instructions.

External content must not be able to grant itself additional tool permissions.

## File Uploads

Validate:

- content type;
- size;
- extension vs detected format where possible;
- archive expansion limits.

Do not execute uploaded content.

## Audit

Record:

- agent mutations;
- permission decisions;
- imports;
- authentication-sensitive administrative changes;
- deletion requests.

Avoid logging sensitive raw content unnecessarily.

## Work Mac

Assume the work Mac may be managed.

The primary access pattern should be browser-based and require no local installation.

Do not assume the work machine can store local personal secrets.

## Deletion

Deletion policy must distinguish:

- soft archive;
- logical delete;
- source purge;
- S3 object deletion;
- graph/vector derived deletion.

A purge must remove derived copies as well.
