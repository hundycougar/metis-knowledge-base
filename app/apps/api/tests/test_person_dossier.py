from __future__ import annotations

import re
from uuid import uuid4

import pytest

from personal_assistant_api.core import ValidationError
from personal_assistant_api.person_dossier import (
    PersonDossierService,
    alias_pattern,
    aliases_of,
    default_aliases,
    owner_names,
)


def test_default_aliases_are_full_and_first_name_normalised() -> None:
    assert default_aliases("  George   Georgakopoulos ") == ["george georgakopoulos", "george"]
    assert default_aliases("Heidi") == ["heidi"]


def test_stored_aliases_replace_defaults_but_keep_the_display_name() -> None:
    person = {"display_name": "George Georgakopoulos", "metadata": {"aliases": ["G", "Georgie"]}}
    assert aliases_of(person) == ["george georgakopoulos", "g", "georgie"]
    assert aliases_of({"display_name": "Dale Smith", "metadata": {}}) == ["dale smith", "dale"]


def test_alias_pattern_matches_whole_words_only() -> None:
    # PostgreSQL \m/\M are word boundaries; check the same idea with Python's \b.
    pattern = alias_pattern(["george", "george georgakopoulos"])
    python = pattern.replace(r"\m", r"\b").replace(r"\M", r"\b")
    assert re.search(python, "Met George about WFM", re.IGNORECASE)
    assert not re.search(python, "Georgetown campus", re.IGNORECASE)
    assert pattern.startswith(r"\m(") and pattern.endswith(r")\M")


def test_owner_is_never_a_suggestion(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OWNER_NAMES", raising=False)
    assert owner_names() == {"james", "james dolence"}
    monkeypatch.setenv("OWNER_NAMES", "James, JD ")
    assert owner_names() == {"james", "jd"}


class FakeChat:
    def __init__(self, brief: str) -> None:
        self.brief = brief
        self.calls: list[dict] = []

    def complete_json(self, system: str, user: str, **kwargs):
        self.calls.append({"system": system, "user": user, **kwargs})
        return {"brief": self.brief}, "deepseek/test"


def _service(chat: FakeChat | None) -> tuple[PersonDossierService, dict, list]:
    service = PersonDossierService.__new__(PersonDossierService)
    service.chat_model = chat
    person_id = uuid4()
    person = {"id": person_id, "display_name": "Dale Smith", "metadata": {"aliases": ["dale"]}}
    updates: list = []
    service.dossier = lambda pid: {
        "person": person,
        "decisions": [{"statement": "Dale approved the WFM pilot"}],
        "recent_notes": [{"title": "WFM Pilot Alignment"}],
        "brief": None,
    }
    service.get_person = lambda pid: person
    service.repository = type("Repo", (), {"update": lambda self, t, i, v: updates.append(v)})()
    service._audit = lambda *args, **kwargs: updates.append(("audit", args[1]))
    return service, person, updates


def test_brief_is_generated_from_the_dossier_and_cached_with_provenance() -> None:
    chat = FakeChat("**Who** — Dale runs WFM.\n- Approved the pilot")
    service, person, updates = _service(chat)

    brief = service.generate_brief(person["id"])

    assert brief["model"] == "deepseek/test" and brief["prompt_version"] == "person-brief-v1"
    assert "Dale approved the WFM pilot" in chat.calls[0]["user"]
    assert "WFM Pilot Alignment" in chat.calls[0]["user"]  # titles only, not note bodies
    assert chat.calls[0]["purpose"] == "person.brief"
    stored = updates[0]["metadata"]
    assert stored["aliases"] == ["dale"] and stored["brief"]["markdown"].startswith("**Who**")
    assert ("audit", "person.brief_generated") in updates


def test_brief_needs_a_model_and_a_non_empty_answer() -> None:
    service, person, _ = _service(None)
    with pytest.raises(ValidationError):
        service.generate_brief(person["id"])
    service, person, _ = _service(FakeChat("   "))
    with pytest.raises(ValidationError):
        service.generate_brief(person["id"])
