"""Attach an image to a knowledge document from MCP (``assistant.knowledge.attach``).

Same storage and table as the Metis UI's ``POST /note/{id}/attachments`` (ui/.../metis_attachments.py):
the bytes go to the capture attachment store (S3, ``CAPTURE_S3_*``) under the content-addressed key
``<prefix><sha[:2]>/<sha><ext>``, then one ``knowledge_document_attachments`` row (migration 0033)
and one ``knowledge_document.attachment_added`` audit event, so the UI lists and renders it exactly
like an upload. Differences, all on the safe side: images only (PNG/JPEG/GIF/WebP by magic bytes),
a 10 MB cap, and re-attaching the same bytes to the same document returns the existing row.
"""

from __future__ import annotations

import base64
import binascii
import os
import re
from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, Column, DateTime, MetaData, Text, select, text
from sqlalchemy.sql.schema import Table

from personal_assistant_api.attachment_store import attachment_store_from_environment
from personal_assistant_api.core import UUID_TYPE, ValidationError
from personal_assistant_api.knowledge_service import KnowledgeService

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
_MAX_BASE64_CHARS = 4 * ((MAX_ATTACHMENT_BYTES + 2) // 3) + 4096  # slack for line breaks
_EXTENSION = re.compile(r"\.([A-Za-z0-9]{1,10})$")
_TYPE_ALIASES = {"image/jpg": "image/jpeg", "image/pjpeg": "image/jpeg"}

# Own MetaData (not core.metadata): this module only reads/inserts rows of an existing table.
knowledge_document_attachments = Table(
    "knowledge_document_attachments",
    MetaData(),
    Column("id", UUID_TYPE, primary_key=True),
    Column("document_id", UUID_TYPE, nullable=False),
    Column("object_key", Text, nullable=False),
    Column("filename", Text, nullable=False),
    Column("content_type", Text, nullable=False),
    Column("size_bytes", BigInteger, nullable=False),
    Column("sha256", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("created_by", Text),
    Column("deleted_at", DateTime(timezone=True)),
)


def sniff_image_type(data: bytes) -> str | None:
    """Return the image MIME type from the file's magic bytes, or None if not an allowed image."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def clean_filename(name: str | None, fallback: str = "attachment") -> str:
    """The UI's filename rule: basename only, printable, no quotes/newlines, 200 chars."""
    name = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(ch for ch in name if ch.isprintable() and ch not in '"\r\n').strip()
    return (name or fallback)[:200]


def decode_image(content_base64: str, content_type: str | None) -> tuple[bytes, str]:
    if not isinstance(content_base64, str) or not content_base64.strip():
        raise ValidationError("content_base64 must not be blank")
    if len(content_base64) > _MAX_BASE64_CHARS:
        raise ValidationError(f"file exceeds {MAX_ATTACHMENT_BYTES // (1024 * 1024)} MB")
    compact = "".join(content_base64.split())
    try:
        data = base64.b64decode(compact, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ValidationError("content_base64 is not valid base64") from error
    if not data:
        raise ValidationError("the file is empty")
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise ValidationError(f"file exceeds {MAX_ATTACHMENT_BYTES // (1024 * 1024)} MB")
    detected = sniff_image_type(data)
    if detected is None:
        raise ValidationError("only PNG, JPEG, GIF and WebP images can be attached")
    if content_type:
        claimed = content_type.split(";")[0].strip().lower()
        claimed = _TYPE_ALIASES.get(claimed, claimed)
        if claimed != detected:
            raise ValidationError(
                f"content_type {claimed!r} does not match the file's bytes ({detected})"
            )
    return data, detected


class KnowledgeAttachmentService:
    def __init__(self, knowledge_service: KnowledgeService, store=None) -> None:
        self.knowledge_service = knowledge_service
        self._store = store

    def _attachment_store(self):
        if self._store is None:
            self._store = attachment_store_from_environment(os.environ)
        if self._store is None:
            raise ValidationError("File storage is not configured (CAPTURE_S3_BUCKET)")
        return self._store

    def attach(
        self, document_id: UUID, filename: str, content_base64: str, content_type: str | None
    ) -> dict[str, object]:
        if not isinstance(filename, str) or not filename.strip():
            raise ValidationError("filename must not be blank")
        data, detected = decode_image(content_base64, content_type)
        name = clean_filename(filename)
        session = self.knowledge_service.repository.session
        # Raises NotFoundError for a missing or archived document (same rule as the UI).
        self.knowledge_service.get_document(document_id)
        digest = sha256(data).hexdigest()
        if session.get_bind().dialect.name == "postgresql":
            # Serialize concurrent attaches of the same bytes to the same doc (dedupe race).
            session.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
                {"k": f"knowledge-attach:{document_id}:{digest}"},
            )
        table = knowledge_document_attachments
        existing = (
            session.execute(
                select(table)
                .where(
                    table.c.document_id == document_id,
                    table.c.sha256 == digest,
                    table.c.deleted_at.is_(None),
                )
                .order_by(table.c.created_at)
                .limit(1)
            )
            .mappings()
            .first()
        )
        if existing is not None:
            return _result(dict(existing), deduplicated=True)
        store = self._attachment_store()
        match = _EXTENSION.search(name)
        suffix = f".{match.group(1).lower()}" if match else ""
        key = f"{store.prefix}{digest[:2]}/{digest}{suffix}"
        # Upload first (as the UI does): a failed DB write leaves only an orphan object that the
        # next attempt reuses (same content-addressed key), never a row without its bytes.
        store.put(key, data, detected)
        client = getattr(store, "_client", None)
        if client is not None:
            head = client.head_object(Bucket=store.bucket, Key=key)
            if int(head.get("ContentLength", -1)) != len(data):
                raise ValidationError("stored object size does not match; nothing was recorded")
        actor = self.knowledge_service.actor
        row = {
            "id": uuid4(),
            "document_id": document_id,
            "object_key": key,
            "filename": name,
            "content_type": detected,
            "size_bytes": len(data),
            "sha256": digest,
            "created_at": datetime.now(UTC),
            "created_by": f"{actor.actor_type}:{actor.actor_id}",
            "deleted_at": None,
        }
        session.execute(table.insert().values(**row))
        self.knowledge_service._audit(
            document_id,
            "knowledge_document.attachment_added",
            {k: v for k, v in row.items() if k != "deleted_at"},
        )
        return _result(row, deduplicated=False)


def _result(row: dict, *, deduplicated: bool) -> dict[str, object]:
    return {
        "attachment_id": str(row["id"]),
        "document_id": str(row["document_id"]),
        "filename": row["filename"],
        "content_type": row["content_type"],
        "size_bytes": int(row["size_bytes"]),
        "sha256": row["sha256"],
        "deduplicated": deduplicated,
    }
