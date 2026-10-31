"""Discord ``#capture`` channel → Metis inbox, with no model involved.

The capture worker polls the channel over Discord's REST API. Each message from an allowed
author (default: the server owner) is stored verbatim through ``CaptureService``: text with the
message ID as its idempotency key, and each attachment as a content-addressed file. After the
capture commits, the bot reacts ✅. Hermes is configured to ignore this channel entirely.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Protocol, cast
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from personal_assistant_api.capture_service import CaptureService
from personal_assistant_api.link_enrichment import assert_public_url

logger = logging.getLogger(__name__)

_API = "https://discord.com/api/v10"
_MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024
CHANNEL = "discord"


@dataclass(frozen=True)
class DiscordCaptureConfig:
    token: str
    channel_id: str
    author_ids: frozenset[str]


class DiscordApi(Protocol):
    def messages_after(self, channel_id: str, after: str | None) -> list[dict[str, object]]: ...

    def react(self, channel_id: str, message_id: str, emoji: str) -> None: ...

    def download(self, url: str) -> bytes: ...


class DiscordRestApi:
    def __init__(self, token: str) -> None:
        self._headers = {
            "Authorization": f"Bot {token}",
            "User-Agent": "DiscordBot (https://github.com/hundycougar/hostedhermes, 1.0)",
        }

    def _request(self, method: str, path: str) -> object:
        for _ in range(2):
            request = Request(f"{_API}{path}", headers=self._headers, method=method)
            try:
                with urlopen(request, timeout=20) as response:  # noqa: S310 - fixed API host
                    body = response.read()
                    return json.loads(body) if body else None
            except HTTPError as error:
                if error.code != 429:
                    raise
                retry_after = float(json.loads(error.read() or b"{}").get("retry_after", 1))
                time.sleep(min(retry_after, 10))
        raise RuntimeError("Discord rate limit persisted")

    def messages_after(self, channel_id: str, after: str | None) -> list[dict[str, object]]:
        query = urlencode({"limit": 50, **({"after": after} if after else {})})
        messages = cast(
            list[dict[str, object]],
            self._request("GET", f"/channels/{channel_id}/messages?{query}"),
        )
        return sorted(messages, key=lambda message: int(str(message["id"])))

    def react(self, channel_id: str, message_id: str, emoji: str) -> None:
        self._request(
            "PUT", f"/channels/{channel_id}/messages/{message_id}/reactions/{quote(emoji)}/@me"
        )

    def download(self, url: str) -> bytes:
        assert_public_url(url)
        with urlopen(Request(url, headers={"User-Agent": "Metis"}), timeout=60) as response:  # noqa: S310
            data = response.read(_MAX_ATTACHMENT_BYTES + 1)
        if len(data) > _MAX_ATTACHMENT_BYTES:
            raise ValueError("Attachment exceeds 25 MB")
        return data


def config_from_environment(environ: Mapping[str, str]) -> DiscordCaptureConfig | None:
    token = environ.get("DISCORD_BOT_TOKEN", "").strip()
    channel_id = environ.get("DISCORD_CAPTURE_CHANNEL_ID", "").strip()
    authors = frozenset(
        value.strip()
        for value in environ.get("DISCORD_CAPTURE_AUTHOR_IDS", "").split(",")
        if value.strip()
    )
    if not token or not channel_id or not authors:
        return None
    return DiscordCaptureConfig(token, channel_id, authors)


class DiscordCapturePoller:
    """Poll once per call; ``cursor`` is the newest message ID already handled."""

    def __init__(
        self,
        config: DiscordCaptureConfig,
        api: DiscordApi,
        run_in_session: Callable[[Callable[[CaptureService], object]], object],
        cursor: str | None = None,
    ) -> None:
        self.config = config
        self.api = api
        self.run_in_session = run_in_session
        self.cursor = cursor

    def poll(self) -> int:
        """Capture new messages; returns how many were stored. Stops at the first failure so the
        failed message is retried on the next poll (captures are idempotent)."""
        captured = 0
        for message in self.api.messages_after(self.config.channel_id, self.cursor):
            message_id = str(message["id"])
            author = cast(dict[str, object], message.get("author") or {})
            if str(author.get("id")) in self.config.author_ids and not author.get("bot"):
                try:
                    stored = self.run_in_session(lambda service, m=message: self._store(service, m))
                except Exception:
                    logger.exception("Discord capture failed for message %s", message_id)
                    return captured
                if stored:
                    captured += 1
                    try:
                        self.api.react(self.config.channel_id, message_id, "✅")
                    except Exception:
                        logger.warning("Could not react to Discord message %s", message_id)
            self.cursor = message_id
        return captured

    def _store(self, service: CaptureService, message: dict[str, object]) -> bool:
        message_id = str(message["id"])
        text = str(message.get("content") or "").strip() or None
        provenance = {
            "discord_message_id": message_id,
            "discord_channel_id": self.config.channel_id,
            "discord_timestamp": message.get("timestamp"),
        }
        attachments = cast(list[dict[str, object]], message.get("attachments") or [])
        if not attachments:
            if text:  # stickers/embeds-only messages carry nothing to capture
                service.capture(
                    CHANNEL,
                    text=text,
                    url=None,
                    title=None,
                    external_id=f"discord:{message_id}",
                    provenance=provenance,
                )
            return text is not None
        for attachment in attachments:  # the message text travels with each file
            service.capture_file(
                CHANNEL,
                data=self.api.download(str(attachment["url"])),
                filename=str(attachment.get("filename") or "discord-attachment"),
                content_type=str(attachment.get("content_type") or "application/octet-stream"),
                text=text,
                title=None,
                provenance=provenance,
            )
        return True
