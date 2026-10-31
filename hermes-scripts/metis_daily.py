"""Host-side client for Metis daily notes and reference docs (Metis is the only knowledge base).

Used by the Daily View generator, the daily-view dashboard plugin and the mobile portal. Each
call runs ``personal_assistant_api.daily_notes`` inside the api container, so writes go through
the Metis service layer (chunks, embeddings, audit) exactly like the MCP tools.
"""

from __future__ import annotations

import json
import subprocess

API_CONTAINER = "personal-assistant-design-api-1"


class MetisError(RuntimeError):
    pass


def call(op: str, actor: str = "daily-view", **args: object) -> object:
    completed = subprocess.run(
        [
            "docker", "exec", "-i", API_CONTAINER, "uv", "run", "--no-sync", "python", "-W",
            "ignore", "-m", "personal_assistant_api.daily_notes",
        ],
        input=json.dumps({"op": op, "actor": actor, **args}),
        capture_output=True,
        text=True,
        timeout=180,
    )
    lines = completed.stdout.strip().splitlines()
    if completed.returncode != 0 or not lines:
        raise MetisError(f"daily_notes {op} failed: {completed.stderr.strip()[-300:]}")
    reply = json.loads(lines[-1])
    if not reply.get("ok"):
        raise MetisError(str(reply.get("error")))
    return reply["result"]


def get_note(day: str) -> str | None:
    """Markdown of a day's note, or None if it does not exist yet."""
    note = call("get", date=day)
    return str(note["markdown"]) if note else None


def put_note(day: str, markdown: str, actor: str = "daily-view") -> dict:
    return call("put", actor=actor, date=day, markdown=markdown)  # type: ignore[return-value]


def note_dates() -> list[str]:
    return list(call("dates"))  # type: ignore[arg-type]


def append_notes(day: str, line: str, actor: str = "daily-view") -> dict:
    return call("append_notes", actor=actor, date=day, line=line)  # type: ignore[return-value]


def reference(title: str) -> str | None:
    """Markdown of a reference document by exact title (e.g. the quiz bank), or None."""
    document = call("get_reference", title=title)
    return str(document["markdown"]) if document else None


def kb_search(query: str, limit: int = 60) -> list[dict]:
    return list(call("kb_search", q=query, limit=limit))  # type: ignore[arg-type]


def kb_get(document_id: str) -> dict:
    return call("kb_get", id=document_id)  # type: ignore[return-value]


class MetisNote:
    """Path-like handle for one day's note (``exists``/``read_text``/``write_text``).

    Lets file-oriented code (dashboard plugin, mobile portal) keep its logic while the note
    lives in Metis. Reads are cached per handle; a failed read raises instead of looking empty,
    so a caller can never mistake an outage for a missing note and overwrite it.
    """

    def __init__(self, day: str, actor: str) -> None:
        self.day = day
        self.stem = day
        self.name = f"{day}.md"
        self.actor = actor
        self._loaded = False
        self._text: str | None = None

    def _load(self) -> str | None:
        if not self._loaded:
            self._text = get_note(self.day)
            self._loaded = True
        return self._text

    def exists(self) -> bool:
        return self._load() is not None

    def read_text(self, encoding: str = "utf-8", errors: str | None = None) -> str:
        text = self._load()
        if text is None:
            raise FileNotFoundError(f"No daily note for {self.day} in Metis")
        return text

    def write_text(self, data: str, encoding: str = "utf-8") -> int:
        put_note(self.day, data, actor=self.actor)
        self._text, self._loaded = data, True
        return len(data)

    def __str__(self) -> str:
        return f"metis:daily/{self.day}"
