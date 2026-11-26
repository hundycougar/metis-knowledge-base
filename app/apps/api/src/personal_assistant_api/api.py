from __future__ import annotations

import os
from collections.abc import Generator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Literal, cast
from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from personal_assistant_api.auth import (
    ABSOLUTE_SESSION_LIFETIME,
    SESSION_COOKIE_NAME,
    AuthenticationService,
    CredentialError,
    authentication_config,
    get_authentication_service,
    require_authenticated_session,
)
from personal_assistant_api.auth_repository import AuthUser
from personal_assistant_api.core import (
    AuditActor,
    ConflictError,
    CoreRepository,
    CoreService,
    NotFoundError,
    ProjectStatus,
    RelationshipKind,
    Scope,
    TaskStatus,
    ValidationError,
    areas,
    inbox_items,
    people,
    projects,
    tasks,
)
from personal_assistant_api.database import get_session
from personal_assistant_api.engagements import EngagementsService
from personal_assistant_api.graph_query import GraphQueryService
from personal_assistant_api.graph_sync import neo4j_projection_from_environment
from personal_assistant_api.ingestion_service import IngestionRepository, IngestionService
from personal_assistant_api.knowledge_service import KnowledgeRepository, KnowledgeService
from personal_assistant_api.life_engines import LifeEngineService
from personal_assistant_api.llm import chat_model_from_environment
from personal_assistant_api.llm_log import database_recorder
from personal_assistant_api.mem_export import MemExportReader
from personal_assistant_api.planning_board import PlanningBoardService
from personal_assistant_api.planning_service import PlanningRepository, PlanningService
from personal_assistant_api.priority import PlanningContext, PriorityValidationError
from personal_assistant_api.retrieval_service import RetrievalService
from personal_assistant_api.sunday_review import SundayReviewService
from personal_assistant_api.writing_service import WritingService

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_authenticated_session)])


class DecideEngineMigrationRequest(BaseModel):
    accept: bool = True
    engine: str | None = Field(default=None, max_length=40)
    area_id: UUID | None = None


class CreateAreaRequest(BaseModel):
    name: str = Field(min_length=1, max_length=500)
    description: str | None = None
    scope: Scope = Scope.PERSONAL
    engine: str | None = Field(default=None, max_length=40)


class PlanningSeedRequest(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    note: str | None = Field(default=None, max_length=20_000)
    engine: str | None = Field(default=None, max_length=40)
    area_id: UUID | None = None


class UpdatePlanningSeedRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    note: str | None = Field(default=None, max_length=20_000)
    engine: str | None = Field(default=None, max_length=40)
    area_id: UUID | None = None


class PromotePlanningSeedRequest(BaseModel):
    kind: str = "project"


class EngineScoreRequest(BaseModel):
    engine: str | None = Field(default=None, max_length=40)
    area_id: UUID | None = None
    score: int
    notes: str | None = Field(default=None, max_length=4_000)
    scored_on: date | None = None


class EngineFocusRequest(BaseModel):
    engine: str | None = Field(default=None, max_length=40)
    area_id: UUID | None = None
    quarter: str | None = Field(default=None, max_length=8)
    notes: str | None = Field(default=None, max_length=4_000)


class EngineDefinitionRequest(BaseModel):
    description: str | None = Field(default=None, max_length=20_000)


class CreateClientRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    short_name: str | None = Field(default=None, max_length=80)
    status: str = "active"
    notes: str | None = Field(default=None, max_length=20_000)


class UpdateClientRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    short_name: str | None = Field(default=None, max_length=80)
    status: str | None = None
    notes: str | None = Field(default=None, max_length=20_000)


class ClientWbsRequest(BaseModel):
    code: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    project_id: UUID | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    active: bool = True
    notes: str | None = Field(default=None, max_length=4_000)


class UpdateClientWbsRequest(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    project_id: UUID | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    active: bool | None = None
    notes: str | None = Field(default=None, max_length=4_000)


class ClientEnvironmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    env_type: str = Field(min_length=1, max_length=20)
    url: str | None = Field(default=None, max_length=2_000)
    identifier: str | None = Field(default=None, max_length=200)
    project_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=4_000)


class UpdateClientEnvironmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    env_type: str | None = Field(default=None, max_length=20)
    url: str | None = Field(default=None, max_length=2_000)
    identifier: str | None = Field(default=None, max_length=200)
    project_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=4_000)


class LinkClientProjectRequest(BaseModel):
    project_id: UUID


class LinkClientPersonRequest(BaseModel):
    person_id: UUID
    role: str | None = Field(default=None, max_length=200)


class LinkClientKnowledgeRequest(BaseModel):
    document_id: UUID


class BigThreeItem(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    project_id: UUID | None = None


class MondayPrepBody(BaseModel):
    first_thing: str | None = Field(default=None, max_length=500)
    logistics: list[str] = Field(default_factory=list, max_length=8)


class SundayPlanRequest(BaseModel):
    big_three: list[BigThreeItem] | None = None
    went_well: str | None = Field(default=None, max_length=8_000)
    friction: str | None = Field(default=None, max_length=8_000)
    lessons: str | None = Field(default=None, max_length=8_000)
    monday_prep: MondayPrepBody | None = None


class SundayTriageProposeRequest(BaseModel):
    entity_id: UUID
    entity_kind: str = Field(min_length=1, max_length=20)
    takeaway: str | None = Field(default=None, max_length=500)
    engine: str | None = Field(default=None, max_length=40)
    tags: list[str] = Field(default_factory=list, max_length=25)
    project_id: UUID | None = None
    evidence: str = Field(min_length=1, max_length=4_000)
    model: str = Field(min_length=1, max_length=200)
    confidence: float = Field(ge=0, le=1)


class SundayTriageDecideRequest(BaseModel):
    accept: bool = True
    takeaway: str | None = Field(default=None, max_length=500)
    engine: str | None = Field(default=None, max_length=40)
    tags: list[str] | None = Field(default=None, max_length=25)
    project_id: UUID | None = None
    vetted: bool | None = None


class SundayOwnerTriageRequest(BaseModel):
    entity_id: UUID
    entity_kind: str = Field(min_length=1, max_length=20)
    takeaway: str | None = Field(default=None, max_length=500)
    engine: str | None = Field(default=None, max_length=40)
    tags: list[str] | None = Field(default=None, max_length=25)
    project_id: UUID | None = None
    vetted: bool | None = None


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=1_024)


class CreateProjectRequest(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    area_id: UUID | None = None
    description: str | None = None
    scope: Scope = Scope.PERSONAL


class QuickAddRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2_000)
    scope: Scope = Scope.PERSONAL
    project_id: UUID | None = None
    area_id: UUID | None = None


