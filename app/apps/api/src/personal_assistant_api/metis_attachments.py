"""File uploads for the standalone Metis UI.

Two features, both on the capture attachment store (S3, ``CAPTURE_S3_*``) and behind the UI's
session middleware (these routes are mounted under ``/api/plugins/personal-assistant`` like the
rest of the plugin API, so every request already carries a valid session and passed the origin
check before it gets here):

- ``POST /inbox/upload``: a file into the inbox, exactly the path the Android share sheet takes
  (``CaptureService.capture_file`` -> content-addressed S3 object + UNPROCESSED inbox item), on
  channel ``web-upload``. ``GET /inbox/{id}/file`` streams it back.
- Knowledge-document attachments (table ``knowledge_document_attachments``, migration 0033):
  list, upload, download/preview, and a soft delete. Objects are content-addressed and can be
  shared with inbox items or other attachments, so nothing here ever deletes an S3 object.
"""

from __future__ import annotations

import os
import re
from datetime import UTC, datetime
from hashlib import sha256
from urllib.parse import quote
from uuid import UUID, uuid4

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Text, select
from sqlalchemy.sql.schema import Table

from personal_assistant_api.attachment_store import attachment_store_from_environment
from personal_assistant_api.capture_service import CaptureRepository, CaptureService
from personal_assistant_api.core import (
    UUID_TYPE,
    AuditActor,
    ValidationError,
    entities,
    inbox_items,
    metadata,
)
from personal_assistant_api.database import session_factory
from personal_assistant_api.knowledge_service import (
    KnowledgeRepository,
    KnowledgeService,
    knowledge_documents,
)

router = APIRouter()

MAX_FILE_BYTES = 150 * 1024 * 1024  # same cap as POST /capture/v1/share
_PREVIEW_BYTES = 64 * 1024
_ACTOR = AuditActor("USER", "metis-ui")
_EXTENSION = re.compile(r"\.([A-Za-z0-9]{1,10})$")
# Shown inline in the page. SVG is deliberately absent (it can carry script).
_INLINE_IMAGES = {"image/png", "image/jpeg", "image/gif", "image/webp"}
_TEXT_EXTENSIONS = {"txt", "csv", "tsv", "log", "md", "json", "sql", "py", "yaml", "yml", "xml"}

knowledge_document_attachments = Table(
    "knowledge_document_attachments",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("document_id", UUID_TYPE, ForeignKey("knowledge_documents.id"), nullable=False),
    Column("object_key", Text, nullable=False),
    Column("filename", Text, nullable=False),
    Column("content_type", Text, nullable=False),
    Column("size_bytes", BigInteger, nullable=False),
    Column("sha256", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("created_by", Text),
    Column("deleted_at", DateTime(timezone=True)),
    extend_existing=True,
)


_STORE_CACHE: list = []


def _store():
    if not _STORE_CACHE:
        _STORE_CACHE.append(attachment_store_from_environment(os.environ))
    store = _STORE_CACHE[0]
    if store is None:
        raise HTTPException(503, "File storage is not configured (CAPTURE_S3_BUCKET)")
    return store


def _uuid(value: str, name: str) -> UUID:
    try:
        return UUID(value)
    except (ValueError, TypeError):
        raise HTTPException(400, f"{name} must be a UUID") from None


def _clean_filename(name: str | None, fallback: str) -> str:
    name = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(ch for ch in name if ch.isprintable() and ch not in '"\r\n').strip()
    return (name or fallback)[:200]


def _content_type(upload: UploadFile, filename: str) -> str:
    value = (upload.content_type or "").split(";")[0].strip().lower()
    if value and value != "application/octet-stream":
        return value[:120]
    match = _EXTENSION.search(filename)
    ext = match.group(1).lower() if match else ""
    return {
        "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif",
        "webp": "image/webp", "pdf": "application/pdf", "csv": "text/csv",
        "txt": "text/plain", "md": "text/markdown", "json": "application/json",
        "sql": "text/plain", "log": "text/plain", "tsv": "text/tab-separated-values",
    }.get(ext, "application/octet-stream")


def _read_upload(request: Request, upload: UploadFile) -> bytes:
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_FILE_BYTES + 1024 * 1024:
        raise HTTPException(413, "File exceeds 150 MB")
    data = upload.file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, "File exceeds 150 MB")
    if not data:
        raise HTTPException(400, "The file is empty")
    return data


def _is_text(content_type: str, filename: str) -> bool:
    if content_type.startswith("text/") or content_type in {"application/json", "application/sql"}:
        return True
    match = _EXTENSION.search(filename)
    return bool(match and match.group(1).lower() in _TEXT_EXTENSIONS)


def _kind(content_type: str, filename: str) -> str:
    if content_type in _INLINE_IMAGES:
        return "image"
    if _is_text(content_type, filename):
        return "text"
    if content_type == "application/pdf":
        return "pdf"
    return "file"


