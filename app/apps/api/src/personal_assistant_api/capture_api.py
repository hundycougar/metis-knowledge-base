"""Token-authenticated capture endpoint for devices and channel pollers.

Separate from the owner-session router on purpose: a capture token can only add inbox items,
never read anything. It is served on the tailnet only (see infra/docker/README.md).
"""

from __future__ import annotations

import hmac
import os
from collections.abc import Generator
from typing import Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy.orm import Session

from personal_assistant_api.attachment_store import attachment_store_from_environment
from personal_assistant_api.capture_service import CaptureRepository, CaptureService
from personal_assistant_api.core import AuditActor, NotFoundError, Scope, ValidationError
from personal_assistant_api.database import get_session
from personal_assistant_api.knowledge_service import KnowledgeRepository, KnowledgeService
from personal_assistant_api.nudges import FEEDBACK, NudgeRepository, NudgeService
from personal_assistant_api.nudges import verify as verify_nudge
from personal_assistant_api.proposal_push import action_secret, verify
from personal_assistant_api.system_alerts import record as record_system_alert
from personal_assistant_api.triage_service import TriageRepository, TriageService

_MINIMUM_TOKEN_LENGTH = 32
_MAXIMUM_FILE_BYTES = 150 * 1024 * 1024  # meeting recordings are large


def _require_token(variable: str, authorization: str | None) -> None:
    expected = os.environ.get(variable, "")
    if len(expected) < _MINIMUM_TOKEN_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Capture is not configured"
        )
    scheme, _, supplied = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(
        supplied.encode("utf-8"), expected.encode("utf-8")
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")


def require_capture_token(authorization: str | None = Header(default=None)) -> None:
    _require_token("CAPTURE_TOKEN", authorization)


router = APIRouter(prefix="/capture/v1", dependencies=[Depends(require_capture_token)])


class CaptureRequest(BaseModel):
    channel: str = Field(min_length=1, max_length=40)
    text: str | None = Field(default=None, max_length=20_000)
    url: str | None = Field(default=None, max_length=2_048, pattern=r"^https?://")
    title: str | None = Field(default=None, max_length=500)
    external_id: str | None = Field(default=None, min_length=1, max_length=200)
    scope: Scope = Scope.PERSONAL


def get_capture_service(session: Session = Depends(get_session)) -> Generator[CaptureService]:
    try:
        yield CaptureService(
            CaptureRepository(session),
            actor=AuditActor("CAPTURE", "capture-api"),
            attachment_store=attachment_store_from_environment(os.environ),
        )
        session.commit()
    except Exception:
        session.rollback()
        raise


def _store(
    service: CaptureService, response: Response, request: CaptureRequest
) -> dict[str, object]:
    try:
        item = service.capture(
            request.channel,
            text=request.text,
            url=request.url,
            title=request.title,
            external_id=request.external_id,
            scope=request.scope,
        )
    except ValidationError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    if item["duplicate"]:
        response.status_code = status.HTTP_200_OK
    return {"id": item["id"], "status": item["status"], "duplicate": item["duplicate"]}


@router.post("/items", status_code=status.HTTP_201_CREATED, tags=["capture"])
def capture_item(
    request: CaptureRequest,
    response: Response,
    service: CaptureService = Depends(get_capture_service),
) -> dict[str, object]:
    return _store(service, response, request)


@router.post("/share", status_code=status.HTTP_201_CREATED, tags=["capture"])
def capture_share(
    response: Response,
    text: str | None = Form(default=None),
    title: str | None = Form(default=None),
    channel: str = Form(default="android-share"),
    external_id: str | None = Form(default=None),
    file: UploadFile | None = File(default=None),
    service: CaptureService = Depends(get_capture_service),
) -> dict[str, object]:
    """Form variant for share-sheet apps (they escape form fields but not JSON bodies).

    Text and links arrive as form fields; screenshots and documents as a multipart ``file``.
    """
    if file is not None:
        return _store_file(service, response, file, channel=channel, text=text, title=title)
    try:
        request = CaptureRequest(
            channel=channel, text=text, title=title or None, external_id=external_id or None
        )
    except PydanticValidationError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid share"
        ) from error
    return _store(service, response, request)


def _store_file(
    service: CaptureService,
    response: Response,
    file: UploadFile,
    *,
    channel: str,
    text: str | None,
    title: str | None,
) -> dict[str, object]:
    if service.attachment_store is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="File capture is not configured"
        )
    data = file.file.read(_MAXIMUM_FILE_BYTES + 1)
    if len(data) > _MAXIMUM_FILE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail="File exceeds 150 MB"
        )
    try:
        item = service.capture_file(
            channel,
            data=data,
            filename=(file.filename or "shared-file")[:200],
            content_type=file.content_type or "application/octet-stream",
            text=text,
            title=title or None,
        )
    except ValidationError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    if item["duplicate"]:
        response.status_code = status.HTTP_200_OK
    return {"id": item["id"], "status": item["status"], "duplicate": item["duplicate"]}