class CreateTaskRequest(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    project_id: UUID | None = None
    area_id: UUID | None = None
    description: str | None = None
    scope: Scope = Scope.PERSONAL
    due_at: datetime | None = None
    scheduled_at: datetime | None = None
    start_after: datetime | None = None
    parent_task_id: UUID | None = None
    recurrence_rule: str | None = Field(default=None, max_length=200)
    energy_required: str | None = Field(default=None, max_length=20)
    estimated_minutes: int | None = Field(default=None, ge=0)
    importance: int = Field(default=50, ge=0, le=100)
    urgency: int = Field(default=50, ge=0, le=100)
    tags: list[str] = Field(default_factory=list, max_length=25)
    person_ids: list[UUID] = Field(default_factory=list, max_length=20)
    waiting_for_person_id: UUID | None = None


class CreatePersonRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=200)
    relationship_kind: RelationshipKind = RelationshipKind.PERSONAL
    organization: str | None = Field(default=None, max_length=300)
    job_title: str | None = Field(default=None, max_length=300)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=20_000)
    scope: Scope = Scope.PERSONAL


class UpdatePersonRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    relationship_kind: RelationshipKind | None = None
    organization: str | None = Field(default=None, max_length=300)
    job_title: str | None = Field(default=None, max_length=300)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=20_000)
    reason: str | None = Field(default=None, max_length=2_000)


class EntityPeopleRequest(BaseModel):
    person_ids: list[UUID] = Field(default_factory=list, max_length=20)


class EntityTagsRequest(BaseModel):
    tags: list[str] = Field(default_factory=list, max_length=25)


class ConvertInboxRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    project_id: UUID | None = None
    area_id: UUID | None = None
    due_at: datetime | None = None
    estimated_minutes: int | None = Field(default=None, ge=0)
    importance: int = Field(default=50, ge=0, le=100)
    urgency: int = Field(default=50, ge=0, le=100)
    person_ids: list[UUID] = Field(default_factory=list, max_length=20)


class DependencyRequest(BaseModel):
    depends_on_task_id: UUID


class UpdateProjectRequest(BaseModel):
    area_id: UUID | None = None
    engine: str | None = Field(default=None, max_length=40)
    title: str | None = Field(default=None, min_length=1, max_length=500)
    description: str | None = None
    desired_outcome: str | None = None
    success_criteria: str | None = None
    start_date: date | None = None
    target_date: date | None = None
    status: ProjectStatus | None = None
    manual_priority: int | None = Field(default=None, ge=0, le=100)
    reason: str | None = Field(default=None, max_length=2_000)


class UpdateTaskRequest(BaseModel):
    project_id: UUID | None = None
    area_id: UUID | None = None
    engine: str | None = Field(default=None, max_length=40)
    parent_task_id: UUID | None = None
    title: str | None = Field(default=None, min_length=1, max_length=500)
    description: str | None = None
    status: TaskStatus | None = None
    due_at: datetime | None = None
    scheduled_at: datetime | None = None
    start_after: datetime | None = None
    estimated_minutes: int | None = Field(default=None, ge=0)
    recurrence_rule: str | None = Field(default=None, max_length=200)
    energy_required: str | None = Field(default=None, max_length=20)
    importance: int | None = Field(default=None, ge=0, le=100)
    urgency: int | None = Field(default=None, ge=0, le=100)
    waiting_for_person_id: UUID | None = None
    reason: str | None = Field(default=None, max_length=2_000)


class ArchiveRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=2_000)


class CaptureInboxRequest(BaseModel):
    captured_text: str = Field(min_length=1, max_length=20_000)
    scope: Scope = Scope.PERSONAL


class ProcessInboxRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=2_000)


