"""Background capture processing: Discord #capture polling, link enrichment, image description,
and triage proposals.

Each item is processed and committed on its own session, so one failure never loses completed
work; failed items are skipped until the next idle cycle. Nothing here files a capture — triage
only creates proposals that the owner approves.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable
from typing import Protocol
from uuid import UUID

from sqlalchemy.orm import Session

from personal_assistant_api.attachment_store import attachment_store_from_environment
from personal_assistant_api.capture_service import CaptureRepository, CaptureService
from personal_assistant_api.core import AuditActor
from personal_assistant_api.database import session_factory
from personal_assistant_api.discord_capture import (
    DiscordCapturePoller,
    DiscordRestApi,
    config_from_environment,
)
from personal_assistant_api.email_capture import EmailCapturePoller, ImapMailbox
from personal_assistant_api.email_capture import (
    config_from_environment as email_config_from_environment,
)
from personal_assistant_api.embeddings import OpenAIEmbeddingProvider
from personal_assistant_api.entity_extraction import EntityExtractionJob
from personal_assistant_api.gmail_capture import (
    GmailApi,
    GmailLabelMailbox,
    gmail_config_from_environment,
)
from personal_assistant_api.knowledge_service import KnowledgeRepository, KnowledgeService
from personal_assistant_api.link_enrichment import (
    LinkEnrichmentService,
    LinkRepository,
    PublicPageFetcher,
)
from personal_assistant_api.llm import (
    chat_model_from_environment,
    escalation_model_from_environment,
    vision_model_from_environment,
)
from personal_assistant_api.llm_log import database_recorder
from personal_assistant_api.meeting_prep import MeetingPrepService
from personal_assistant_api.meetings import MeetingRepository, MeetingService
from personal_assistant_api.nudges import NudgeService
from personal_assistant_api.proposal_push import ProposalPushService, action_secret
from personal_assistant_api.triage_service import TriageRepository, TriageService
from personal_assistant_api.vision_service import VisionRepository, VisionService

logger = logging.getLogger(__name__)

_ACTOR = AuditActor("SYSTEM", "capture-worker")


class SweepService(Protocol):
    def pending(self, limit: int, exclude: set[UUID]) -> list[UUID]: ...


def run_sweep[S: SweepService](
    session_provider: Callable[[], Session],
    service_factory: Callable[[Session], S],
    process: Callable[[S, UUID], object],
    *,
    limit: int,
    skip: set[UUID],
) -> dict[str, int]:
    """Process up to ``limit`` pending items, one committed session each."""
    session = session_provider()
    try:
        pending = service_factory(session).pending(limit, skip)
    finally:
        session.close()
    processed = failed = 0
    for item_id in pending:
        session = session_provider()
        try:
            process(service_factory(session), item_id)
            session.commit()
            processed += 1
        except Exception:
            session.rollback()
            skip.add(item_id)
            failed += 1
            logger.exception("Capture processing failed for inbox item %s", item_id)
        finally:
            session.close()
    return {"processed": processed, "failed": failed}


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    recorder = database_recorder()
    chat_model = chat_model_from_environment(os.environ, recorder)
    escalation_model = escalation_model_from_environment(os.environ, recorder)
    openai_api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    embedder = OpenAIEmbeddingProvider(openai_api_key) if openai_api_key else None
    if chat_model is None:
        logger.warning("OPENROUTER_API_KEY is not set; links get no summaries and no triage runs")
    fetcher = PublicPageFetcher()

    def link_service(session: Session) -> LinkEnrichmentService:
        return LinkEnrichmentService(
            LinkRepository(session),
            KnowledgeService(KnowledgeRepository(session), actor=_ACTOR),
            fetcher,
            chat_model,
        )

    def knowledge_service(session: Session) -> KnowledgeService:
        return KnowledgeService(KnowledgeRepository(session), actor=_ACTOR, chat_model=chat_model)

    def triage_service(session: Session) -> TriageService:
        return TriageService(
            TriageRepository(session),
            actor=_ACTOR,
            knowledge=KnowledgeService(KnowledgeRepository(session), actor=_ACTOR),
            chat_model=chat_model,
            embedder=embedder,
            escalation_model=escalation_model,
        )

    store = attachment_store_from_environment(os.environ)

    def run_capture(action: Callable[[CaptureService], object]) -> object:
        session = session_factory()()
        try:
            result = action(
                CaptureService(
                    CaptureRepository(session),
                    actor=AuditActor("CAPTURE", "discord"),
                    attachment_store=store,
                )
            )
            session.commit()
            return result
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    vision_model = vision_model_from_environment(os.environ, recorder)

    def meeting_service(session: Session) -> MeetingService:
        assert chat_model is not None
        return MeetingService(
            MeetingRepository(session),
            CaptureRepository(session),
            store,
            chat_model,
            openai_api_key,
            os.environ.get("TRANSCRIBE_MODEL", "gpt-4o-mini-transcribe"),
            recorder,
        )

    def entity_job(session: Session) -> EntityExtractionJob:
        assert chat_model is not None
        return EntityExtractionJob(session, chat_model)

    class _EmailCommitments:  # adapts MeetingService's email sweep to the sweep protocol
        def __init__(self, session: Session) -> None:
            self.service = meeting_service(session)

        def pending(self, limit: int, exclude: set[UUID]) -> list[UUID]:
            return self.service.pending_emails(limit, exclude)

    class _ExampleEmbeddings:
        def __init__(self, session: Session) -> None:
            self.service = triage_service(session)

        def pending(self, limit: int, exclude: set[UUID]) -> list[UUID]:
            return self.service.pending_example_embeddings(limit, exclude)

    class _Summaries:
        def __init__(self, session: Session) -> None:
            self.service = knowledge_service(session)

        def pending(self, limit: int, exclude: set[UUID]) -> list[UUID]:
            return self.service.pending_summaries(limit, exclude)

    backfills_enabled = os.environ.get("KNOWLEDGE_BACKFILLS", "on").strip().lower() != "off"
    prep_enabled = os.environ.get("MEETING_PREP", "on").strip().lower() != "off"
    discord_token = os.environ.get("DISCORD_BOT_TOKEN", "").strip()

    def prep_service(session: Session) -> MeetingPrepService:
        assert chat_model is not None
        return MeetingPrepService(
            session, chat_model, NudgeService.from_environment(session, os.environ)
        )

    push_topic = os.environ.get("NTFY_TOPIC", "").strip()
    push_base_url = os.environ.get("PROPOSAL_ACTION_BASE_URL", "").strip()
    push_secret = action_secret(os.environ)

    def push_service(session: Session) -> ProposalPushService:
        assert push_secret is not None
        return ProposalPushService(session, push_topic, push_base_url, push_secret)

    if not (push_topic and push_base_url and push_secret):
        logger.info("Phone push for proposals is not configured")

    vision_service: Callable[[Session], VisionService] | None = None
    if store is not None and vision_model is not None:
        image_store, image_model = store, vision_model

        def vision_service(session: Session) -> VisionService:
            return VisionService(
                VisionRepository(session), actor=_ACTOR, store=image_store, model=image_model
            )

    else:
        logger.warning(
            "Image description disabled (needs CAPTURE_S3_BUCKET and OPENROUTER_API_KEY)"
        )

    discord = config_from_environment(os.environ)
    poller = (
        DiscordCapturePoller(discord, DiscordRestApi(discord.token), run_capture)
        if discord
        else None
    )
    if poller is None:
        logger.info("Discord #capture polling is not configured")
    email_poller: EmailCapturePoller | None = None
    gmail = gmail_config_from_environment(os.environ)
    email = email_config_from_environment(os.environ)
    if gmail is not None:
        gmail_config, token_file, label = gmail
        gmail_api = GmailApi(token_file)
        email_poller = EmailCapturePoller(
            gmail_config, lambda: GmailLabelMailbox(gmail_api, label), run_capture
        )
        logger.info("Email capture: Gmail label %r on %s", label, gmail_api.account)
    elif email is not None:
        imap_config = email
        email_poller = EmailCapturePoller(
            imap_config, lambda: ImapMailbox(imap_config), run_capture
        )
    if email_poller is None:
        logger.info("Email capture is not configured")
    email_every_seconds = 60
    last_email_poll = 0.0

    idle_seconds = 10
    retry_failed_every = 30  # idle ticks (~5 minutes) before failed items are retried
    idle_ticks = 0
    skip: set[UUID] = set()
    while True:
        if poller is not None:
            try:
                captured = poller.poll()
                if captured:
                    logger.info("Discord capture: %s message(s)", captured)
            except Exception:
                logger.exception("Discord poll failed")
        if email_poller is not None and time.monotonic() - last_email_poll >= email_every_seconds:
            last_email_poll = time.monotonic()
            try:
                emailed = email_poller.poll()
                if emailed:
                    logger.info("Email capture: %s message(s)", emailed)
            except Exception:
                logger.exception("Email poll failed")
        sessions = session_factory()
        links = run_sweep(sessions, link_service, LinkEnrichmentService.enrich, limit=5, skip=skip)
        images = {"processed": 0, "failed": 0}
        if vision_service is not None:
            images = run_sweep(sessions, vision_service, VisionService.describe, limit=5, skip=skip)
        empty = {"processed": 0, "failed": 0}
        audio = email_items = triage = examples = summaries = entities = prep = pushes = empty
        if chat_model is not None and prep_enabled and discord_token:
            prep = run_sweep(sessions, prep_service, MeetingPrepService.prepare, limit=3, skip=skip)
        if chat_model is not None:
            if store is not None and openai_api_key:
                audio = run_sweep(
                    sessions, meeting_service, MeetingService.transcribe, limit=1, skip=skip
                )
            email_items = run_sweep(
                sessions,
                _EmailCommitments,
                lambda adapter, item_id: adapter.service.extract_email_commitments(item_id),
                limit=3,
                skip=skip,
            )
            triage = run_sweep(sessions, triage_service, TriageService.propose, limit=5, skip=skip)
            if push_topic and push_base_url and push_secret:
                pushes = run_sweep(
                    sessions, push_service, ProposalPushService.push, limit=5, skip=skip
                )
            if embedder is not None:
                examples = run_sweep(
                    sessions,
                    _ExampleEmbeddings,
                    lambda adapter, item_id: adapter.service.embed_example(item_id),
                    limit=10,
                    skip=skip,
                )
            if backfills_enabled:  # slow background work over the whole knowledge base
                summaries = run_sweep(
                    sessions,
                    _Summaries,
                    lambda adapter, doc_id: adapter.service.summarize_document(doc_id),
                    limit=3,
                    skip=skip,
                )
                entities = run_sweep(
                    sessions, entity_job, EntityExtractionJob.extract, limit=3, skip=skip
                )
        sweeps = {
            "links": links,
            "images": images,
            "audio": audio,
            "emails": email_items,
            "triage": triage,
            "pushes": pushes,
            "examples": examples,
            "summaries": summaries,
            "entities": entities,
            "prep": prep,
        }
        active = {
            name: sweep for name, sweep in sweeps.items() if sweep["processed"] or sweep["failed"]
        }
        if active:
            logger.info("Capture sweep: %s", active)
        if not any(sweep["processed"] for sweep in sweeps.values()):
            idle_ticks += 1
            if idle_ticks % retry_failed_every == 0:
                skip.clear()
            time.sleep(idle_seconds)


if __name__ == "__main__":
    main()