def _disposition(kind: str, filename: str, inline: bool) -> str:
    mode = "inline" if inline else "attachment"
    ascii_name = filename.encode("ascii", "replace").decode("ascii").replace("?", "_")
    return f'{mode}; filename="{ascii_name}"; filename*=UTF-8\'\'{quote(filename)}'


def _stream(store, key: str, content_type: str, disposition: str) -> Response:
    """Stream the object from S3 (never buffered whole); 404 when the object is gone."""
    client = getattr(store, "_client", None)
    headers = {
        "Content-Disposition": disposition,
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    }
    if not content_type.startswith("application/pdf"):
        # An opened file can never run script in the Metis origin. (Chrome's PDF viewer refuses
        # sandboxed documents, so PDFs go without it; they are not HTML either way.)
        headers["Content-Security-Policy"] = (
            "sandbox; default-src 'none'; img-src 'self'; style-src 'unsafe-inline'"
        )
    if client is None:  # a store without a client (tests): fall back to the whole object
        return Response(store.get(key), media_type=content_type, headers=headers)
    try:
        obj = client.get_object(Bucket=store.bucket, Key=key)
    except Exception as error:  # botocore NoSuchKey / access errors
        raise HTTPException(404, "The stored file could not be read") from error
    body = obj["Body"]
    if obj.get("ContentLength") is not None:
        headers["Content-Length"] = str(obj["ContentLength"])
    return StreamingResponse(body.iter_chunks(1024 * 1024), media_type=content_type, headers=headers)


def _served_type(kind: str, content_type: str, inline: bool) -> str:
    if not inline:
        return content_type if kind != "text" else "text/plain; charset=utf-8"
    if kind == "image" or kind == "pdf":
        return content_type
    if kind == "text":
        return "text/plain; charset=utf-8"
    return "application/octet-stream"


# ------------------------------------------------------------------ inbox upload


@router.post("/inbox/upload", status_code=201)
def inbox_upload(
    request: Request,
    file: UploadFile = File(...),
    text: str | None = Form(default=None),
) -> dict[str, object]:
    """One file into the inbox, the same way the Android share sheet files it."""
    store = _store()
    filename = _clean_filename(file.filename, "uploaded-file")
    data = _read_upload(request, file)
    session = session_factory()()
    try:
        service = CaptureService(CaptureRepository(session), actor=_ACTOR, attachment_store=store)
        item = service.capture_file(
            "web-upload",
            data=data,
            filename=filename,
            content_type=_content_type(file, filename),
            text=(text or "").strip() or None,
            title=None,
        )
        session.commit()
    except ValidationError as error:
        session.rollback()
        raise HTTPException(422, str(error)) from error
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
    return {
        "id": str(item["id"]),
        "status": item["status"],
        "duplicate": bool(item["duplicate"]),
        "filename": filename,
        "size": len(data),
    }


@router.get("/inbox/{item_id}/file")
def inbox_file(item_id: str, inline: int = 0) -> Response:
    identifier = _uuid(item_id, "item_id")
    session = session_factory()()
    try:
        row = session.execute(
            select(inbox_items.c.metadata).where(inbox_items.c.id == identifier)
        ).first()
    finally:
        session.close()
    attachment = (row[0] or {}).get("attachment") if row else None
    if not attachment or not attachment.get("object_key"):
        raise HTTPException(404, "This inbox item has no file")
    filename = _clean_filename(str(attachment.get("filename") or ""), "file")
    content_type = str(attachment.get("content_type") or "application/octet-stream")
    kind = _kind(content_type, filename)
    show_inline = bool(inline) and kind in {"image", "text", "pdf"}
    return _stream(
        _store(),
        str(attachment["object_key"]),
        _served_type(kind, content_type, show_inline),
        _disposition(kind, filename, show_inline),
    )


# ------------------------------------------------------- knowledge attachments


def _live_document(session, document_id: UUID) -> None:
    row = session.execute(
        select(entities.c.archived_at)
        .select_from(knowledge_documents.join(entities, entities.c.id == knowledge_documents.c.id))
        .where(knowledge_documents.c.id == document_id)
    ).first()
    if row is None or row[0] is not None:
        raise HTTPException(404, "knowledge document not found")


def _public(row: dict, document_id: UUID) -> dict[str, object]:
    base = f"/api/plugins/personal-assistant/note/{document_id}/attachments/{row['id']}"
    kind = _kind(str(row["content_type"]), str(row["filename"]))
    return {
        "id": str(row["id"]),
        "filename": row["filename"],
        "content_type": row["content_type"],
        "size": int(row["size_bytes"]),
        "sha256": row["sha256"],
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "kind": kind,
        "url": base,
        "inline_url": base + "?inline=1" if kind in {"image", "text", "pdf"} else None,
        "preview_url": base + "/preview" if kind == "text" else None,
    }


def _attachment(session, document_id: UUID, attachment_id: UUID) -> dict:
    t = knowledge_document_attachments
    row = session.execute(
        select(t).where(t.c.id == attachment_id, t.c.document_id == document_id,
                        t.c.deleted_at.is_(None))
    ).mappings().first()
    if row is None:
        raise HTTPException(404, "attachment not found")
    return dict(row)


