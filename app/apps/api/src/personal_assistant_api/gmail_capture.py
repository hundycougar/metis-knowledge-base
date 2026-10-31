"""Gmail-label mailbox for email capture, via the Gmail API and an OAuth refresh token.

Mail forwarded to a plus address (e.g. hundycougar+metis@gmail.com) is read when it carries the
``Metis`` label (from a Gmail filter) or is addressed to that plus address (self-forwards skip
filters). Nothing else in the mailbox is read. After capture the label is
swapped for ``Metis/Captured`` (or ``Metis/Ignored`` for rejected senders), so nothing is
deleted and the owner can see exactly what Metis took. The token file is never written back.
"""

from __future__ import annotations

import base64
import json
import time
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from personal_assistant_api.email_capture import EmailCaptureConfig

_API = "https://gmail.googleapis.com/gmail/v1/users/me"
CAPTURED_LABEL = "Metis/Captured"
IGNORED_LABEL = "Metis/Ignored"


class GmailApi:
    def __init__(self, token_file: str) -> None:
        self._credentials = json.loads(Path(token_file).read_text())
        self.account = str(self._credentials.get("account") or "").lower()
        self._access_token = ""
        self._expires_at = 0.0

    def _token(self) -> str:
        if time.monotonic() < self._expires_at - 60:
            return self._access_token
        body = urlencode(
            {
                "grant_type": "refresh_token",
                "refresh_token": self._credentials["refresh_token"],
                "client_id": self._credentials["client_id"],
                "client_secret": self._credentials["client_secret"],
            }
        ).encode()
        token_uri = self._credentials.get("token_uri", "https://oauth2.googleapis.com/token")
        with urlopen(token_uri, body, timeout=20) as response:  # noqa: S310 - Google endpoint
            granted = json.loads(response.read())
        self._access_token = granted["access_token"]
        self._expires_at = time.monotonic() + float(granted.get("expires_in", 3600))
        return self._access_token

    def request(self, method: str, path: str, payload: object | None = None) -> dict:
        request = Request(
            f"{_API}{path}",
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={
                "Authorization": f"Bearer {self._token()}",
                "Content-Type": "application/json",
            },
            method=method,
        )
        with urlopen(request, timeout=30) as response:  # noqa: S310 - Google endpoint
            body = response.read()
        return json.loads(body) if body else {}

    def label_ids(self, *names: str) -> dict[str, str]:
        """Resolve label names to ids, creating any that are missing."""
        existing = {
            label["name"]: label["id"] for label in self.request("GET", "/labels")["labels"]
        }
        for name in names:
            if name not in existing:
                existing[name] = self.request("POST", "/labels", {"name": name})["id"]
        return {name: existing[name] for name in names}

    def send_raw(self, raw: bytes) -> None:
        self.request("POST", "/messages/send", {"raw": base64.urlsafe_b64encode(raw).decode()})


class GmailLabelMailbox:
    """Implements the email_capture Mailbox protocol over one Gmail label."""

    def __init__(self, api: GmailApi, label: str, capture_address: str | None = None) -> None:
        self.api = api
        self.label = label
        local, _, domain = api.account.partition("@")
        # Gmail filters do not run on mail you send yourself, so self-forwards to the plus
        # address never get the label; match the address directly as well.
        self.capture_address = capture_address or f"{local}+{label.lower()}@{domain}"
        self._labels: dict[str, str] = {}
        self._sent: set[str] = set()

    def __enter__(self) -> GmailLabelMailbox:
        self._labels = self.api.label_ids(self.label, CAPTURED_LABEL, IGNORED_LABEL)
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def unseen(self) -> list[tuple[bytes, bytes]]:
        query = quote(
            f"{{label:{self.label} to:{self.capture_address}}} "
            f'-label:"{CAPTURED_LABEL}" -label:"{IGNORED_LABEL}"'
        )
        listing = self.api.request("GET", f"/messages?q={query}&maxResults=20")
        items = []
        for entry in listing.get("messages", []):
            message = self.api.request("GET", f"/messages/{entry['id']}?format=raw")
            if "SENT" in message.get("labelIds", []):
                self._sent.add(entry["id"])
            items.append((entry["id"].encode(), base64.urlsafe_b64decode(message["raw"])))
        return items

    def owner_sent(self, uid: bytes) -> str | None:
        """Gmail's SENT label proves the account itself sent it (e.g. forwarding to +metis)."""
        return self.api.account if uid.decode() in self._sent else None

    def _relabel(self, uid: bytes, add: list[str], remove: list[str]) -> None:
        self.api.request(
            "POST",
            f"/messages/{uid.decode()}/modify",
            {"addLabelIds": add, "removeLabelIds": remove},
        )

    def mark_seen(self, uid: bytes) -> None:
        self._relabel(
            uid, [self._labels[CAPTURED_LABEL]], [self._labels[self.label], "UNREAD", "INBOX"]
        )

    def move_to_ignored(self, uid: bytes) -> None:
        self._relabel(uid, [self._labels[IGNORED_LABEL]], [self._labels[self.label], "INBOX"])


def gmail_config_from_environment(
    environ: Mapping[str, str],
) -> tuple[EmailCaptureConfig, str, str] | None:
    """Return (config, token file, label) when Gmail-label capture is configured."""
    token_file = environ.get("GMAIL_TOKEN_FILE", "").strip()
    senders = frozenset(
        value.strip().lower()
        for value in environ.get("EMAIL_CAPTURE_ALLOWED_SENDERS", "").split(",")
        if value.strip()
    )
    if not token_file or not Path(token_file).is_file() or not senders:
        return None
    label = environ.get("EMAIL_CAPTURE_GMAIL_LABEL", "Metis").strip() or "Metis"
    config = EmailCaptureConfig("gmail-api", "", "", senders, "mx.google.com")
    return config, token_file, label
