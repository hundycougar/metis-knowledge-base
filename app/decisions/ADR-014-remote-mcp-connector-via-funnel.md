# ADR-014: Read-Only Remote MCP Connector for Claude via Tailscale Funnel

**Status:** Proposed (2026-10-31)
**Amends:** ADR-010 (adds a third MCP surface; ends "tailnet-only" for one narrow endpoint)

## Context

Claude (claude.ai, Desktop, mobile, Cowork) can use remote MCP servers as custom connectors, but it
reaches them from Anthropic's cloud (egress `160.79.104.0/21`), not from the tailnet, so nothing
behind `tailscale serve` is reachable. The owner wants Claude to search and read his Metis notes,
personal and WORK scope both (owner decision, 2026-10-31).

Claude's custom connectors authenticate with OAuth (dynamic client registration or a client
metadata document, PKCE S256, callback `https://claude.ai/api/mcp/auth_callback`) or not at all; a
fixed bearer header is a limited beta for some organizations only.

## Decision

1. A separate compose service, `mcp-remote` (profile `remote`), runs the existing MCP tool code
   (`mcp_server.build_server`) over streamable HTTP, `read_only=True` and further limited to
   `REMOTE_TOOL_NAMES`: `assistant.knowledge.context`, `.search`, `.get`, `.list`. Email, people,
   calendar, travel, memories, tasks and every write tool stay off this surface. The main API and
   the stdio server are unchanged.
2. It is bound to host loopback (`127.0.0.1:18100`) and published to the internet only by
   `tailscale funnel` on port 443, which carries nothing else. Port 8443 stays tailnet-only because
   Funnel is per port and would publish `/capture` with it.
3. Sign-in is OAuth served by the same process (the MCP SDK's authorization-server routes). The
   login page checks the Metis owner passphrase through `AuthenticationService.verify_owner`, so the
   existing throttle and attempt records apply and no browser session is created. Registration only
   accepts Claude's callback. Access tokens last 1 hour, refresh tokens 30 days and rotate on use;
   only SHA-256 hashes are stored (`mcp_oauth_tokens`, migration 0036).
4. Tool calls are audited under the server-owned actor `HERMES/metis-remote-mcp`.

## Consequences

- Positive: Claude can answer from Metis anywhere, with no new tool code and no change to the
  private surfaces.
- Negative: the first public listener since ADR-010. The Funnel hostname is public (certificate
  logs) and will be scanned; safety rests on the OAuth flow failing closed.
- Negative: Claude chats can also browse the web, which breaks the "never web + private data in
  one run" rule the agent runner follows. Read-only limits the damage, but text planted in a
  captured email or web clip could still steer Claude, including towards sending note content
  somewhere. Accepted by the owner; keep the tool set narrow.
- Negative: WORK-scope (client) documents leave the tailnet for Claude. Owner decision.
- Cost: hybrid search and `knowledge.context` call the rerank model on every query.
- `assistant.knowledge.get` records an "open" row, as it already does over stdio.
- Revocation: `UPDATE mcp_oauth_tokens SET revoked_at = now() WHERE revoked_at IS NULL`, or turn
  the endpoint off with `tailscale funnel --https=443 off`.
