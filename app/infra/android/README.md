# Android Share Target (HTTP Shortcuts)

Two shortcuts in the free **HTTP Shortcuts** app put "Metis" in the Android share sheet. Captures go
over Tailscale straight into the Metis inbox (no model, nothing lost). Tailscale must be connected
on the phone.

Endpoint: `https://personal-assistant-vps.tail8bf3d1.ts.net:8443/capture/v1/share`
(see `infra/docker/README.md`). Get the token on the VPS from `.env.production` (`CAPTURE_TOKEN`);
never paste it into chat or commit it.

## 1. Global variables (Variables screen, top-right menu)

| Name | Type | Settings |
|---|---|---|
| `metis_token` | Constant | Value = the capture token |
| `share_text` | Text input | Check **"Allow Receiving Value from Share Dialog"** |

## 2. Shortcut "Metis" — text and links

- **Basic Request Settings:** Method `POST`, URL = the endpoint above.
- **Request Headers:** `Authorization` = `Bearer {metis_token}` (insert the variable with the `{}` button).
- **Request Body / Parameters:** Request Body Type **"Parameters (x-www-form-urlencoded)"**:
  - `text` = `{share_text}`
  - `channel` = `android-share`
- **Response Handling:** On success → show a Toast, e.g. `Saved to Metis ✓`. On failure → show the
  error (so a failed capture is never silent).
- **Trigger & Execution Settings:** enable **"Direct Share target"**.

## 3. Shortcut "Metis file" — screenshots, photos, PDFs

- Same URL, method and `Authorization` header as above.
- **Request Body / Parameters:** Request Body Type **"Parameters (form-data)"**:
  - `file` → parameter type **"Single File"**
  - `channel` = `android-share`
- Same Response Handling; enable **"Direct Share target"**.

## Check

Share a web page to **Metis**, a text selection to **Metis**, and a screenshot to **Metis file**.
Each should show the success toast, and appear in the Metis inbox (dashboard or
`assistant.inbox` via Hermes). Sharing the same screenshot twice returns the existing item.
Responses: `201` new, `200` already captured, `401` token wrong, `413` file > 25 MB, `503` storage
not configured.
