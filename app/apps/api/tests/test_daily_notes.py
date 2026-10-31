from __future__ import annotations

from datetime import date

import pytest

from personal_assistant_api.core import ValidationError
from personal_assistant_api.daily_notes import (
    append_to_notes,
    classify,
    daily_title,
    handle,
    parse_frontmatter,
)

NOTE = """# Daily View — Tuesday, September 29, 2026

## 🎯 Priorities

- [ ] Ship it

## 📝 Notes

- [ ] call Dale

## 📅 Meetings

- 09:00 Standup
"""


def test_append_goes_to_the_end_of_the_notes_section_only() -> None:
    updated = append_to_notes(NOTE, "- handwritten: renew registration")

    notes = updated.split("## 📝 Notes")[1].split("## 📅 Meetings")[0]
    assert notes.strip().splitlines() == ["- [ ] call Dale", "- handwritten: renew registration"]
    assert updated.endswith("## 📅 Meetings\n\n- 09:00 Standup\n")
    assert "- [ ] Ship it" in updated


def test_append_creates_a_notes_section_when_missing() -> None:
    assert append_to_notes("# Day\n", "- x").endswith("## 📝 Notes\n\n- x\n")


def test_daily_files_become_daily_notes_and_derived_files_are_skipped() -> None:
    shape = classify("daily/2026-09-29.md", NOTE)

    assert shape == {
        "document_type": "DAILY",
        "title": "Daily View — Tuesday, September 29, 2026",
        "daily_date": "2026-09-29",
        "tags": ["daily-view"],
    }
    assert classify("daily/latest.md", NOTE) is None
    assert classify("daily/latest.html", "<html>") is None


def test_reference_files_take_frontmatter_title_and_folder_tags() -> None:
    adr = (
        "---\ntype: decision\ntitle: Knowledge lives in git as interlinked markdown\n"
        "---\n\n# 0001\n"
    )

    assert classify("decisions/0001-knowledge.md", adr) == {
        "document_type": "REFERENCE",
        "title": "Knowledge lives in git as interlinked markdown",
        "tags": ["knowledge-import", "adr"],
    }
    curriculum = classify("domains/ai-engineering/curriculum.md", "# AI Engineering Sprint\n")
    assert curriculum["title"] == "AI Engineering Sprint"
    assert curriculum["tags"] == ["knowledge-import", "domain", "ai-engineering", "curriculum"]
    assert "quiz-bank" in classify("daily/quiz-bank.md", "# Skill-Builder Quiz Bank\n")["tags"]


def test_parse_frontmatter() -> None:
    fields, body = parse_frontmatter(
        "---\ntype: index\ntitle: 'Knowledge Index'\n---\n# Knowledge Index\n"
    )

    assert fields == {"type": "index", "title": "Knowledge Index"}
    assert body == "# Knowledge Index\n"
    assert parse_frontmatter("# No frontmatter\n") == ({}, "# No frontmatter\n")


def test_daily_title() -> None:
    assert daily_title(date(2026, 10, 1)) == "Daily View — Thursday, October 1, 2026"


class FakeDaily:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def get(self, day):
        self.calls.append(("get", day))
        return None

    def put(self, day, markdown):
        self.calls.append(("put", day, markdown))
        return {"created": True}

    def append_notes(self, day, line):
        self.calls.append(("append", day, line))

    def dates(self):
        return ["2026-09-30"]

    def get_reference(self, title):
        return {"title": title}

    def import_file(self, path, body):
        return "created"

    def kb_search(self, q, limit):
        return [{"q": q, "limit": limit}]

    def kb_get(self, document_id):
        return {"id": document_id}


def test_bridge_dispatches_ops_and_validates_dates() -> None:
    service = FakeDaily()

    handle(service, {"op": "put", "date": "2026-09-30", "markdown": "# x"})
    handle(service, {"op": "append_notes", "date": "2026-09-30", "line": "- y"})
    assert handle(service, {"op": "dates"}) == ["2026-09-30"]
    assert handle(service, {"op": "import", "files": {"b.md": "", "a.md": ""}}) == {
        "a.md": "created",
        "b.md": "created",
    }
    assert service.calls == [
        ("put", date(2026, 9, 30), "# x"),
        ("append", date(2026, 9, 30), "- y"),
    ]
    with pytest.raises(ValidationError):
        handle(service, {"op": "get", "date": "yesterday"})
    with pytest.raises(ValidationError):
        handle(service, {"op": "rm -rf"})


def test_bridge_knowledge_browser_ops() -> None:
    service = FakeDaily()

    assert handle(service, {"op": "kb_search", "q": "curriculum"}) == [
        {"q": "curriculum", "limit": 60}
    ]
    document_id = "b88ba7ca-e3dd-4782-b336-16c9916e88ad"
    assert str(handle(service, {"op": "kb_get", "id": document_id})["id"]) == document_id
    with pytest.raises(ValidationError):
        handle(service, {"op": "kb_get", "id": "../../etc/passwd"})
