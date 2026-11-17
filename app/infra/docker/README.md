# Docker Infrastructure

Local development topology is defined in the repository-root `compose.yaml`.

## Capture endpoint (tailnet only)

`POST /capture/v1/items` accepts captures from devices and channel pollers with a bearer token.
The token can only create inbox items; it cannot read anything. Nothing on this path calls a model.

```json
{"channel": "android-share", "text": "optional", "url": "https://…", "title": "optional",
 "external_id": "optional idempotency key", "scope": "PERSONAL"}
```

Share-sheet apps should use `POST /capture/v1/share` (form fields `text`, `title`, `channel`,
`external_id`, or a multipart `file` up to 25 MB). Files are stored first, content-addressed, at
`s3://$CAPTURE_S3_BUCKET/$CAPTURE_S3_PREFIX<sha256[:2]>/<sha256>.<ext>` (SSE-S3); re-sharing the
same bytes returns the existing item. File capture returns `503` until `CAPTURE_S3_BUCKET` is set.

Responses: `201` created, `200` replay of a known `external_id`, `401` bad token, `422` invalid,
`503` when `CAPTURE_TOKEN` (≥ 32 chars, in `.env.production`) is not configured.

Exposure: the production overlay binds the API to `127.0.0.1:18000` only, and Tailscale publishes
just the capture path to the tailnet:

```bash
tailscale serve --bg --https=8443 --set-path=/capture http://127.0.0.1:18000/capture
```

URL from tailnet devices: `https://personal-assistant-vps.tail8bf3d1.ts.net:8443/capture/v1/items`.
Never add a Caddy/public route for it.

Phone push buttons use `POST /capture/decide/{proposal_id}/{approve|reject}?exp=…&sig=…` on the
same tailnet path. It needs no capture token: `sig` is an HMAC with `PROPOSAL_ACTION_SECRET` over
the proposal, decision and expiry, so each link makes exactly one decision. Responses: `200`
applied, `403` bad/expired signature, `404` unknown, `409` already decided, `503` secret unset.

## Machine monitoring (Beszel)

Beszel 0.21.0 monitors the VPS and the owner's desktop: CPU, memory, disk, temperatures, network
and per-container stats, with history. The hub (`beszel`) and the VPS agent (`beszel-agent`) are
in the production overlay. The hub listens on `127.0.0.1:8090` and is published to the tailnet only:

```bash
tailscale serve --bg --https=9122 http://127.0.0.1:8090
```

UI: `https://personal-assistant-vps.tail8bf3d1.ts.net:9122`. The first visit creates the admin account.

Agents:

- **VPS:** the hub reaches it over the shared unix socket, so no port opens. Use **Add system** with
  host `/beszel_socket/beszel.sock`, copy the public key into `BESZEL_AGENT_KEY` in
  `.env.production`, then run `compose up -d beszel-agent`. Until the key is set, the agent exits
  and restarts.
- **Desktop (CachyOS):** install `beszel-agent-bin` from the AUR. Set `KEY`, `TOKEN` and
  `HUB_URL=https://personal-assistant-vps.tail8bf3d1.ts.net:9122` (the agent dials out over the
  tailnet) in `/etc/beszel-agent.conf`, then `systemctl enable --now beszel-agent`. Turn off the **status** alert for it, because it is normal for a
  desktop to be off.

Alerts: `POST /capture/alert` with `Authorization: Bearer $ALERT_TOKEN`. The body is
`{"title", "message"}`. Each alert becomes a `system-alert` nudge (`system_alerts.py`), so mute,
novelty, the budget and the delivery slots apply. Down and unhealthy alerts are urgent and push to
ntfy immediately. The token can only raise alerts and is not the capture token. Configure the
notification in Beszel (Settings → Notifications) as a Shoutrrr URL. The hub reaches the api
directly on the compose network:

```text
generic://api:8000/capture/alert?template=json&disabletls=yes&@Authorization=Bearer%20<ALERT_TOKEN>
```

Responses: `201` recorded, `401` bad token, `422` invalid, `503` when `ALERT_TOKEN` (≥ 32 chars) is unset.
The dashboard's **PlatformHealth** tab lists recent alerts and links to Beszel.

The host watchdog (`hermes/scripts/stack_healthcheck.py`, every 10 min) adds one more check of
its own. When the shared Python image was built before an `apps/api` commit that is more than an
hour old, it sends one `system-alert` nudge per commit.

A full VPS outage takes the hub down with it, so it cannot alert on that.