class CreateKnowledgeRequest(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    content_markdown: str = Field(min_length=1, max_length=500_000)
    scope: Scope = Scope.PERSONAL
    tags: list[str] = Field(default_factory=list, max_length=25)


class UpdateKnowledgeRequest(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    content_markdown: str | None = Field(default=None, min_length=1, max_length=500_000)
    takeaway: str | None = Field(default=None, max_length=500)
    vetted: bool | None = None
    area_id: UUID | None = None
    engine: str | None = Field(default=None, max_length=40)
    reason: str | None = Field(default=None, max_length=2_000)


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1_000, pattern=r".*\S.*")
    mode: Literal["lexical", "semantic", "hybrid"] = "lexical"
    limit: int = Field(default=20, ge=1, le=100)
    tag: str | None = Field(default=None, max_length=100)
    engine: str | None = Field(default=None, max_length=40)
    vetted: bool | None = None


class KnowledgeRetrieveRequest(KnowledgeSearchRequest):
    graph_depth: int = Field(default=1, ge=1, le=3)
    include_inferred: bool = False
    minimum_confidence: float = Field(default=1.0, ge=0, le=1)


class CreateMemImportRequest(BaseModel):
    source_path: str = Field(min_length=1, max_length=2_000)
    scope: Scope = Scope.PERSONAL


class WritingSeedRequest(BaseModel):
    body: str = Field(min_length=1, max_length=20_000)
    idempotency_key: str = Field(min_length=1, max_length=300)
    source: Literal["UI", "MCP", "DAILY", "INBOX"] = "UI"
    scope: Literal["PERSONAL", "WORK", "SHARED"] = "PERSONAL"
    source_document_id: UUID | None = None
    source_item_id: UUID | None = None


class WritingWorkRequest(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    kind: Literal["STORY", "ARTICLE", "CAMPAIGN", "THREAD"] = "STORY"
    synopsis: str | None = None
    scope: Literal["PERSONAL", "WORK", "SHARED"] = "PERSONAL"
    status: Literal["SEED", "PLANNING", "DRAFTING", "REVISING", "PARKED", "DONE"] = "PLANNING"
    embed_prose: bool = False
    world_id: UUID | None = None


class WritingWorkUpdate(BaseModel):
    title: str | None = None
    kind: Literal["STORY", "ARTICLE", "CAMPAIGN", "THREAD"] | None = None
    synopsis: str | None = None
    scope: Literal["PERSONAL", "WORK", "SHARED"] | None = None
    status: Literal["SEED", "PLANNING", "DRAFTING", "REVISING", "PARKED", "DONE"] | None = None
    embed_prose: bool | None = None
    world_id: UUID | None = None


class WritingWorldRequest(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    kind: Literal["NOVEL", "GAME", "CAMPAIGN", "OTHER"] = "NOVEL"
    summary: str | None = None
    scope: Literal["PERSONAL", "WORK", "SHARED"] = "PERSONAL"


class WritingEntryRequest(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    kind: Literal["CHARACTER", "PLACE", "LORE"]
    summary: str | None = None
    body_markdown: str = ""
    aliases: list[str] = Field(default_factory=list)
    person_id: UUID | None = None
    scope: Literal["PERSONAL", "WORK", "SHARED"] | None = None


class WritingDocumentLinkRequest(BaseModel):
    document_id: UUID


class WritingSectionRequest(BaseModel):
    title: str = ""
    body_markdown: str = ""
    synopsis: str = ""
    pov: str = ""
    pov_entry_id: UUID | None = None


class WritingSectionUpdate(BaseModel):
    body_markdown: str | None = None
    title: str | None = None
    synopsis: str | None = None
    pov: str | None = None
    status: Literal["IDEA", "SKETCHED", "DRAFTED", "REVISED", "CUT"] | None = None


class WritingMoveRequest(BaseModel):
    expected_rank: str = Field(min_length=1, max_length=80)
    before_id: UUID | None = None
    after_id: UUID | None = None


class WritingPromoteRequest(BaseModel):
    kind: Literal["work", "section"]
    work_id: UUID | None = None


class PriorityRecommendationRequest(BaseModel):
    now: datetime
    available_minutes: int = Field(ge=1, le=1_440)
    energy_level: Literal["LOW", "MEDIUM", "HIGH", "DEEP_WORK"]
    limit: int = Field(default=10, ge=1, le=100)
    record_snapshot: bool = False


def get_core_service(
    session: Session = Depends(get_session),
    owner: AuthUser = Depends(require_authenticated_session),
) -> Generator[CoreService]:
    try:
        yield CoreService(CoreRepository(session), actor=AuditActor("USER", str(owner.id)))
        session.commit()
    except Exception:
        session.rollback()
        raise


def get_planning_service(
    session: Session = Depends(get_session),
    owner: AuthUser = Depends(require_authenticated_session),
) -> Generator[PlanningService]:
    try:
        yield PlanningService(
            CoreService(CoreRepository(session), actor=AuditActor("USER", str(owner.id))),
            PlanningRepository(session),
        )
        session.commit()
    except Exception:
        session.rollback()
        raise


def get_knowledge_service(
    session: Session = Depends(get_session),
    owner: AuthUser = Depends(require_authenticated_session),
) -> Generator[KnowledgeService]:
    try:
        yield KnowledgeService(
            KnowledgeRepository(session),
            actor=AuditActor("USER", str(owner.id)),
            chat_model=chat_model_from_environment(os.environ, database_recorder()),
        )
        session.commit()
    except Exception:
        session.rollback()
        raise


def get_ingestion_service(
    session: Session = Depends(get_session),
    owner: AuthUser = Depends(require_authenticated_session),
) -> Generator[IngestionService]:
    try:
        yield IngestionService(
            IngestionRepository(session), actor=AuditActor("USER", str(owner.id))
        )
        session.commit()
    except Exception:
        session.rollback()
        raise


def get_graph_query_service() -> GraphQueryService:
    return GraphQueryService(neo4j_projection_from_environment(os.environ))


class _GraphRetrievalAdapter:
    def paths(self, entity_id: str, depth: int, limit: int) -> list[dict[str, object]]:
        graph = get_graph_query_service()
        return list(graph.paths_from(UUID(entity_id), depth=depth, limit=limit)["paths"])


def get_retrieval_service(
    session: Session = Depends(get_session),
    owner: AuthUser = Depends(require_authenticated_session),
) -> Generator[RetrievalService]:
    try:
        yield RetrievalService(
            KnowledgeService(KnowledgeRepository(session), actor=AuditActor("USER", str(owner.id))),
            _GraphRetrievalAdapter(),
        )
        session.commit()
    except Exception:
        session.rollback()
        raise


def _mem_import_path(source_path: str) -> Path:
    root_value = os.environ.get("MEM_IMPORT_ROOT")
    if not root_value:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mem import root is not configured",
        )
    requested_path = Path(source_path)
    if requested_path.is_absolute():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Mem export path is outside the configured import root",
        )
    root = Path(root_value).resolve()
    resolved_path = (root / requested_path).resolve()
    if not resolved_path.is_relative_to(root):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Mem export path is outside the configured import root",
        )
    return resolved_path


def _translate_error(error: Exception) -> HTTPException:
    if isinstance(error, NotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, ConflictError):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"message": str(error), "matches": error.matches},
        )
    if isinstance(error, ValidationError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))
    if isinstance(error, IntegrityError):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Conflicting domain state"
        )
    raise error


def _session_payload(owner: AuthUser) -> dict[str, object]:
    return {"authenticated": True, "user": {"id": str(owner.id), "username": owner.username}}


@router.post("/auth/login", tags=["auth"])
async def login(
    request: Request,
    response: Response,
    authentication: AuthenticationService = Depends(get_authentication_service),
) -> dict[str, object]:
    try:
        credentials = LoginRequest.model_validate(await request.json())
        token = authentication.login(credentials.username, credentials.password)
    except CredentialError, PydanticValidationError, ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        ) from None
    owner = authentication.authenticate_session(token)
    if owner is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        )
    config = authentication_config()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=int(ABSOLUTE_SESSION_LIFETIME.total_seconds()),
        expires=datetime.now(UTC) + ABSOLUTE_SESSION_LIFETIME,
        path="/",
        secure=config.session_cookie_secure,
        httponly=True,
        samesite="strict",
    )
    return _session_payload(owner)


@router.get("/auth/session", tags=["auth"])
def get_auth_session(owner: AuthUser = Depends(require_authenticated_session)) -> dict[str, object]:
    return _session_payload(owner)


@router.post("/auth/logout", tags=["auth"])
def logout(
    response: Response,
    session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    authentication: AuthenticationService = Depends(get_authentication_service),
) -> dict[str, str]:
    if session_token:
        authentication.logout(session_token)
    config = authentication_config()
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        secure=config.session_cookie_secure,
        httponly=True,
        samesite="strict",
    )
    return {"status": "logged_out"}


@router.get("/context/today", tags=["context"])
def get_today_context(service: CoreService = Depends(get_core_service)) -> dict[str, object]:
    context = service.today_context()
    return {
        "now": context["now"].isoformat(),  # type: ignore[union-attr]
        "task_counts": context["task_counts"],
        "active_project_count": context["active_project_count"],
    }


@router.post("/priorities/recommend", tags=["priorities"])
def recommend_priorities(
    request: PriorityRecommendationRequest,
    service: PlanningService = Depends(get_planning_service),
) -> dict[str, object]:
    context = PlanningContext(
        now=request.now,
        available_minutes=request.available_minutes,
        energy_level=request.energy_level,
    )
    try:
        return service.recommend(
            context, limit=request.limit, record_snapshot=request.record_snapshot, origin="REST"
        )
    except PriorityValidationError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error


@router.get("/areas", tags=["areas"])
def list_areas(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    service: CoreService = Depends(get_core_service),
) -> list[dict[str, object]]:
    return service.repository.list_active(areas, offset, limit)


@router.get("/engines", tags=["areas"])
def list_engines(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    service: CoreService = Depends(get_core_service),
) -> list[dict[str, object]]:
    """Life Engines only: active areas with a non-blank slug. ``GET /areas`` is unchanged."""
    try:
        return service.list_engines(offset, limit)
    except ValidationError as error:
        raise _translate_error(error) from error


