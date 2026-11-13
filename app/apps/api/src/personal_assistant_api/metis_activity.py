"""Activity tab routes for the standalone Metis UI (workouts, steps, sleep, weight).

Mounted under ``/api/plugins/personal-assistant`` beside the plugin API, so the session
middleware and origin check guard every route. Uses ``ExerciseService`` directly (the same
service the ``assistant.exercise.*`` MCP tools use); every write is audited as USER/metis-ui.

``GET/PUT /activity/daily`` read and set the manual steps/weight entry for a date (manual wins
over imported for that day; Samsung imports never overwrite it).

``POST /activity/upload`` takes a Samsung Health export zip, keeps a copy in the Samsung import
folder (``ACTIVITY_IMPORT_DIR``, default ``/imports/samsung``) and imports it at once. Importing
is idempotent: the same file is skipped, and rows match on Samsung's own ids.
"""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Body, File, Form, HTTPException, Request, UploadFile

from personal_assistant_api.core import AuditActor, NotFoundError, ValidationError
from personal_assistant_api.database import session_factory
from personal_assistant_api.exercise_service import ExerciseService, import_dir
from personal_assistant_api.samsung_import import MAX_ZIP_BYTES

router = APIRouter()
logger = logging.getLogger(__name__)
_ACTOR = AuditActor("USER", "metis-ui")
_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def _run(action, *, write: bool = False) -> Any:
    session = session_factory()()
    try:
        result = action(ExerciseService(session, _ACTOR))
        if write:
            session.commit()
        else:
            session.rollback()
        return result
    except ValidationError as error:
        session.rollback()
        raise HTTPException(422, str(error)) from error
    except NotFoundError as error:
        session.rollback()
        raise HTTPException(404, str(error)) from error
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _day(value: str | None, name: str) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise HTTPException(400, f"{name} must be YYYY-MM-DD") from error


def _id(value: str) -> UUID:
    try:
        return UUID(value)
    except ValueError:
        raise HTTPException(400, "id must be a UUID") from None


@router.get("/activity/summary")
def activity_summary(date: str | None = None) -> dict[str, Any]:
    day = _day(date, "date")
    return _run(lambda service: service.summary(day))


@router.get("/activity/list")
def activity_list(start: str | None = None, end: str | None = None) -> dict[str, Any]:
    last = _day(end, "end") or datetime.now(ZoneInfo("America/Chicago")).date()
    first = _day(start, "start") or last - timedelta(days=30)
    return _run(lambda service: service.list(first, last))


_FIELDS = {"activity_type", "activity_date", "reps", "sets", "duration_s", "distance_m",
           "calories", "notes"}


@router.post("/activity/log")
def activity_log(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    text_line = str(payload.get("text") or "").strip() or None
    values = {key: payload[key] for key in _FIELDS if payload.get(key) not in (None, "")}
    if text_line is None and not values:
        raise HTTPException(400, "say what you did, e.g. '11 push-ups'")
    return _run(lambda service: service.log(text_line, **values), write=True)


@router.patch("/activity/{activity_id}")
def activity_update(activity_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    identifier = _id(activity_id)
    return _run(lambda service: service.update(identifier, payload), write=True)


@router.delete("/activity/{activity_id}")
def activity_delete(activity_id: str) -> dict[str, Any]:
    identifier = _id(activity_id)
    return _run(lambda service: service.delete(identifier), write=True)


@router.put("/activity/goal")
def activity_goal(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    return _run(lambda service: service.set_steps_goal(payload.get("steps_goal")), write=True)


@router.get("/activity/daily")
def activity_daily(date: str | None = None) -> dict[str, Any]:
    day = _day(date, "date")
    return _run(lambda service: service.daily(day))


@router.put("/activity/daily")
def activity_set_daily(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Manual steps/weight for a day: keys present are set (null or "" clears the manual
    value), keys absent are left alone. Weight in lb (weight_lb) or kg (weight_kg)."""
    day = _day(str(payload.get("date") or "") or None, "date")
    values = {key: (None if payload[key] in (None, "") else payload[key])
              for key in ("steps", "weight_lb", "weight_kg") if key in payload}
    return _run(lambda service: service.set_daily(day, **values), write=True)


@router.get("/activity/imports")
def activity_imports() -> dict[str, Any]:
    return {"imports": _run(lambda service: service.imports(10)), "folder": str(import_dir())}


@router.post("/activity/upload")
def activity_upload(
    request: Request, file: UploadFile = File(...), force: str = Form("")
) -> dict[str, Any]:
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_ZIP_BYTES + 1024 * 1024:
        raise HTTPException(413, "File exceeds 300 MB")
    data = file.file.read(MAX_ZIP_BYTES + 1)
    if len(data) > MAX_ZIP_BYTES:
        raise HTTPException(413, "File exceeds 300 MB")
    if not data:
        raise HTTPException(400, "The file is empty")
    if not data.startswith(b"PK"):
        raise HTTPException(422, "That is not a zip file; upload the Samsung Health export .zip")
    original = file.filename or "samsung-health.zip"
    digest = hashlib.sha256(data).hexdigest()
    stem = _SAFE.sub("-", original.rsplit("/", 1)[-1].removesuffix(".zip"))[:60].strip("-.")
    name = f"{datetime.now(ZoneInfo('America/Chicago')):%Y%m%d-%H%M%S}-{stem or 'samsung'}-{digest[:10]}.zip"
    saved: str | None = None
    folder = import_dir()
    try:
        existing = sorted(folder.glob(f"*-{digest[:10]}.zip"))
        if existing:
            saved = existing[0].name
        else:
            folder.mkdir(parents=True, exist_ok=True)
            temporary = folder / f".{name}.part"
            temporary.write_bytes(data)
            temporary.replace(folder / name)
            saved = name
    except OSError as error:  # import anyway; the copy is a convenience
        logger.warning("could not keep a copy of the Samsung export in %s: %s", folder, error)
    result = _run(
        lambda service: service.import_samsung(data, original, force=force in ("1", "true")),
        write=True,
    )
    return {**result, "saved_as": saved, "folder": str(folder)}
