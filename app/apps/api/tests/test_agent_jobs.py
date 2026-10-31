from __future__ import annotations

import asyncio
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from personal_assistant_api.agent_api import get_agent_service
from personal_assistant_api.agent_jobs import AgentJobService, agent_jobs
from personal_assistant_api.core import AuditActor, ValidationError
from personal_assistant_api.main import app
from personal_assistant_api.mcp_server import READ_ONLY_TOOL_NAMES, build_server
from tests.test_core_service import RecordingRepository

TOKEN = "r" * 40


class JobRepo(RecordingRepository):
    def claim_next(self):
        for job in self.rows[agent_jobs.name].values():
            if job["status"] == "QUEUED":
                job["status"] = "RUNNING"
                job["attempts"] += 1
                return dict(job)
        return None

    def recent(self, limit):
        return list(self.rows[agent_jobs.name].values())[:limit]

    def replace_document_chunks(self, document_id, chunks):
        pass


def _service() -> tuple[AgentJobService, JobRepo]:
    repository = JobRepo()
    return AgentJobService(repository, AuditActor("HERMES", "t")), repository


def test_enqueue_claim_complete_files_a_tagged_document() -> None:
    service, repository = _service()
    queued = service.enqueue("research", "Compare pgvector and Qdrant", {})
    job = service.claim()

    done = service.complete(
        UUID(str(job["id"])),
        title="pgvector vs Qdrant",
        markdown="# pgvector vs Qdrant\n\nFindings",
        usage={"num_turns": 4},
    )

    stored = repository.rows[agent_jobs.name][queued["job_id"]]
    assert stored["status"] == "DONE" and stored["result_document_id"] == done["document_id"]
    document = repository.rows["knowledge_documents"][done["document_id"]]
    assert document["document_type"] == "RESEARCH"
    assert "Produced by Claude via Metis agent job" in document["content_markdown"]
    assert repository.tag_names_for_entity(done["document_id"]) == ["research"]


def test_failures_retry_once_then_fail_and_bad_input_is_refused() -> None:
    service, repository = _service()
    queued = service.enqueue("deep", "Summarize my Q3 notes")
    job_id = queued["job_id"]

    service.claim()
    assert service.fail(job_id, "timeout")["status"] == "QUEUED"
    service.claim()
    assert service.fail(job_id, "timeout")["status"] == "FAILED"
    with pytest.raises(ValidationError):
        service.enqueue("delete-everything", "x")
    with pytest.raises(ValidationError):
        service.complete(job_id, title="t", markdown="m")  # not running any more


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AGENT_RUNNER_TOKEN", TOKEN)
    service, _ = _service()
    app.dependency_overrides[get_agent_service] = lambda: service
    try:
        yield TestClient(app), service
    finally:
        app.dependency_overrides.clear()


def test_runner_api_requires_its_token_and_returns_204_when_idle(client) -> None:
    test_client, service = client
    auth = {"Authorization": f"Bearer {TOKEN}"}

    assert test_client.post("/agent/v1/claim").status_code == 401
    assert test_client.post("/agent/v1/claim", headers=auth).status_code == 204
    service.enqueue("research", "topic")
    claimed = test_client.post("/agent/v1/claim", headers=auth).json()
    assert claimed["kind"] == "research"
    done = test_client.post(
        f"/agent/v1/jobs/{claimed['id']}/complete",
        headers=auth,
        json={"title": "T", "markdown": "# T\n\nbody"},
    )
    assert done.status_code == 200
    again = test_client.post(
        f"/agent/v1/jobs/{claimed['id']}/complete",
        headers=auth,
        json={"title": "T", "markdown": "x"},
    )
    assert again.status_code == 409
    assert (
        test_client.post(
            f"/agent/v1/jobs/{uuid4()}/fail", headers=auth, json={"error": "e"}
        ).status_code
        == 404
    )


def test_read_only_mcp_server_exposes_no_write_tools() -> None:
    names = {tool.name for tool in asyncio.run(build_server(read_only=True).list_tools())}

    assert names == set(READ_ONLY_TOOL_NAMES)
    for write_tool in (
        "assistant.inbox.approve",
        "assistant.task.create",
        "assistant.capture",
        "assistant.knowledge.update",
        "assistant.agent.delegate",
    ):
        assert write_tool not in names