def _life_engines(service: KnowledgeService) -> LifeEngineService:
    return LifeEngineService(service.repository, actor=service.actor, knowledge=service)


@router.get("/engine-migrations", tags=["areas"])
def list_engine_migrations(
    service: KnowledgeService = Depends(get_knowledge_service),
) -> dict[str, object]:
    """Proposed Area → Life Engine moves waiting for James. Nothing is remapped here."""
    return _life_engines(service).list_proposals()


@router.post("/engine-migrations/{migration_id}/decide", tags=["areas"])
def decide_engine_migration(
    migration_id: UUID,
    request: DecideEngineMigrationRequest,
    service: KnowledgeService = Depends(get_knowledge_service),
) -> dict[str, object]:
    try:
        return _life_engines(service).decide(
            migration_id,
            engine=request.engine,
            area_id=request.area_id,
            accept=request.accept,
        )
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


def _planning(service: CoreService) -> PlanningBoardService:
    return PlanningBoardService(service.repository, actor=service.actor)


def _engagements(service: CoreService) -> EngagementsService:
    return EngagementsService(service.repository, actor=service.actor)


def _writing(service: CoreService) -> WritingService:
    return WritingService(service.repository, actor=service.actor)


@router.get("/writing/seeds", tags=["writing"])
def list_writing_seeds(
    status_filter: str | None = Query(default=None, alias="status"),
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    """Open seeds, or the archive when status is ARCHIVED. Bodies are complete."""
    try:
        return _writing(service).list_seeds(status_filter)
    except ValidationError as error:
        raise _translate_error(error) from error


@router.post("/writing/seeds", tags=["writing"])
def capture_writing_seed(
    request: WritingSeedRequest,
    response: Response,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    """Store a seed. The same idempotency key returns the original body."""
    try:
        result = _writing(service).capture(
            request.body,
            idempotency_key=request.idempotency_key,
            source=request.source,
            scope=request.scope,
            source_document_id=request.source_document_id,
            source_item_id=request.source_item_id,
        )
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error
    response.status_code = (
        status.HTTP_200_OK if result.get("duplicate") else status.HTTP_201_CREATED
    )
    return result


@router.delete("/writing/seeds/{seed_id}", tags=["writing"])
def delete_writing_seed(seed_id: UUID) -> None:
    """Seeds are archived. This route refuses a hard delete."""
    raise HTTPException(
        status.HTTP_405_METHOD_NOT_ALLOWED,
        f"Seed {seed_id} is archived, not deleted",
    )


@router.post("/writing/seeds/{seed_id}/archive", tags=["writing"])
def archive_writing_seed(
    seed_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    """Hide a seed. The row and its audit event stay."""
    try:
        return _writing(service).archive(seed_id)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.post("/writing/seeds/{seed_id}/promote", tags=["writing"])
def promote_writing_seed(
    seed_id: UUID,
    request: WritingPromoteRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return _writing(service).promote_seed(seed_id, kind=request.kind, work_id=request.work_id)
    except (NotFoundError, ValidationError, ConflictError) as error:
        raise _translate_error(error) from error


@router.get("/writing/search", tags=["writing"])
def search_writing(
    q: str = Query(min_length=1, max_length=500),
    scope: str | None = None,
    kinds: str | None = None,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    """Keyword snippets. Full section text stays on the section route."""
    parsed = [part.strip() for part in kinds.split(",") if part.strip()] if kinds else None
    try:
        return _writing(service).search(q, kinds=parsed, scope=scope)
    except ValidationError as error:
        raise _translate_error(error) from error


@router.get("/writing/worlds", tags=["writing"])
def list_writing_worlds(service: CoreService = Depends(get_core_service)) -> dict[str, object]:
    """Active worlds. The bible starts empty."""
    return _writing(service).list_worlds()


@router.post("/writing/worlds", status_code=status.HTTP_201_CREATED, tags=["writing"])
def create_writing_world(
    request: WritingWorldRequest, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _writing(service).create_world(
            request.name, kind=request.kind, summary=request.summary, scope=request.scope
        )
    except (ValidationError, ConflictError) as error:
        raise _translate_error(error) from error


@router.get("/writing/worlds/{world_id}", tags=["writing"])
def get_writing_world(
    world_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _writing(service).get_world(world_id)
    except NotFoundError as error:
        raise _translate_error(error) from error


@router.delete("/writing/worlds/{world_id}", tags=["writing"])
def delete_writing_world(world_id: UUID) -> None:
    """Worlds are archived. This route refuses a hard delete."""
    raise HTTPException(
        status.HTTP_405_METHOD_NOT_ALLOWED,
        f"World {world_id} is archived, not deleted",
    )


@router.post("/writing/worlds/{world_id}/archive", tags=["writing"])
def archive_writing_world(
    world_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _writing(service).archive_world(world_id)
    except NotFoundError as error:
        raise _translate_error(error) from error


@router.post(
    "/writing/worlds/{world_id}/entries",
    status_code=status.HTTP_201_CREATED,
    tags=["writing"],
)
def create_writing_entry(
    world_id: UUID,
    request: WritingEntryRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return _writing(service).create_entry(
            world_id,
            kind=request.kind,
            name=request.name,
            summary=request.summary,
            body_markdown=request.body_markdown,
            aliases=request.aliases,
            person_id=request.person_id,
            scope=request.scope,
        )
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.delete("/writing/entries/{entry_id}", tags=["writing"])
def delete_writing_entry(entry_id: UUID) -> None:
    """Entries are archived. This route refuses a hard delete."""
    raise HTTPException(
        status.HTTP_405_METHOD_NOT_ALLOWED,
        f"Entry {entry_id} is archived, not deleted",
    )


@router.post("/writing/entries/{entry_id}/documents", tags=["writing"])
def link_writing_document(
    entry_id: UUID,
    request: WritingDocumentLinkRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    """Link a note. The note body stays on the knowledge document."""
    try:
        return _writing(service).link_document(entry_id, request.document_id)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.get("/writing/works", tags=["writing"])
def list_writing_works(service: CoreService = Depends(get_core_service)) -> dict[str, object]:
    return _writing(service).list_works()


@router.post("/writing/works", status_code=status.HTTP_201_CREATED, tags=["writing"])
def create_writing_work(
    request: WritingWorkRequest, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _writing(service).create_work(
            request.title,
            kind=request.kind,
            synopsis=request.synopsis,
            scope=request.scope,
            status=request.status,
            embed_prose=request.embed_prose,
            world_id=request.world_id,
        )
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.get("/writing/works/{work_id}", tags=["writing"])
def get_writing_work(
    work_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _writing(service).get_work(work_id)
    except NotFoundError as error:
        raise _translate_error(error) from error


@router.patch("/writing/works/{work_id}", tags=["writing"])
def update_writing_work(
    work_id: UUID,
    request: WritingWorkUpdate,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return _writing(service).update_work(
            work_id, request.model_dump(exclude_unset=True)
        )
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.delete("/writing/works/{work_id}", tags=["writing"])
def delete_writing_work(work_id: UUID) -> None:
    """Works are archived. This route refuses a hard delete."""
    raise HTTPException(
        status.HTTP_405_METHOD_NOT_ALLOWED,
        f"Work {work_id} is archived, not deleted",
    )


@router.post("/writing/works/{work_id}/archive", tags=["writing"])
def archive_writing_work(
    work_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _writing(service).archive_work(work_id)
    except NotFoundError as error:
        raise _translate_error(error) from error


@router.post(
    "/writing/works/{work_id}/sections",
    status_code=status.HTTP_201_CREATED,
    tags=["writing"],
)
def add_writing_section(
    work_id: UUID,
    request: WritingSectionRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return _writing(service).add_section(
            work_id,
            title=request.title,
            body_markdown=request.body_markdown,
            synopsis=request.synopsis,
            pov=request.pov,
        )
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.get("/writing/sections/{section_id}", tags=["writing"])
def get_writing_section(
    section_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _writing(service).get_section(section_id)
    except NotFoundError as error:
        raise _translate_error(error) from error


@router.patch("/writing/sections/{section_id}", tags=["writing"])
def save_writing_section(
    section_id: UUID,
    request: WritingSectionUpdate,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return _writing(service).save_section(section_id, **request.model_dump(exclude_unset=True))
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.post("/writing/sections/{section_id}/move", tags=["writing"])
def move_writing_section(
    section_id: UUID,
    request: WritingMoveRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return _writing(service).move_section(
            section_id,
            expected_rank=request.expected_rank,
            before_id=request.before_id,
            after_id=request.after_id,
        )
    except (NotFoundError, ValidationError, ConflictError) as error:
        raise _translate_error(error) from error


@router.post("/writing/sections/{section_id}/cut", tags=["writing"])
def cut_writing_section(
    section_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _writing(service).cut_section(section_id)
    except NotFoundError as error:
        raise _translate_error(error) from error


@router.post("/writing/sections/{section_id}/snapshot", tags=["writing"])
def snapshot_writing_section(
    section_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _writing(service).snapshot_section(section_id)
    except NotFoundError as error:
        raise _translate_error(error) from error


@router.get("/writing/sections/{section_id}/revisions", tags=["writing"])
def list_writing_revisions(
    section_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _writing(service).list_revisions(section_id)
    except NotFoundError as error:
        raise _translate_error(error) from error


@router.post("/writing/revisions/{revision_id}/restore", tags=["writing"])
def restore_writing_revision(
    revision_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _writing(service).restore_revision(revision_id)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


def _sunday(service: CoreService) -> SundayReviewService:
    return SundayReviewService(service.repository, actor=service.actor)


@router.get("/planning", tags=["planning"])
def get_planning_board(service: CoreService = Depends(get_core_service)) -> dict[str, object]:
    """Planning tab: seeds, engine audit, seasonal focus, note-mix, and projects."""
    return _planning(service).board()


@router.post("/planning/seeds", status_code=status.HTTP_201_CREATED, tags=["planning"])
def create_planning_seed(
    request: PlanningSeedRequest, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _planning(service).add_seed(
            request.title, request.note, engine=request.engine, area_id=request.area_id
        )
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.patch("/planning/seeds/{seed_id}", tags=["planning"])
def update_planning_seed(
    seed_id: UUID,
    request: UpdatePlanningSeedRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        changes = request.model_dump(exclude_unset=True)
        return _planning(service).update_seed(seed_id, changes)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.post("/planning/seeds/{seed_id}/promote", tags=["planning"])
def promote_planning_seed(
    seed_id: UUID,
    request: PromotePlanningSeedRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return _planning(service).promote_seed(seed_id, kind=request.kind)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.post("/planning/seeds/{seed_id}/discard", tags=["planning"])
def discard_planning_seed(
    seed_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _planning(service).discard_seed(seed_id)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.post("/planning/scores", status_code=status.HTTP_201_CREATED, tags=["planning"])
def record_engine_score(
    request: EngineScoreRequest, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _planning(service).record_score(
            engine=request.engine,
            area_id=request.area_id,
            score=request.score,
            notes=request.notes,
            scored_on=request.scored_on,
        )
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.put("/planning/focus", tags=["planning"])
def set_engine_focus(
    request: EngineFocusRequest, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _planning(service).set_focus(
            engine=request.engine,
            area_id=request.area_id,
            quarter=request.quarter,
            notes=request.notes,
        )
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.get("/sunday", tags=["sunday"])
def get_sunday_review(service: CoreService = Depends(get_core_service)) -> dict[str, object]:
    """System Sunday packet. Reads do not file notes or write a calendar."""
    return _sunday(service).brief()


@router.put("/sunday/plan", tags=["sunday"])
def set_sunday_plan(
    request: SundayPlanRequest, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _sunday(service).set_plan(request.model_dump(exclude_unset=True))
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.post("/sunday/triage", status_code=status.HTTP_201_CREATED, tags=["sunday"])
def propose_sunday_triage(
    request: SundayTriageProposeRequest, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    """Store an AI draft. The note or task stays unchanged until it is accepted."""
    try:
        return _sunday(service).propose_triage(
            request.entity_id,
            request.entity_kind,
            takeaway=request.takeaway,
            engine=request.engine,
            tags=request.tags,
            project_id=request.project_id,
            evidence=request.evidence,
            model=request.model,
            confidence=request.confidence,
        )
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.post("/sunday/triage/{proposal_id}/decide", tags=["sunday"])
def decide_sunday_triage(
    proposal_id: UUID,
    request: SundayTriageDecideRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        edits = request.model_dump(exclude_unset=True)
        edits.pop("accept", None)
        return _sunday(service).decide_triage(proposal_id, accept=request.accept, edits=edits)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.post("/sunday/owner", tags=["sunday"])
def apply_sunday_owner_triage(
    request: SundayOwnerTriageRequest, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    """Apply triage James typed. This is not a model draft."""
    try:
        return _sunday(service).apply_owner(
            request.entity_id,
            request.entity_kind,
            takeaway=request.takeaway,
            engine=request.engine,
            tags=request.tags,
            project_id=request.project_id,
            vetted=request.vetted,
        )
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.post("/sunday/friction", tags=["sunday"])
def file_sunday_friction(service: CoreService = Depends(get_core_service)) -> dict[str, object]:
    """Copy this week's friction into the inbox. It is not vetted and not a project field."""
    try:
        return _sunday(service).file_friction()
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.get("/calendar/propose", tags=["sunday"])
def propose_calendar_blocks(service: CoreService = Depends(get_core_service)) -> dict[str, object]:
    """Suggested blocks for the coming week. This route does not write an event."""
    return _sunday(service).time_blocks()


@router.put("/planning/engines/{engine}/definition", tags=["planning"])
def set_engine_definition(
    engine: str,
    request: EngineDefinitionRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return _planning(service).set_definition(engine, request.description)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.get("/engagements", tags=["engagements"])
def list_engagements(
    status_filter: str | None = Query(default=None, alias="status"),
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    """Career clients. status is active or past; omit it to list every client."""
    try:
        return _engagements(service).list_clients(status=status_filter)
    except ValidationError as error:
        raise _translate_error(error) from error


@router.post("/engagements", status_code=status.HTTP_201_CREATED, tags=["engagements"])
def create_engagement_client(
    request: CreateClientRequest, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _engagements(service).create_client(
            request.name, request.short_name, request.status, request.notes
        )
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.get("/engagements/{client_id}", tags=["engagements"])
def get_engagement_client(
    client_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _engagements(service).get_client(client_id)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.patch("/engagements/{client_id}", tags=["engagements"])
def update_engagement_client(
    client_id: UUID,
    request: UpdateClientRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        changes = request.model_dump(exclude_unset=True)
        return _engagements(service).update_client(client_id, changes)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.delete("/engagements/{client_id}", tags=["engagements"])
def delete_engagement_client(
    client_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _engagements(service).delete_client(client_id)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.post(
    "/engagements/{client_id}/wbs",
    status_code=status.HTTP_201_CREATED,
    tags=["engagements"],
)
def create_engagement_wbs(
    client_id: UUID,
    request: ClientWbsRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        payload = request.model_dump()
        return _engagements(service).add_wbs(client_id, payload.pop("code"), **payload)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.patch("/engagements/{client_id}/wbs/{wbs_id}", tags=["engagements"])
def update_engagement_wbs(
    client_id: UUID,
    wbs_id: UUID,
    request: UpdateClientWbsRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return _engagements(service).update_wbs(
            client_id, wbs_id, request.model_dump(exclude_unset=True)
        )
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.delete("/engagements/{client_id}/wbs/{wbs_id}", tags=["engagements"])
def delete_engagement_wbs(
    client_id: UUID, wbs_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _engagements(service).delete_wbs(client_id, wbs_id)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.post(
    "/engagements/{client_id}/environments",
    status_code=status.HTTP_201_CREATED,
    tags=["engagements"],
)
def create_engagement_environment(
    client_id: UUID,
    request: ClientEnvironmentRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        payload = request.model_dump()
        return _engagements(service).add_environment(
            client_id, payload.pop("name"), payload.pop("env_type"), **payload
        )
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.patch("/engagements/{client_id}/environments/{environment_id}", tags=["engagements"])
def update_engagement_environment(
    client_id: UUID,
    environment_id: UUID,
    request: UpdateClientEnvironmentRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return _engagements(service).update_environment(
            client_id, environment_id, request.model_dump(exclude_unset=True)
        )
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.delete(
    "/engagements/{client_id}/environments/{environment_id}", tags=["engagements"]
)
def delete_engagement_environment(
    client_id: UUID, environment_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _engagements(service).delete_environment(client_id, environment_id)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.post("/engagements/{client_id}/projects", tags=["engagements"])
def link_engagement_project(
    client_id: UUID,
    request: LinkClientProjectRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return _engagements(service).link_project(client_id, request.project_id)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.delete("/engagements/{client_id}/projects/{project_id}", tags=["engagements"])
def unlink_engagement_project(
    client_id: UUID, project_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _engagements(service).unlink_project(client_id, project_id)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.post("/engagements/{client_id}/people", tags=["engagements"])
def link_engagement_person(
    client_id: UUID,
    request: LinkClientPersonRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return _engagements(service).link_person(client_id, request.person_id, request.role)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.delete("/engagements/{client_id}/people/{person_id}", tags=["engagements"])
def unlink_engagement_person(
    client_id: UUID, person_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _engagements(service).unlink_person(client_id, person_id)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.post("/engagements/{client_id}/knowledge", tags=["engagements"])
def link_engagement_knowledge(
    client_id: UUID,
    request: LinkClientKnowledgeRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return _engagements(service).link_knowledge(client_id, request.document_id)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.delete("/engagements/{client_id}/knowledge/{document_id}", tags=["engagements"])
def unlink_engagement_knowledge(
    client_id: UUID, document_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return _engagements(service).unlink_knowledge(client_id, document_id)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.post("/areas", status_code=status.HTTP_201_CREATED, tags=["areas"])
def create_area(
    request: CreateAreaRequest, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        engine = (request.engine or "").strip() or None
        if engine:
            return service.create_area(
                request.name, request.description, request.scope, slug=engine
            )
        return service.create_area(request.name, request.description, request.scope)
    except (NotFoundError, ValidationError) as error:
        raise _translate_error(error) from error


@router.get("/projects", tags=["projects"])
def list_projects(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    service: CoreService = Depends(get_core_service),
) -> list[dict[str, object]]:
    return service.repository.list_active(projects, offset, limit)


@router.post("/projects", status_code=status.HTTP_201_CREATED, tags=["projects"])
def create_project(
    request: CreateProjectRequest, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return service.create_project(
            request.title, request.area_id, request.description, request.scope
        )
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.get("/projects/{project_id}", tags=["projects"])
def get_project(
    project_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return service.get_project(project_id)
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.delete("/projects/{project_id}", tags=["projects"])
def archive_project(
    project_id: UUID,
    request: ArchiveRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return service.archive_project(project_id, request.reason)
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.get("/projects/{project_id}/status", tags=["projects"])
def get_project_status(
    project_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return service.get_project_status(project_id)
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.patch("/projects/{project_id}", tags=["projects"])
def update_project(
    project_id: UUID,
    request: UpdateProjectRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        changes = request.model_dump(exclude={"reason"}, exclude_unset=True)
        return service.update_project(project_id, changes, request.reason)
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.get("/tasks", tags=["tasks"])
def list_tasks(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    service: CoreService = Depends(get_core_service),
) -> list[dict[str, object]]:
    rows = service.repository.list_active(tasks, offset, limit)
    return _tasks_with_relations(service, rows)


def _tasks_with_relations(
    service: CoreService, rows: list[dict[str, object]]
) -> list[dict[str, object]]:
    """Attach tags and associated people to task rows in two batched queries, not per row."""
    tags_by_task = service.repository.tag_names_for_entities(
        [cast(UUID, row["id"]) for row in rows]
    )
    people_by_task = service.repository.people_for_tasks([cast(UUID, row["id"]) for row in rows])
    return [
        {
            **row,
            "tags": tags_by_task.get(cast(UUID, row["id"]), []),
            "people": people_by_task.get(cast(UUID, row["id"]), []),
        }
        for row in rows
    ]


@router.post("/tasks", status_code=status.HTTP_201_CREATED, tags=["tasks"])
def create_task(
    request: CreateTaskRequest, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        task = service.create_task(
            request.title,
            request.project_id,
            request.area_id,
            request.description,
            request.scope,
            due_at=request.due_at,
            scheduled_at=request.scheduled_at,
            start_after=request.start_after,
            parent_task_id=request.parent_task_id,
            recurrence_rule=request.recurrence_rule,
            energy_required=request.energy_required,
            estimated_minutes=request.estimated_minutes,
            importance=request.importance,
            urgency=request.urgency,
            waiting_for_person_id=request.waiting_for_person_id,
        )
        applied = (
            service.set_entity_tags(cast(UUID, task["id"]), request.tags) if request.tags else []
        )
        people_applied = (
            service.set_task_people(cast(UUID, task["id"]), request.person_ids)
            if request.person_ids
            else []
        )
        return {
            **task,
            "tags": applied,
            "person_ids": [str(person_id) for person_id in people_applied],
        }
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.get("/tasks/completed", tags=["tasks"])
def list_completed_tasks(
    since_days: int = Query(default=7, ge=1, le=365),
    limit: int = Query(default=50, ge=1, le=200),
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    """List recently finished work.

    Declared before /tasks/{task_id} on purpose: FastAPI matches in declaration order, so
    the UUID route would otherwise swallow the literal "completed" path segment.
    """
    since = datetime.now(UTC) - timedelta(days=since_days)
    try:
        result = service.completed_tasks(since, limit)
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error
    rows = cast(list[dict[str, object]], result["results"])
    return {
        "since": result["since"],
        "since_days": since_days,
        "results": _tasks_with_relations(service, rows),
    }


@router.post("/tasks/quick-add", status_code=status.HTTP_201_CREATED, tags=["tasks"])
def quick_add_task(
    request: QuickAddRequest, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    """Create one task from a natural-language line (dates, recurrence, #tags, @people)."""
    try:
        result = service.quick_add(
            request.text,
            datetime.now(UTC),
            request.scope,
            project_id=request.project_id,
            area_id=request.area_id,
        )
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error
    return cast(dict[str, object], result)


@router.get("/tasks/view/{view}", tags=["tasks"])
def task_view(
    view: str,
    project_id: UUID | None = Query(default=None),
    tag: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=100, ge=1, le=200),
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    """Agenda-style bucketed view of open work: open, today, upcoming, waiting, next, someday.

    Declared before /tasks/{task_id} on purpose (same shadowing trap as
    /tasks/completed): the UUID route would otherwise capture "view".
    """
    try:
        result = service.list_tasks(
            view, now=datetime.now(UTC), project_id=project_id, tag=tag, limit=limit
        )
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error
    rows = cast(list[dict[str, object]], result["tasks"])
    return {**result, "tasks": _tasks_with_relations(service, rows)}


@router.get("/tasks/{task_id}/children", tags=["tasks"])
def task_children(
    task_id: UUID, service: CoreService = Depends(get_core_service)
) -> list[dict[str, object]]:
    """Direct subtasks of one task, so the browser can render a checklist."""
    try:
        service.get_task(task_id)
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error
    rows = [
        row
        for row in service.repository.list_active(tasks, 0, 10_000)
        if row.get("parent_task_id") == task_id
    ]
    return _tasks_with_relations(service, rows)


@router.get("/tasks/{task_id}", tags=["tasks"])
def get_task(task_id: UUID, service: CoreService = Depends(get_core_service)) -> dict[str, object]:
    try:
        task = service.get_task(task_id)
        related = _tasks_with_relations(service, [task])[0]
        return {**related, "waiting_for_person": service.waiting_for_person(task)}
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.put("/tasks/{task_id}/tags", tags=["tasks"])
def set_task_tags(
    task_id: UUID,
    request: EntityTagsRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        service.get_task(task_id)
        return {"task_id": task_id, "tags": service.set_entity_tags(task_id, request.tags)}
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.get("/tags", tags=["tags"])
def list_tags(service: CoreService = Depends(get_core_service)) -> dict[str, object]:
    return {"tags": service.list_tags()}


@router.get("/people", tags=["people"])
def list_people(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    service: CoreService = Depends(get_core_service),
) -> list[dict[str, object]]:
    return service.repository.list_active(people, offset, limit)


@router.post("/people", status_code=status.HTTP_201_CREATED, tags=["people"])
def create_person(
    request: CreatePersonRequest, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return service.create_person(
            request.display_name,
            request.relationship_kind,
            request.scope,
            organization=request.organization,
            job_title=request.job_title,
            email=request.email,
            phone=request.phone,
            notes=request.notes,
        )
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.get("/people/search", tags=["people"])
def search_people(
    q: str = Query(min_length=1, max_length=300),
    limit: int = Query(default=20, ge=1, le=100),
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return {"query": q.strip(), "results": service.search_people(q, limit)}
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.get("/people/by-email", tags=["people"])
def lookup_person_by_email(
    email: str = Query(min_length=1, max_length=320),
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    """Resolve one active person by email. 404 when none match, 409 when several do."""
    try:
        return service.lookup_person_by_email(email)
    except (NotFoundError, ValidationError, ConflictError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.get("/people/{person_id}", tags=["people"])
def get_person(
    person_id: UUID,
    include_terminal: bool = Query(default=False),
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    """Full relationship view: profile plus associated tasks, projects, and waiting counts."""
    try:
        return service.person_context(person_id, include_terminal=include_terminal)
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.patch("/people/{person_id}", tags=["people"])
def update_person(
    person_id: UUID,
    request: UpdatePersonRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        changes = request.model_dump(exclude={"reason"}, exclude_unset=True)
        return service.update_person(person_id, changes, request.reason)
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.delete("/people/{person_id}", tags=["people"])
def archive_person(
    person_id: UUID,
    request: ArchiveRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return service.archive_person(person_id, request.reason)
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.put("/tasks/{task_id}/people", tags=["tasks"])
def set_task_people(
    task_id: UUID,
    request: EntityPeopleRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        applied = service.set_task_people(task_id, request.person_ids)
        return {"task_id": task_id, "person_ids": [str(person_id) for person_id in applied]}
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.put("/projects/{project_id}/people", tags=["projects"])
def set_project_people(
    project_id: UUID,
    request: EntityPeopleRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        applied = service.set_project_people(project_id, request.person_ids)
        return {"project_id": project_id, "person_ids": [str(person_id) for person_id in applied]}
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.patch("/tasks/{task_id}", tags=["tasks"])
def update_task(
    task_id: UUID,
    request: UpdateTaskRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        changes = request.model_dump(exclude={"reason"}, exclude_unset=True)
        return service.update_task(task_id, changes, request.reason)
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.delete("/tasks/{task_id}", tags=["tasks"])
def archive_task(
    task_id: UUID,
    request: ArchiveRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return service.archive_task(task_id, request.reason)
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.post("/tasks/{task_id}/complete", tags=["tasks"])
def complete_task(
    task_id: UUID, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    try:
        return service.complete_task(task_id)
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.post("/tasks/{task_id}/dependencies", status_code=status.HTTP_201_CREATED, tags=["tasks"])
def add_dependency(
    task_id: UUID,
    request: DependencyRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, str]:
    try:
        service.add_dependency(task_id, request.depends_on_task_id)
        return {"status": "created"}
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.post("/knowledge", status_code=status.HTTP_201_CREATED, tags=["knowledge"])
def create_knowledge_document(
    request: CreateKnowledgeRequest, service: KnowledgeService = Depends(get_knowledge_service)
) -> dict[str, object]:
    try:
        document = service.create_document(request.title, request.content_markdown, request.scope)
        applied = (
            service.set_entity_tags(cast(UUID, document["id"]), request.tags)
            if request.tags
            else []
        )
        return {**document, "tags": applied}
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.post("/knowledge/{document_id}/index", tags=["knowledge"])
def index_knowledge_document(
    document_id: UUID, service: KnowledgeService = Depends(get_knowledge_service)
) -> dict[str, object]:
    try:
        return service.index_document(document_id)
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.get("/knowledge", tags=["knowledge"])
def list_knowledge_documents(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    tag: str | None = Query(default=None, max_length=100),
    engine: str | None = Query(default=None, max_length=40),
    vetted: bool | None = Query(default=None),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> dict[str, object]:
    try:
        payload = service.list_documents(offset, limit, tag=tag, engine=engine, vetted=vetted)
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error
    rows = cast(list[dict[str, object]], payload["results"])
    tags_by_document = service.repository.tag_names_for_entities(
        [cast(UUID, row["id"]) for row in rows]
    )
    return {
        "results": [
            {**row, "tags": tags_by_document.get(cast(UUID, row["id"]), [])} for row in rows
        ]
    }


@router.patch("/knowledge/{document_id}", tags=["knowledge"])
def update_knowledge_document(
    document_id: UUID,
    request: UpdateKnowledgeRequest,
    service: KnowledgeService = Depends(get_knowledge_service),
) -> dict[str, object]:
    try:
        return service.update_document(
            document_id,
            request.model_dump(exclude_unset=True, exclude={"reason"}),
            request.reason,
        )
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.put("/knowledge/{document_id}/tags", tags=["knowledge"])
def set_knowledge_tags(
    document_id: UUID,
    request: EntityTagsRequest,
    service: KnowledgeService = Depends(get_knowledge_service),
) -> dict[str, object]:
    try:
        service.get_document(document_id)
        return {
            "document_id": document_id,
            "tags": service.set_entity_tags(document_id, request.tags),
        }
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.get("/knowledge/{document_id}", tags=["knowledge"])
def get_knowledge_document(
    document_id: UUID, service: KnowledgeService = Depends(get_knowledge_service)
) -> dict[str, object]:
    try:
        return {**service.get_document(document_id), "tags": service.tags_for_entity(document_id)}
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.post("/knowledge/retrieve", tags=["knowledge"])
def retrieve_knowledge(
    request: KnowledgeRetrieveRequest, service: RetrievalService = Depends(get_retrieval_service)
) -> dict[str, object]:
    try:
        return service.retrieve(
            request.query,
            mode=request.mode,
            limit=request.limit,
            graph_depth=request.graph_depth,
            include_inferred=request.include_inferred,
            minimum_confidence=request.minimum_confidence,
        )
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.post("/knowledge/search", tags=["knowledge"])
def search_knowledge(
    request: KnowledgeSearchRequest, service: KnowledgeService = Depends(get_knowledge_service)
) -> dict[str, object]:
    try:
        return service.search_documents(
            request.query,
            request.mode,
            request.limit,
            tag=request.tag,
            engine=request.engine,
            vetted=request.vetted,
        )
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.post("/imports", status_code=status.HTTP_201_CREATED, tags=["imports"])
def create_mem_import(
    request: CreateMemImportRequest,
    service: IngestionService = Depends(get_ingestion_service),
) -> dict[str, object]:
    try:
        source_path = _mem_import_path(request.source_path)
        notes = MemExportReader().read(source_path)
        result = service.import_mem_notes(source_path, notes, request.scope)
        return service.get_run(result["id"])
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.get("/imports/{run_id}", tags=["imports"])
def get_mem_import_status(
    run_id: UUID, service: IngestionService = Depends(get_ingestion_service)
) -> dict[str, object]:
    try:
        return service.get_run(run_id)
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.post("/imports/{run_id}/retry", status_code=status.HTTP_201_CREATED, tags=["imports"])
def retry_mem_import(
    run_id: UUID, service: IngestionService = Depends(get_ingestion_service)
) -> dict[str, object]:
    try:
        return service.retry_failed_run(run_id)
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.get("/inbox", tags=["inbox"])
def list_inbox(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    service: CoreService = Depends(get_core_service),
) -> list[dict[str, object]]:
    return service.repository.list_active(inbox_items, offset, limit)


@router.post("/inbox/{inbox_item_id}/process", tags=["inbox"])
def process_inbox(
    inbox_item_id: UUID,
    request: ProcessInboxRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return service.process_inbox(inbox_item_id, request.reason)
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.get("/graph/entities/{entity_id}/paths", tags=["graph"])
def graph_paths(
    entity_id: UUID,
    depth: int = Query(default=1, ge=1, le=3),
    limit: int = Query(default=20, ge=1, le=100),
    service: GraphQueryService = Depends(get_graph_query_service),
) -> dict[str, object]:
    try:
        return service.paths_from(entity_id, depth=depth, limit=limit)
    except (ConnectionError, RuntimeError) as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Graph projection is unavailable",
        ) from error


@router.post("/inbox/{inbox_item_id}/convert", tags=["inbox"])
def convert_inbox(
    inbox_item_id: UUID,
    request: ConvertInboxRequest,
    service: CoreService = Depends(get_core_service),
) -> dict[str, object]:
    try:
        return service.convert_inbox_item(
            inbox_item_id,
            title=request.title,
            project_id=request.project_id,
            area_id=request.area_id,
            due_at=request.due_at,
            estimated_minutes=request.estimated_minutes,
            importance=request.importance,
            urgency=request.urgency,
            person_ids=request.person_ids,
        )
    except (NotFoundError, ValidationError, IntegrityError) as error:
        raise _translate_error(error) from error


@router.post("/inbox", status_code=status.HTTP_201_CREATED, tags=["inbox"])
def capture_inbox(
    request: CaptureInboxRequest, service: CoreService = Depends(get_core_service)
) -> dict[str, object]:
    return service.capture_inbox(request.captured_text, request.scope)
