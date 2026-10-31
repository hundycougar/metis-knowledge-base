"""Loopback-only REST contract for host-side jobs: agent runner (claim / complete / fail),
calendar sync and travel sync.

The runner holds AGENT_RUNNER_TOKEN, which can only move agent jobs through their lifecycle.
Not published by tailscale serve (only /capture is), so it is reachable from the VPS alone.
"""

from __future__ import annotations

import hmac
import os
from collections.abc import Generator
from datetime import date, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from personal_assistant_api.agent_jobs import AgentJobRepository, AgentJobService
from personal_assistant_api.calendar_service import CalendarService
from personal_assistant_api.core import AuditActor, NotFoundError, ValidationError
from personal_assistant_api.database import get_session
from personal_assistant_api.travel_service import TravelService


def require_runner_token(authorization: str | None = Header(default=None)) -> None:
    expected = os.environ.get("AGENT_RUNNER_TOKEN", "")
    if len(expected) < 32:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Agent runner is not configured")
    scheme, _, supplied = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(supplied.encode(), expected.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")


router = APIRouter(prefix="/agent/v1", dependencies=[Depends(require_runner_token)])


def get_agent_service(session: Session = Depends(get_session)) -> Generator[AgentJobService]:
    try:
        yield AgentJobService(
            AgentJobRepository(session), actor=AuditActor("SYSTEM", "agent-runner")
        )
        session.commit()
    except Exception:
        session.rollback()
        raise


class CompleteRequest(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    markdown: str = Field(min_length=1, max_length=200_000)
    gmail_draft_id: str | None = Field(default=None, max_length=200)
    usage: dict[str, object] | None = None


class FailRequest(BaseModel):
    error: str = Field(min_length=1, max_length=2000)


@router.post("/claim", tags=["agent"])
def claim(
    response: Response, service: AgentJobService = Depends(get_agent_service)
) -> dict[str, object]:
    job = service.claim()
    if job is None:
        response.status_code = status.HTTP_204_NO_CONTENT
        return {}
    return {key: str(value) if isinstance(value, UUID) else value for key, value in job.items()}


def _translate(error: Exception) -> HTTPException:
    code = status.HTTP_404_NOT_FOUND if isinstance(error, NotFoundError) else 409
    return HTTPException(code, str(error))


@router.post("/jobs/{job_id}/complete", tags=["agent"])
def complete(
    job_id: UUID, request: CompleteRequest, service: AgentJobService = Depends(get_agent_service)
) -> dict[str, object]:
    try:
        result = service.complete(
            job_id,
            title=request.title,
            markdown=request.markdown,
            gmail_draft_id=request.gmail_draft_id,
            usage=request.usage,
        )
    except (NotFoundError, ValidationError) as error:
        raise _translate(error) from error
    return {key: str(value) for key, value in result.items()}


@router.post("/jobs/{job_id}/fail", tags=["agent"])
def fail(
    job_id: UUID, request: FailRequest, service: AgentJobService = Depends(get_agent_service)
) -> dict[str, object]:
    try:
        result = service.fail(job_id, request.error)
    except (NotFoundError, ValidationError) as error:
        raise _translate(error) from error
    return {key: str(value) for key, value in result.items()}


class CalendarSyncRequest(BaseModel):
    source: str = Field(min_length=1, max_length=40)
    window_start: datetime
    window_end: datetime
    events: list[dict[str, object]] = Field(max_length=2000)


@router.post("/calendar/sync", tags=["agent"])
def calendar_sync(
    request: CalendarSyncRequest, session: Session = Depends(get_session)
) -> dict[str, int]:
    """Host calendar job pushes one source's upcoming window (replaces it; derived state)."""
    try:
        result = CalendarService(session).sync(
            request.source, request.window_start, request.window_end, request.events
        )
        session.commit()
    except ValidationError as error:
        session.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    except Exception:
        session.rollback()
        raise
    return result


class TravelSyncRequest(BaseModel):
    source: str = Field(min_length=1, max_length=40)
    window_start: date
    window_end: date
    flights: list[dict[str, object]] = Field(default_factory=list, max_length=2000)
    stays: list[dict[str, object]] = Field(default_factory=list, max_length=1000)


@router.post("/travel/sync", tags=["agent"])
def travel_sync(
    request: TravelSyncRequest, session: Session = Depends(get_session)
) -> dict[str, int]:
    """Host travel job pushes one source's window of flights and hotel stays (replaces it)."""
    try:
        result = TravelService(session).sync(
            request.source, request.window_start, request.window_end, request.flights, request.stays
        )
        session.commit()
    except ValidationError as error:
        session.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    except Exception:
        session.rollback()
        raise
    return result