@router.get("/note/{document_id}/attachments")
def list_attachments(document_id: str) -> dict[str, object]:
    identifier = _uuid(document_id, "document_id")
    t = knowledge_document_attachments
    session = session_factory()()
    try:
        _live_document(session, identifier)
        rows = session.execute(
            select(t).where(t.c.document_id == identifier, t.c.deleted_at.is_(None))
            .order_by(t.c.created_at)
        ).mappings().all()
    finally:
        session.close()
    return {"attachments": [_public(dict(r), identifier) for r in rows]}


@router.post("/note/{document_id}/attachments", status_code=201)
def add_attachment(request: Request, document_id: str, file: UploadFile = File(...)) -> dict[str, object]:
    identifier = _uuid(document_id, "document_id")
    store = _store()
    filename = _clean_filename(file.filename, "attachment")
    data = _read_upload(request, file)
    content_type = _content_type(file, filename)
    digest = sha256(data).hexdigest()
    match = _EXTENSION.search(filename)
    suffix = f".{match.group(1).lower()}" if match else ""
    key = f"{store.prefix}{digest[:2]}/{digest}{suffix}"
    session = session_factory()()
    try:
        _live_document(session, identifier)
        # Upload first: a failed database write then leaves only an orphan object that the next
        # attempt reuses (same content-addressed key), never a row without its bytes.
        store.put(key, data, content_type)
        row = {
            "id": uuid4(),
            "document_id": identifier,
            "object_key": key,
            "filename": filename,
            "content_type": content_type,
            "size_bytes": len(data),
            "sha256": digest,
            "created_at": datetime.now(UTC),
            "created_by": f"{_ACTOR.actor_type}:{_ACTOR.actor_id}",
            "deleted_at": None,
        }
        session.execute(knowledge_document_attachments.insert().values(**row))
        KnowledgeService(KnowledgeRepository(session), actor=_ACTOR)._audit(
            identifier,
            "knowledge_document.attachment_added",
            {k: v for k, v in row.items() if k != "deleted_at"},
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
    return {"attachment": _public(row, identifier)}


@router.get("/note/{document_id}/attachments/{attachment_id}")
def get_attachment(document_id: str, attachment_id: str, inline: int = 0) -> Response:
    identifier = _uuid(document_id, "document_id")
    session = session_factory()()
    try:
        _live_document(session, identifier)
        row = _attachment(session, identifier, _uuid(attachment_id, "attachment_id"))
    finally:
        session.close()
    kind = _kind(row["content_type"], row["filename"])
    show_inline = bool(inline) and kind in {"image", "text", "pdf"}
    return _stream(
        _store(),
        row["object_key"],
        _served_type(kind, row["content_type"], show_inline),
        _disposition(kind, row["filename"], show_inline),
    )


@router.get("/note/{document_id}/attachments/{attachment_id}/preview")
def preview_attachment(document_id: str, attachment_id: str) -> dict[str, object]:
    """The first 64 KB of a text/CSV attachment, decoded, for the inline preview."""
    identifier = _uuid(document_id, "document_id")
    session = session_factory()()
    try:
        _live_document(session, identifier)
        row = _attachment(session, identifier, _uuid(attachment_id, "attachment_id"))
    finally:
        session.close()
    if _kind(row["content_type"], row["filename"]) != "text":
        raise HTTPException(400, "Only text and CSV attachments have a preview")
    store = _store()
    client = getattr(store, "_client", None)
    try:
        if client is not None:
            data = client.get_object(
                Bucket=store.bucket, Key=row["object_key"], Range=f"bytes=0-{_PREVIEW_BYTES - 1}"
            )["Body"].read()
        else:
            data = store.get(row["object_key"])[:_PREVIEW_BYTES]
    except Exception as error:
        raise HTTPException(404, "The stored file could not be read") from error
    return {
        "text": data.decode("utf-8", errors="replace"),
        "truncated": int(row["size_bytes"]) > len(data),
    }


@router.delete("/note/{document_id}/attachments/{attachment_id}")
def delete_attachment(document_id: str, attachment_id: str) -> dict[str, object]:
    """Soft delete: the row keeps everything and gets ``deleted_at``; the S3 object stays."""
    identifier = _uuid(document_id, "document_id")
    attachment = _uuid(attachment_id, "attachment_id")
    session = session_factory()()
    try:
        _live_document(session, identifier)
        row = _attachment(session, identifier, attachment)
        now = datetime.now(UTC)
        session.execute(
            knowledge_document_attachments.update()
            .where(knowledge_document_attachments.c.id == attachment)
            .values(deleted_at=now)
        )
        KnowledgeService(KnowledgeRepository(session), actor=_ACTOR)._audit(
            identifier,
            "knowledge_document.attachment_removed",
            {**row, "deleted_at": now},
            row,
            "removed from the Metis UI (soft delete; stored file kept)",
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
    return {"id": attachment_id, "deleted": True}
