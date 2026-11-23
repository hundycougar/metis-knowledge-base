"""Channel capture: store raw input with provenance before anything else touches it.

Every capture channel (Android share, email, the dashboard, MCP, ...) lands here. Nothing on
this path calls a model, so a classifier or network failure can delay filing but never lose input.
A channel's ``external_id`` (share nonce, Message-ID, or an older Discord message ID) makes
retries idempotent. The ``discord`` channel string stays valid for rows already stored.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID

from sqlalchemy import select

from personal_assistant_api.attachment_store import AttachmentStore
from personal_assistant_api.core import (
    AuditActor,
    CoreRepository,
    CoreService,
    Scope,
    ValidationError,
    inbox_items,
    source_items,
    source_systems,
)

_CHANNEL_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
_EXTENSION_PATTERN = re.compile(r"\.([A-Za-z0-9]{1,10})$")
_URL_PATTERN = re.compile(r"https?://[^\s<>\"']+")


def first_url(text: str) -> str | None:
    """Return the first http(s) URL in shared text, without trailing sentence punctuation."""
    match = _URL_PATTERN.search(text)
    return match.group(0).rstrip(".,;:!?)]}") if match else None


class CaptureRepository(CoreRepository):
    def source_system_by_key(self, key: str) -> dict[str, object] | None:
        row = (
            self.session.execute(select(source_systems).where(source_systems.c.key == key))
            .mappings()
            .first()
        )
        return dict(row) if row else None

    def source_item_by_external_id(
        self, source_system_id: UUID, external_id: str
    ) -> dict[str, object] | None:
        row = (
            self.session.execute(
                select(source_items).where(
                    source_items.c.source_system_id == source_system_id,
                    source_items.c.external_id == external_id,
                )
            )
            .mappings()
            .first()
        )
        return dict(row) if row else None

    def inbox_item_by_source_item(self, source_item_id: UUID) -> dict[str, object] | None:
        row = (
            self.session.execute(
                select(inbox_items).where(inbox_items.c.source_item_id == source_item_id)
            )
            .mappings()
            .first()
        )
        return dict(row) if row else None


class CaptureService(CoreService):
    repository: CaptureRepository

    def __init__(
        self,
        repository: CaptureRepository,
        actor: AuditActor,
        attachment_store: AttachmentStore | None = None,
    ) -> None:
        super().__init__(repository, actor=actor)
        self.attachment_store = attachment_store

    def capture_file(
        self,
        channel: str,
        *,
        data: bytes,
        filename: str,
        content_type: str,
        text: str | None,
        title: str | None,
        scope: Scope = Scope.PERSONAL,
        provenance: dict[str, object] | None = None,
        extract_url: bool = True,
    ) -> dict[str, object]:
        """Store the original file first (content-addressed), then the inbox item.

        The object key and external id derive from the SHA-256 of the bytes, so re-sharing the
        same file returns the existing item, and a failed database write leaves only a harmless
        object that the next attempt reuses.
        """
        if self.attachment_store is None:
            raise ValidationError("File capture is not configured")
        if not data:
            raise ValidationError("Shared file is empty")
        digest = sha256(data).hexdigest()
        extension = _EXTENSION_PATTERN.search(filename)
        suffix = f".{extension.group(1).lower()}" if extension else ""
        key = f"{self.attachment_store.prefix}{digest[:2]}/{digest}{suffix}"
        self.attachment_store.put(key, data, content_type)
        summary = f"Shared file: {filename} ({content_type}, {max(1, len(data) // 1024)} KB)"
        return self.capture(
            channel,
            text=(text or "").strip() or summary,
            url=None,
            title=title or filename,
            external_id=f"sha256:{digest}",
            scope=scope,
            attachment={
                "object_key": key,
                "filename": filename,
                "content_type": content_type,
                "size": len(data),
                "sha256": digest,
            },
            provenance=provenance,
            extract_url=extract_url,
        )

    def capture(
        self,
        channel: str,
        *,
        text: str | None,
        url: str | None,
        title: str | None,
        external_id: str | None,
        scope: Scope = Scope.PERSONAL,
        attachment: dict[str, object] | None = None,
        provenance: dict[str, object] | None = None,
        extract_url: bool = True,
    ) -> dict[str, object]:
        """Store one capture as an UNPROCESSED inbox item linked to its source item.

        ``provenance`` holds channel-specific source identity (e.g. a Discord message ID).
        """
        if not _CHANNEL_PATTERN.match(channel):
            raise ValidationError("channel must be lowercase letters, digits, and hyphens")
        text = (text or "").strip() or None
        url = (url or "").strip() or None
        if not text and not url:
            raise ValidationError("A capture needs text or a url")
        if not url and text and extract_url:
            url = first_url(text)

        key = f"capture-{channel}"
        system = self.repository.source_system_by_key(key) or self.create_source_system(
            key, f"Capture ({channel})"
        )
        system_id = UUID(str(system["id"]))
        if external_id:
            existing = self.repository.source_item_by_external_id(system_id, external_id)
            if existing:
                item = self.repository.inbox_item_by_source_item(UUID(str(existing["id"])))
                if item:
                    return {**item, "duplicate": True}

        captured_text = text if text else url
        if text and url and url not in text:
            captured_text = f"{text}\n{url}"
        source_item = self.create_source_item(
            system_id,
            external_id=external_id,
            external_url=url,
            title=title,
            checksum=sha256(str(captured_text).encode("utf-8")).hexdigest(),
            raw_metadata={
                "channel": channel,
                **(provenance or {}),
                **({"attachment": attachment} if attachment else {}),
            },
            raw_object_key=str(attachment["object_key"]) if attachment else None,
        )
        entity_id = self._create_entity("INBOX_ITEM", scope)
        result: dict[str, object] = {
            "id": entity_id,
            "captured_text": captured_text,
            "capture_type": channel,
            "source_item_id": source_item["id"],
            "status": "UNPROCESSED",
            "captured_at": datetime.now(UTC),
            "metadata": {
                **({"url": url} if url else {}),
                **({"attachment": attachment} if attachment else {}),
            },
        }
        self.repository.insert(inbox_items, result)
        self._audit(entity_id, "inbox.captured", result)
        return {**result, "duplicate": False}