# Phone push buttons (see proposal_push.py). Authorized by a per-decision signature, not the
# capture token, and deliberately outside ``router`` so the capture token is never needed here.
decide_router = APIRouter(prefix="/capture/decide")
_PHONE_ACTOR = AuditActor("USER", "phone-push")


def get_triage_service(session: Session = Depends(get_session)) -> Generator[TriageService]:
    try:
        yield TriageService(
            TriageRepository(session),
            actor=_PHONE_ACTOR,
            knowledge=KnowledgeService(KnowledgeRepository(session), actor=_PHONE_ACTOR),
        )
        session.commit()
    except Exception:
        session.rollback()
        raise


@decide_router.post("/{proposal_id}/{decision}", tags=["capture"])
def decide_proposal(
    proposal_id: UUID,
    decision: Literal["approve", "reject"],
    exp: int,
    sig: str,
    service: TriageService = Depends(get_triage_service),
) -> dict[str, object]:
    secret = action_secret(os.environ)
    if secret is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Phone decisions are off"
        )
    if not verify(secret, proposal_id, decision, exp, sig):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or expired link")
    try:
        if decision == "approve":
            return service.approve(proposal_id, {})
        return service.reject(proposal_id, "Rejected from phone")
    except NotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except ValidationError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error


nudge_router = APIRouter(prefix="/capture/nudge")
_NUDGE_LABELS = {"useful": "👍 Useful", "not_useful": "👎 Not useful", "mute": "🔕 Mute this kind"}


def _nudge_service(session: Session = Depends(get_session)) -> Generator[NudgeService]:
    try:
        yield NudgeService(NudgeRepository(session))
        session.commit()
    except Exception:
        session.rollback()
        raise


def _check_nudge_link(nudge_id: UUID, exp: int, sig: str) -> None:
    import time

    secret = action_secret(os.environ)
    if secret is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Feedback is off"
        )
    if not verify_nudge(secret, nudge_id, exp, sig, time.time()):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or expired link")


def _page(title: str, inner: str) -> HTMLResponse:
    from html import escape

    return HTMLResponse(
        "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
        f"<title>Metis</title><body style='font-family:system-ui;max-width:32rem;margin:2rem auto;"
        f"padding:0 1rem'><h3>{escape(title)}</h3>{inner}</body>"
    )


@nudge_router.get("/{nudge_id}", tags=["capture"], response_class=HTMLResponse)
def nudge_feedback_page(
    nudge_id: UUID, exp: int, sig: str, service: NudgeService = Depends(_nudge_service)
) -> HTMLResponse:
    """The page a Discord "rate" link opens: three buttons that POST back with the same link."""
    from html import escape

    _check_nudge_link(nudge_id, exp, sig)
    nudge = service.repository.get(nudge_id)
    if nudge is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Nudge not found")
    buttons = "".join(
        f"<form method=post action='/capture/nudge/{nudge_id}/{action}?exp={exp}&sig={sig}'"
        f" style='display:inline'><button style='font-size:1.1rem;margin:.3rem'>{label}"
        "</button></form>"
        for action, label in _NUDGE_LABELS.items()
    )
    current = f"<p>Current: {escape(str(nudge['feedback']))}</p>" if nudge["feedback"] else ""
    return _page(
        str(nudge["title"]), f"<p>{escape(str(nudge['body'] or ''))}</p>{current}{buttons}"
    )


@nudge_router.post("/{nudge_id}/{action}", tags=["capture"], response_class=HTMLResponse)
def nudge_feedback(
    nudge_id: UUID,
    action: Literal["useful", "not_useful", "mute"],
    exp: int,
    sig: str,
    service: NudgeService = Depends(_nudge_service),
) -> HTMLResponse:
    _check_nudge_link(nudge_id, exp, sig)
    try:
        result = service.feedback(nudge_id, action, _PHONE_ACTOR)
    except NotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except ValidationError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    note = f"No more “{result['feature']}” nudges." if action == "mute" else "Thanks."
    return _page(f"Recorded: {FEEDBACK[action].replace('_', ' ').lower()}", f"<p>{note}</p>")


def require_alert_token(authorization: str | None = Header(default=None)) -> None:
    """Its own token: the Beszel hub stores it, and it can only raise alerts."""
    _require_token("ALERT_TOKEN", authorization)


alert_router = APIRouter(prefix="/capture/alert", dependencies=[Depends(require_alert_token)])


class AlertRequest(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    message: str = Field(default="", max_length=20_000)


def get_alert_nudges(session: Session = Depends(get_session)) -> Generator[NudgeService]:
    try:
        yield NudgeService.from_environment(session, os.environ)
        session.commit()
    except Exception:
        session.rollback()
        raise


@alert_router.post("", status_code=status.HTTP_201_CREATED, tags=["capture"])
def system_alert(
    request: AlertRequest, service: NudgeService = Depends(get_alert_nudges)
) -> dict[str, object]:
    """A Beszel alert (Shoutrrr generic, ``template=json``) becomes a system-alert nudge."""
    return record_system_alert(service, request.title, request.message)
