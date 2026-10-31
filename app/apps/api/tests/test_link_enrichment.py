from __future__ import annotations

import socket
from uuid import UUID, uuid4

import pytest

from personal_assistant_api.core import inbox_items
from personal_assistant_api.link_enrichment import (
    FetchedPage,
    FetchError,
    LinkEnrichmentService,
    assert_public_url,
    normalize_url,
)
from tests.test_core_service import RecordingRepository


def _resolve_to(monkeypatch: pytest.MonkeyPatch, address: str) -> None:
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **k: [(socket.AF_INET, 1, 6, "", (address, 443))]
    )


@pytest.mark.parametrize(
    "address", ["127.0.0.1", "169.254.169.254", "10.0.0.5", "172.18.0.2", "100.91.231.82"]
)
def test_private_and_metadata_addresses_are_refused(
    monkeypatch: pytest.MonkeyPatch, address: str
) -> None:
    _resolve_to(monkeypatch, address)
    with pytest.raises(FetchError) as error:
        assert_public_url("https://sneaky.example/")
    assert error.value.permanent is True


def test_public_addresses_and_only_http_schemes_are_allowed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _resolve_to(monkeypatch, "93.184.215.14")
    assert_public_url("https://example.com/a")
    with pytest.raises(FetchError):
        assert_public_url("file:///etc/passwd")


class Knowledge:
    def __init__(self) -> None:
        self.created: list[dict[str, object]] = []
        self.summaries: list[tuple[UUID, str, str]] = []

    def create_document(self, title, content, scope, *, source_item_id=None, document_type="NOTE"):
        document = {
            "id": uuid4(),
            "title": title,
            "content": content,
            "scope": scope,
            "source_item_id": source_item_id,
            "document_type": document_type,
        }
        self.created.append(document)
        return document

    def set_summary(self, document_id: UUID, summary: str, model: str) -> None:
        self.summaries.append((document_id, summary, model))


class Fetcher:
    def __init__(self, error: FetchError | None = None) -> None:
        self.error = error

    def fetch(self, url: str) -> FetchedPage:
        if self.error:
            raise self.error
        return FetchedPage(url + "?final", "<html>…</html>")


class Model:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    def complete_json(self, system: str, user: str, *, max_tokens: int = 600, **kwargs):
        if self.fail:
            raise RuntimeError("429")
        return {"summary": "A page about things."}, "qwen/test"


class LinkRepo(RecordingRepository):
    def __init__(self) -> None:
        super().__init__()
        self.existing: str | None = None
        self.lookups: list[tuple[str, list[str]]] = []

    def existing_page_document(self, normalized_url: str, raw_urls: list[str]) -> str | None:
        self.lookups.append((normalized_url, raw_urls))
        return self.existing


def _setup(fetcher: Fetcher, model: Model | None = None):
    repository = LinkRepo()
    item_id, source_id = uuid4(), uuid4()
    repository.rows["entities"][item_id] = {"id": item_id, "scope": "WORK", "archived_at": None}
    repository.rows["inbox_items"][item_id] = {
        "id": item_id,
        "status": "UNPROCESSED",
        "captured_text": "https://e.com/a",
        "source_item_id": source_id,
        "metadata": {"url": "https://e.com/a"},
    }
    knowledge = Knowledge()
    service = LinkEnrichmentService(
        repository, knowledge, fetcher, model, extractor=lambda html, url: ("Title", "Body text")
    )
    return service, repository, knowledge, item_id, source_id


def test_enrich_stores_webpage_document_with_provenance_and_summary() -> None:
    service, repository, knowledge, item_id, source_id = _setup(Fetcher(), Model())

    result = service.enrich(item_id)

    (document,) = knowledge.created
    assert document["document_type"] == "WEBPAGE"
    assert document["source_item_id"] == source_id
    assert (document["title"], document["content"]) == ("Title", "Body text")
    assert str(document["scope"]) == "WORK"
    assert knowledge.summaries == [(document["id"], "A page about things.", "qwen/test")]
    link = repository.rows[inbox_items.name][item_id]["metadata"]["link"]
    assert link["status"] == "done" and link["document_id"] == str(document["id"])
    assert link["final_url"] == "https://e.com/a?final"
    assert result["status"] == "done"
    assert repository.rows[inbox_items.name][item_id]["status"] == "UNPROCESSED"


def test_summary_failure_still_keeps_the_document() -> None:
    service, repository, knowledge, item_id, _ = _setup(Fetcher(), Model(fail=True))

    service.enrich(item_id)

    assert len(knowledge.created) == 1 and knowledge.summaries == []
    assert repository.rows[inbox_items.name][item_id]["metadata"]["link"]["status"] == "done"


def test_transient_failures_retry_then_fail_while_permanent_fail_at_once() -> None:
    service, repository, knowledge, item_id, _ = _setup(Fetcher(FetchError("x", permanent=False)))

    statuses = [service.enrich(item_id)["status"] for _ in range(3)]

    assert statuses == ["retry", "retry", "failed"]
    assert knowledge.created == []
    permanent, repo2, _, item2, _ = _setup(Fetcher(FetchError("HTTP 404", permanent=True)))
    assert permanent.enrich(item2)["status"] == "failed"
    assert repo2.rows[inbox_items.name][item2]["metadata"]["url"] == "https://e.com/a"


def test_normalize_url_drops_tracking_fragments_and_trailing_slash() -> None:
    assert (
        normalize_url("HTTPS://GitHub.com/a/b/?utm_source=x&id=1&fbclid=z#readme")
        == "https://github.com/a/b?id=1"
    )
    assert normalize_url("https://e.com/") == "https://e.com"


def test_already_saved_link_reuses_the_document_without_fetching() -> None:
    fetcher = Fetcher(FetchError("must not fetch", permanent=True))
    service, repository, knowledge, item_id, _ = _setup(fetcher, Model())
    repository.existing = "doc-1"

    result = service.enrich(item_id)

    assert result["status"] == "done" and result["document_id"] == "doc-1"
    assert result["deduplicated"] is True
    assert knowledge.created == [] and knowledge.summaries == []
    assert repository.lookups == [("https://e.com/a", ["https://e.com/a", "https://e.com/a"])]
    link = repository.rows[inbox_items.name][item_id]["metadata"]["link"]
    assert link["normalized_url"] == "https://e.com/a"


def test_fresh_links_record_their_normalized_url() -> None:
    service, repository, _, item_id, _ = _setup(Fetcher(), Model())

    service.enrich(item_id)

    assert repository.rows[inbox_items.name][item_id]["metadata"]["link"]["normalized_url"] == (
        "https://e.com/a"
    )
