"""Personal Assistant Harness views and actions for the Metis UI.

Reads query canonical PostgreSQL directly: ADR-009 permits bypassing the application
service layer where that is the simpler correct implementation, and a read cannot damage
canonical state. Writes never do that. They call ``harness_ops.py``, which uses the same
application services as the REST API and MCP tools, so validation, chunking, provenance
and the audit event all happen normally. The request supplies only an op name and
arguments against a fixed whitelist, never code.

Two transports, chosen with ``METIS_PLUGIN_BACKEND``:

- ``docker`` (default, the Hermes dashboard on the host): ``docker exec`` into the
  Postgres container for reads, and a warm ``harness_ops.py --serve`` in the api container
  for writes. Left in place so that dashboard can still be started.
- ``inprocess`` (the standalone Metis UI): the same SQL over ``DATABASE_URL``, and
  ``harness_ops.run`` in this process. No docker and no hermes-agent package.
"""

from __future__ import annotations

import json
import os
import re
import select
import subprocess
import threading
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()

_REPO = Path("/home/ubuntu/personal-assistant-design")
_PG = "personal-assistant-design-postgres-1"
_API = "personal-assistant-design-api-1"
_OPS_LOCAL = Path(__file__).resolve().parent / "harness_ops.py"
_OPS_REMOTE = "/tmp/harness_ops.py"
_UUID = re.compile(r"^[0-9a-fA-F-]{36}$")


def _credentials() -> tuple[str, str]:
    user, database = "assistant", "assistant"
    env_file = _REPO / ".env.production"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.startswith("POSTGRES_USER="):
                user = line.split("=", 1)[1].strip()
            elif line.startswith("POSTGRES_DB="):
                database = line.split("=", 1)[1].strip()
    return user, database


def _backend() -> str:
    return os.environ.get("METIS_PLUGIN_BACKEND", "docker").strip().lower()


def _database_dsn() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise HTTPException(503, "DATABASE_URL is not configured")
    prefix = "postgresql+psycopg://"
    if url.startswith(prefix):
        url = "postgresql://" + url[len(prefix):]
    return url


def _query_json_database(sql: str) -> object:
    """The same SQL the docker path sent to psql, over a direct connection.

    psycopg treats ``%`` as a placeholder, and these statements already contain
    ``ILIKE '%…%'`` literals, so every percent sign is escaped first.
    """
    import psycopg

    try:
        with psycopg.connect(_database_dsn(), connect_timeout=5) as conn:
            conn.execute("set statement_timeout = '25s'")
            row = conn.execute(sql.replace("%", "%%")).fetchone()
    except HTTPException:
        raise
    except Exception as error:
        message = str(error).lower()
        if "timeout" in message or "querycanceled" in type(error).__name__.lower():
            raise HTTPException(504, "the harness database did not respond in time") from error
        raise HTTPException(502, "the harness database rejected the read") from error
    if row is None or row[0] is None:
        return None
    value = row[0]
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError as error:
            raise HTTPException(502, "the harness database rejected the read") from error
    return value


def _query_json_docker(sql: str) -> object:
    user, database = _credentials()
    try:
        result = subprocess.run(
            ["docker", "exec", "-i", _PG, "psql", "-U", user, "-d", database, "-tAc", sql],
            capture_output=True, text=True, timeout=25, check=False,
        )
    except FileNotFoundError as error:
        raise HTTPException(503, "docker is unavailable to the dashboard process") from error
    except subprocess.TimeoutExpired as error:
        raise HTTPException(504, "the harness database did not respond in time") from error
    if result.returncode != 0:
        raise HTTPException(502, "the harness database rejected the read")
    payload = result.stdout.strip()
    return json.loads(payload) if payload else None


def _query_json(sql: str) -> object:
    if _backend() == "inprocess":
        return _query_json_database(sql)
    return _query_json_docker(sql)


_REPLY_MARK = "@@harness-reply@@ "


class _WorkerExited(Exception):
    pass


class _WarmOps:
    """One long-lived ``harness_ops.py --serve`` process in the api container.

    A cold run spends ~2.5 s importing the application before doing any work; the warm
    process pays that once. One command at a time: when it is busy (a slow op such as
    embedding or an AI brief), callers fall back to a cold run instead of queueing.
    """

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.proc: subprocess.Popen | None = None
        self.buffer = b""

    def _start(self) -> None:
        subprocess.run(
            ["docker", "cp", str(_OPS_LOCAL), f"{_API}:{_OPS_REMOTE}"],
            capture_output=True, timeout=25, check=True,
        )
        self.proc = subprocess.Popen(
            ["docker", "exec", "-i", _API, "sh", "-c",
             f"cd /app && exec uv run --no-sync python {_OPS_REMOTE} --serve"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
        self.buffer = b""

    def _stop(self) -> None:
        if self.proc is not None:
            self.proc.kill()
            self.proc.wait()
        self.proc = None

    def _send(self, line: bytes) -> None:
        if self.proc is None or self.proc.poll() is not None:
            self._start()
        try:
            self.proc.stdin.write(line)
            self.proc.stdin.flush()
        except BrokenPipeError:
            # Died while idle (api container recreated): nothing ran, so start over once.
            self._stop()
            self._start()
            self.proc.stdin.write(line)
            self.proc.stdin.flush()

    def _reply(self, timeout: float) -> dict:
        deadline = time.monotonic() + timeout
        while True:
            while b"\n" in self.buffer:
                line, self.buffer = self.buffer.split(b"\n", 1)
                text = line.decode(errors="replace")
                if text.startswith(_REPLY_MARK):
                    return json.loads(text[len(_REPLY_MARK):])
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self._stop()
                raise subprocess.TimeoutExpired("harness_ops --serve", timeout)
            ready, _, _ = select.select([self.proc.stdout], [], [], remaining)
            if not ready:
                continue
            chunk = os.read(self.proc.stdout.fileno(), 65536)
            if not chunk:
                self._stop()
                raise _WorkerExited()
            self.buffer += chunk

    def call(self, command: dict, timeout: float) -> dict | None:
        """The reply, or None when the warm process is busy."""
        if not self.lock.acquire(blocking=False):
            return None
        try:
            self._send((json.dumps(command) + "\n").encode())
            return self._reply(timeout)
        finally:
            self.lock.release()

    def prewarm(self) -> None:
        with self.lock:
            try:
                if self.proc is None or self.proc.poll() is not None:
                    self._start()
            except Exception:  # best effort: the first op starts it instead
                self._stop()


# The docker warm worker shells out at import. The standalone UI never wants that,
# including when this module is imported by its tests.
_WARM: _WarmOps | None = None
if _backend() != "inprocess":
    _WARM = _WarmOps()
    threading.Thread(target=_WARM.prewarm, daemon=True).start()


def _run_cold(command: dict) -> dict:
    subprocess.run(
        ["docker", "cp", str(_OPS_LOCAL), f"{_API}:{_OPS_REMOTE}"],
        capture_output=True, timeout=25, check=True,
    )
    result = subprocess.run(
        ["docker", "exec", "-i", _API, "sh", "-c",
         f"cd /app && uv run --no-sync python {_OPS_REMOTE}"],
        input=json.dumps(command),
        capture_output=True, text=True, timeout=120, check=False,
    )
    line = (result.stdout or "").strip().splitlines()
    if line:
        try:
            return json.loads(line[-1])
        except json.JSONDecodeError:
            pass
    return {}


def _run_op_inprocess(op: str, args: dict) -> dict:
    """Call the whitelisted operation in this process. Same reply shape as the docker worker."""
    try:
        import harness_ops
    except ImportError as error:
        raise HTTPException(503, "harness operations are not available") from error
    payload = harness_ops.run({"op": op, "args": args})
    if not payload.get("ok"):
        raise HTTPException(400, payload.get("error") or "the harness rejected the operation")
    return payload.get("result") or {}


def _run_op(op: str, args: dict) -> dict:
    """Dispatch one whitelisted mutation through the harness service layer."""
    if _backend() == "inprocess":
        return _run_op_inprocess(op, args)
    command = {"op": op, "args": args}
    if _WARM is None:
        raise HTTPException(503, "docker is unavailable to the dashboard process")
    try:
        payload = _WARM.call(command, timeout=120)
        if payload is None:
            payload = _run_cold(command)
    except FileNotFoundError as error:
        raise HTTPException(503, "docker is unavailable to the dashboard process") from error
    except subprocess.TimeoutExpired as error:
        raise HTTPException(504, "the harness did not complete the operation in time") from error
    except subprocess.CalledProcessError as error:
        raise HTTPException(502, "could not stage the harness operation") from error
    except _WorkerExited as error:
        raise HTTPException(502, "the harness worker stopped mid-operation") from error
    if not payload.get("ok"):
        raise HTTPException(400, payload.get("error") or "the harness rejected the operation")
    return payload.get("result") or {}


def _require_uuid(value: str, name: str) -> str:
    if not _UUID.match(value or ""):
        raise HTTPException(400, f"{name} must be a UUID")
    return value


# ------------------------------------------------------------- schema probe
#
# The live production database may lag the application code: scheduled_at,
# start_after, recurrence_rule and energy_required land with a pending
# migration. Selecting a column that is not there yet would 502 every read,
# so the extended column set is gated on a cached information_schema probe.
# When the probe says "absent", /tasks falls back to the old columns and the
# agenda views bucket on due_at alone.

_SCHEMA_CACHE_TTL_SECONDS = 300.0
_schema_probe_cache: dict[str, tuple[float, bool]] = {}


def _column_exists(column: str, table: str = "tasks") -> bool:
    """Cached check for one column on the live schema; never raises."""
    key = f"{table}.{column}"
    checked_at = _schema_probe_cache.get(key)
    now = time.monotonic()
    if checked_at and now - checked_at[0] < _SCHEMA_CACHE_TTL_SECONDS:
        return checked_at[1]
    try:
        present = bool(_query_json(
            "select to_jsonb(exists(select 1 from information_schema.columns"
            f" where table_name='{table}' and column_name='{column}'))"
        ))
    except HTTPException:
        # Database unreachable or the probe itself failed: degrade to the old
        # column list (or the last known answer) rather than break the route.
        present = checked_at[1] if checked_at else False
    _schema_probe_cache[key] = (now, present)
    return present


def _schedule_fields_available() -> bool:
    """One probe stands in for the whole migration: all four columns land together."""
    return _column_exists("recurrence_rule", "tasks")


def _parse_ts(value: object) -> datetime | None:
    """psycopg/JSON timestamps to an aware UTC datetime; None when unparseable."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


# ----------------------------------------------------------------- reads


@router.get("/today")
def today() -> dict[str, object]:
    rows = _query_json(
        "select coalesce(json_build_object("
        "'open_tasks', (select count(*) from tasks t join entities e on e.id=t.id"
        " where e.archived_at is null and t.status in ('READY','ACTIVE')),"
        "'waiting', (select count(*) from tasks t join entities e on e.id=t.id"
        " where e.archived_at is null and t.status in ('WAITING','BLOCKED')),"
        "'projects', (select count(*) from projects p join entities e on e.id=p.id"
        " where e.archived_at is null),"
        "'documents', (select count(*) from knowledge_documents k join entities e on e.id=k.id"
        " where e.archived_at is null),"
        "'inbox', (select count(*) from inbox_items i join entities e on e.id=i.id"
        " where e.archived_at is null and i.status <> 'PROCESSED'),"
        "'completed', (select count(*) from tasks t join entities e on e.id=t.id"
        " where e.archived_at is null and t.status in ('DONE','CANCELLED')),"
        "'people', (select count(*) from people p join entities e on e.id=p.id"
        " where e.archived_at is null),"
        "'tags', (select count(*) from tags)"
        "), '{}'::json)"
    )
    return {"counts": rows or {}}


@router.get("/inbox")
def inbox() -> dict[str, object]:
    rows = _query_json(
        "select coalesce(json_agg(row_to_json(x) order by x.captured_at desc), '[]'::json) from ("
        "select i.id, i.captured_text, i.status, i.captured_at,"
        " i.metadata->'attachment' as attachment from inbox_items i"
        " join entities e on e.id=i.id where e.archived_at is null"
        " and i.status <> 'PROCESSED' limit 100) x"
    )
    return {"items": rows or []}


@router.get("/projects")
def projects() -> dict[str, object]:
    rows = _query_json(
        "select coalesce(json_agg(row_to_json(x) order by x.title), '[]'::json) from ("
        "select p.id, p.title, p.status from projects p join entities e on e.id=p.id"
        " where e.archived_at is null limit 200) x"
    )
    return {"projects": rows or []}


def _area_rows() -> list:
    """Active areas. ``slug`` is included once migration 0038 has added the column."""
    parent = " a.parent_area_id," if _column_exists("parent_area_id", "areas") else ""
    slug = " a.slug," if _column_exists("slug", "areas") else ""
    rows = _query_json(
        "select coalesce(json_agg(row_to_json(x) order by x.name), '[]'::json) from ("
        f"select a.id, a.name,{parent}{slug} a.description, e.scope,"
        " (select count(*) from tasks t join entities te on te.id=t.id"
        "  where t.area_id=a.id and te.archived_at is null"
        f"  and t.status not in {_TERMINAL}) as open_tasks"
        " from areas a join entities e on e.id=a.id"
        " where e.archived_at is null limit 200) x"
    )
    return list(rows or [])


def _is_engine_row(row: object) -> bool:
    if not isinstance(row, dict):
        return False
    slug = row.get("slug")
    return isinstance(slug, str) and bool(slug.strip())


@router.get("/areas")
def areas() -> dict[str, object]:
    """Active areas, including legacy areas still waiting on an engine proposal."""
    return {"areas": _area_rows()}


@router.get("/engines")
def engines() -> dict[str, object]:
    """Life Engines only: areas with a non-blank slug. Engine pickers use this list."""
    if not _column_exists("slug", "areas"):
        return {"engines": []}
    return {"engines": [row for row in _area_rows() if _is_engine_row(row)]}


_TERMINAL = "('DONE', 'CANCELLED')"
_VIEWS = {"open", "today", "upcoming", "waiting", "next", "someday"}
_WAITING_STATES = {"WAITING", "BLOCKED"}
# SOMEDAY/WAITING/BLOCKED have a date but are not work you can start today.
_UNSCHEDULABLE = _WAITING_STATES | {"SOMEDAY"}


def _sql_literal(value: str, limit: int = 120) -> str:
    """Escape a user string for inline SQL: drop control characters, double the quotes."""
    cleaned = "".join(ch for ch in (value or "")[:limit] if ch.isprintable())
    return cleaned.replace("'", "''")


def _int_field(row: dict, name: str) -> int:
    try:
        return int(row.get(name) or 0)
    except (TypeError, ValueError):
        return 0


def _earliest_schedule(row: dict, extended: bool) -> datetime | None:
    """The date that puts this task on the calendar: min(due_at, scheduled_at).

    Without the scheduling migration (``extended`` False) only ``due_at``
    exists on the row, so agenda buckets fall back to it alone.
    """
    candidates = [_parse_ts(row.get("due_at"))]
    if extended:
        candidates.append(_parse_ts(row.get("scheduled_at")))
    present = [value for value in candidates if value is not None]
    return min(present) if present else None


def _apply_view(rows: list[dict], view: str, extended: bool) -> list[dict]:
    """Mirror of CoreService.list_tasks bucketing, applied to already-fetched rows."""
    if view == "open":
        return rows
    now = datetime.now(UTC)
    end_of_today = (now + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    horizon = end_of_today + timedelta(days=14)
    status_of = lambda row: str(row.get("status") or "")
    if view == "today":
        kept = [
            (row, _earliest_schedule(row, extended))
            for row in rows
            if status_of(row) not in _UNSCHEDULABLE
        ]
        kept = [(row, when) for row, when in kept if when is not None and when <= end_of_today]
        kept.sort(key=lambda pair: (pair[1], str(pair[0].get("title") or "").casefold()))
        return [row for row, _ in kept]
    if view == "upcoming":
        kept = [
            (row, _earliest_schedule(row, extended))
            for row in rows
            if status_of(row) not in _UNSCHEDULABLE
        ]
        kept = [
            (row, when)
            for row, when in kept
            if when is not None and end_of_today < when <= horizon
        ]
        kept.sort(key=lambda pair: (pair[1], str(pair[0].get("title") or "").casefold()))
        return [row for row, _ in kept]
    if view == "waiting":
        return [row for row in rows if status_of(row) in _WAITING_STATES]
    if view == "someday":
        return [row for row in rows if status_of(row) == "SOMEDAY"]
    # "next": startable work ranked by the two priority axes.
    ranked = [row for row in rows if status_of(row) in {"READY", "ACTIVE"}]
    ranked.sort(
        key=lambda row: (
            -(_int_field(row, "importance") + _int_field(row, "urgency")),
            str(row.get("title") or "").casefold(),
        )
    )
    return ranked


@router.get("/tasks")
def tasks(
    status: str = "open", view: str = "", q: str = ""
) -> dict[str, object]:
    """List tasks. ``view`` selects an agenda bucket; ``status`` stays for compatibility.

    Completed tasks are never removed from canonical state; they are only filtered out of
    the default view, so they stay visible and queryable here.

    ``view`` accepts open|today|upcoming|waiting|next|someday (the terminal DONE/CANCELLED
    rows are always excluded from them). today/upcoming bucket on the earliest schedule
    (due_at, else scheduled_at when the scheduling migration has landed) and mirror the
    service-side list_tasks semantics.
    """
    selected_view = view.strip().lower() or status.strip().lower()
    if selected_view in {"done", "all"}:
        # Legacy status values still work; agenda views take precedence otherwise.
        status_filter = selected_view
        selected_view = "open" if status_filter == "all" else ""
    elif selected_view in _VIEWS:
        status_filter = "open"
    else:
        raise HTTPException(
            400,
            "status/view must be one of: open, done, all, "
            + ", ".join(sorted(_VIEWS - {"open"})),
        )
    if status_filter == "open":
        status_clause = f" and t.status not in {_TERMINAL}"
    elif status_filter == "done":
        status_clause = f" and t.status in {_TERMINAL}"
    else:
        status_clause = ""
    search_clause = ""
    if q.strip():
        needle = _sql_literal(q.strip())
        search_clause = (
            f" and (t.title ilike '%{needle}%' or coalesce(t.description,'') ilike '%{needle}%')"
        )
    # The live schema may predate the scheduling migration; only ask for columns
    # that exist so a missing migration degrades the view, never breaks the read.
    extended = _schedule_fields_available()
    extra_columns = (
        " t.parent_task_id, t.scheduled_at, t.start_after, t.recurrence_rule,"
        " t.energy_required,"
        if extended
        else ""
    )
    rows = _query_json(
        "select coalesce(json_agg(row_to_json(x) order by x.completed_at desc nulls first,"
        " x.due_at nulls last, x.importance desc), '[]'::json) from ("
        "select t.id, t.title, t.status,"
        f"{extra_columns}"
        " t.due_at, t.completed_at, t.importance, t.urgency,"
        " t.estimated_minutes, t.description, t.project_id, t.area_id, t.waiting_for_person_id,"
        " wp.display_name as waiting_for_person,"
        " coalesce((select json_agg(g.name order by g.name) from entity_tags et"
        "  join tags g on g.id=et.tag_id where et.entity_id=t.id), '[]'::json) as tags,"
        " coalesce((select json_agg(json_build_object('id', pp.id, 'name', pp.display_name)"
        "  order by pp.display_name) from task_people tp"
        "  join people pp on pp.id=tp.person_id"
        "  join entities pe on pe.id=pp.id and pe.archived_at is null"
        "  where tp.task_id=t.id), '[]'::json) as people"
        " from tasks t join entities e on e.id=t.id"
        " left join people wp on wp.id=t.waiting_for_person_id"
        " where e.archived_at is null"
        f"{status_clause}{search_clause}"
        " limit 300) x"
    )
    tasks_rows = rows or []
    if selected_view and selected_view != "open":
        tasks_rows = _apply_view(tasks_rows, selected_view, extended)
    elif view.strip().lower() == "open" or status_filter == "open":
        tasks_rows = [
            row for row in tasks_rows if str(row.get("status")) not in {"DONE", "CANCELLED"}
        ]
    return {"tasks": tasks_rows, "status": view.strip().lower() or status}


# ------------------------------------------------------------------ tags


def _tag_aliases_available() -> bool:
    """tag_aliases lands with migration 0035; before it the picker simply has no aliases."""
    try:
        return bool(_query_json("select to_jsonb(to_regclass('public.tag_aliases') is not null)"))
    except HTTPException:
        return False


@router.get("/tags")
def tag_vocabulary() -> dict[str, object]:
    """Every tag with its usage count (most used first) for the tag picker, plus ACTIVE aliases.

    Compact keys (n = name, u = uses; a = alias, c = canonical) keep the ~5k-tag list small;
    the picker loads it once per page and matches client-side.
    """
    tags = _query_json(
        "select coalesce(json_agg(json_build_object('n', x.name, 'u', x.uses)"
        " order by x.uses desc, x.name), '[]'::json) from ("
        " select t.name, count(et.tag_id) as uses from tags t"
        " left join entity_tags et on et.tag_id = t.id group by t.name) x"
    ) or []
    aliases: object = []
    if _tag_aliases_available():
        aliases = _query_json(
            "select coalesce(json_agg(json_build_object('a', a.alias_name, 'c', t.name)), '[]'::json)"
            " from tag_aliases a join tags t on t.id = a.canonical_tag_id where a.status = 'ACTIVE'"
        ) or []
    return {"tags": tags, "aliases": aliases}


@router.get("/people")
def people(q: str = "") -> dict[str, object]:
    """List active people, optionally filtered by name, organisation, or notes."""
    search_clause = ""
    if q.strip():
        needle = _sql_literal(q.strip())
        search_clause = (
            f" and (p.display_name ilike '%{needle}%'"
            f" or coalesce(p.organization,'') ilike '%{needle}%'"
            f" or coalesce(p.notes,'') ilike '%{needle}%')"
        )
    rows = _query_json(
        "select coalesce(json_agg(row_to_json(x) order by x.display_name), '[]'::json) from ("
        "select p.id, p.display_name, p.relationship_kind, p.organization, p.job_title,"
        " p.email, p.phone, p.notes,"
        " (select count(*) from task_people tp join tasks t on t.id=tp.task_id"
        "  join entities te on te.id=t.id"
        "  where tp.person_id=p.id and te.archived_at is null"
        "  and t.status not in ('DONE','CANCELLED')) as open_task_count"
        " from people p join entities e on e.id=p.id"
        " where e.archived_at is null"
        f"{search_clause} limit 300) x"
    )
    return {"people": rows or []}


@router.get("/person/{person_id}")
def person_detail(person_id: str) -> dict[str, object]:
    """One person with their profile, open tasks, tasks waiting on them, and projects."""
    _require_uuid(person_id, "person_id")
    rows = _query_json(
        "select coalesce(row_to_json(x), 'null'::json) from ("
        "select p.id, p.display_name, p.relationship_kind, p.organization, p.job_title,"
        " p.email, p.phone, p.notes,"
        " coalesce((select json_agg(json_build_object('id', t.id, 'title', t.title,"
        "  'status', t.status, 'due_at', t.due_at) order by t.due_at nulls last, t.id)"
        "  from task_people tp join tasks t on t.id=tp.task_id"
        "  join entities te on te.id=t.id"
        "  where tp.person_id=p.id and te.archived_at is null"
        f"  and t.status not in {_TERMINAL}), '[]'::json) as tasks,"
        " coalesce((select json_agg(json_build_object('id', t.id, 'title', t.title,"
        "  'status', t.status, 'due_at', t.due_at) order by t.due_at nulls last, t.id)"
        "  from tasks t join entities te on te.id=t.id"
        "  where t.waiting_for_person_id=p.id and te.archived_at is null"
        f"  and t.status not in {_TERMINAL}), '[]'::json) as waiting_for_tasks,"
        " coalesce((select json_agg(json_build_object('id', pr.id, 'title', pr.title)"
        "  order by pr.title) from project_people pp join projects pr on pr.id=pp.project_id"
        "  join entities pe on pe.id=pr.id"
        "  where pp.person_id=p.id and pe.archived_at is null), '[]'::json) as projects"
        " from people p join entities e on e.id=p.id"
        f" where e.archived_at is null and p.id='{person_id}') x"
    )
    if not rows:
        raise HTTPException(404, "person not found")
    return {"person": rows}


_DOCUMENT_TYPES = {
    "NOTE", "ARTICLE", "WEBPAGE", "PDF", "TRANSCRIPT", "MEETING",
    "RESEARCH", "EMAIL", "CODE", "REFERENCE", "CHAT", "SKILL",
}


def _sql_identifier_literal(value: str) -> str:
    """Uppercase an enum-ish filter to its safe SQL-literal form."""
    cleaned = "".join(ch for ch in (value or "") if ch.isalnum() or ch == "_")
    return cleaned.upper()


@router.get("/notes")
def notes(document_type: str = "") -> dict[str, object]:
    """List knowledge documents, optionally narrowed to one document_type."""
    type_clause = ""
    if document_type.strip():
        wanted = _sql_identifier_literal(document_type.strip())
        if wanted not in _DOCUMENT_TYPES:
            raise HTTPException(
                400, "document_type must be one of: " + ", ".join(sorted(_DOCUMENT_TYPES))
            )
        type_clause = f" and k.document_type = '{wanted}'"
    rows = _query_json(
        "select coalesce(json_agg(row_to_json(x) order by x.updated_at desc), '[]'::json) from ("
        "select k.id, k.title, k.document_type, e.updated_at,"
        " coalesce((select json_agg(g.name order by g.name) from entity_tags et"
        "  join tags g on g.id=et.tag_id where et.entity_id=k.id), '[]'::json) as tags"
        " from knowledge_documents k"
        " join entities e on e.id=k.id where e.archived_at is null"
        " and k.document_type <> 'ABOUT'"
        f"{type_clause}"
        " order by e.updated_at desc limit 200) x"
    )
    return {"notes": rows or []}


@router.get("/note/{document_id}")
def note(document_id: str) -> dict[str, object]:
    _require_uuid(document_id, "document_id")
    rows = _query_json(
        "select coalesce(row_to_json(x), 'null'::json) from ("
        "select k.id, k.title, k.document_type, k.content_markdown,"
        " coalesce((select json_agg(g.name order by g.name) from entity_tags et"
        "  join tags g on g.id=et.tag_id where et.entity_id=k.id), '[]'::json) as tags"
        " from knowledge_documents k"
        f" join entities e on e.id=k.id where e.archived_at is null and k.id='{document_id}'"
        ") x"
    )
    if not rows:
        raise HTTPException(404, "knowledge document not found")
    # Last-opened logging goes through the service layer; off the request path so the note
    # opens without waiting for the container round trip.
    import threading

    def record_open() -> None:
        try:
            _run_op("note_opened", {"document_id": document_id})
        except Exception:  # best effort: a missed open only weakens ranking a little
            pass

    threading.Thread(target=record_open, daemon=True).start()
    return {"note": rows}


_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _daily_date(value: str) -> str:
    """YYYY-MM-DD, defaulting to today in the owner's time zone."""
    from zoneinfo import ZoneInfo

    value = (value or "").strip() or datetime.now(ZoneInfo("America/Chicago")).date().isoformat()
    if not _DAY.match(value):
        raise HTTPException(400, "date must be YYYY-MM-DD")
    return value


@router.get("/daily")
def daily_get(date: str = "") -> dict[str, object]:
    """One day of the Daily View: priorities snapshot, notes, meetings, digest, extras."""
    return _run_op("daily", {"action": "view", "date": _daily_date(date)})


@router.get("/daily/dates")
def daily_dates() -> dict[str, object]:
    return {"dates": _run_op("daily", {"action": "dates"}) or []}


@router.put("/daily/notes")
def daily_notes(body: dict) -> dict[str, object]:
    return _run_op(
        "daily",
        {"action": "notes_set", "date": _daily_date(body.get("date", "")),
         "notes": str(body.get("notes") or "")},
    )


@router.put("/daily/meeting")
def daily_meeting(body: dict) -> dict[str, object]:
    if not str(body.get("title") or "").strip():
        raise HTTPException(400, "a meeting needs a title")
    return _run_op(
        "daily",
        {
            "action": "meeting_notes_set",
            "date": _daily_date(body.get("date", "")),
            "title": str(body["title"]),
            "notes": str(body.get("notes") or ""),
            "manual": bool(body.get("manual")),
            "time": body.get("time") or None,
            "who": body.get("who") or None,
            "is_work": bool(body.get("is_work", True)),
        },
    )


@router.put("/daily/attended")
def daily_attended(body: dict) -> dict[str, object]:
    if not str(body.get("title") or "").strip():
        raise HTTPException(400, "a meeting needs a title")
    return _run_op(
        "daily",
        {
            "action": "meeting_attended",
            "date": _daily_date(body.get("date", "")),
            "title": str(body["title"]),
            "attended": bool(body.get("attended")),
            "manual": bool(body.get("manual")),
            "is_work": bool(body.get("is_work", True)),
        },
    )


@router.post("/daily/promote")
def daily_promote(body: dict) -> dict[str, object]:
    return _run_op(
        "daily",
        {
            "action": "promote",
            "date": _daily_date(body.get("date", "")),
            "source": str(body.get("source") or "notes"),
            "text": str(body.get("text") or ""),
            "meeting": body.get("meeting") or None,
        },
    )


@router.post("/daily/refresh")
def daily_refresh(body: dict) -> dict[str, object]:
    return _run_op(
        "daily", {"action": "refresh_priorities", "date": _daily_date(body.get("date", ""))}
    )


@router.get("/note/{document_id}/pdf")
def note_pdf(document_id: str):
    """The saved note as a PDF: the same render Hermes sends via assistant.knowledge.pdf."""
    import base64

    from fastapi.responses import Response

    _require_uuid(document_id, "document_id")
    result = _run_op("note_pdf", {"document_id": document_id})
    return Response(
        base64.b64decode(result["pdf_b64"]),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{result["filename"]}"'},
    )


# ---------------------------------------------------------------- writes


@router.post("/tasks")
def create_task(body: dict) -> dict[str, object]:
    if not (body.get("title") or "").strip():
        raise HTTPException(400, "a task needs a title")
    return _run_op("create_task", body)


@router.post("/quick-add")
def quick_add(body: dict) -> dict[str, object]:
    """Parse a natural-language line into a task through the canonical service.

    The service parses dates, recurrence, estimates, #tags, and @people; this
    route only rejects a blank line and dispatches. Recurrence parses are
    stored by the service, so they require the scheduling migration on the
    database -- without it the write surfaces as a 400, never a dashboard
    crash.
    """
    if not (body.get("text") or "").strip():
        raise HTTPException(400, "quick-add text must not be blank")
    return _run_op("quick_add", body)


@router.post("/tasks/{task_id}/complete")
def complete_task(task_id: str) -> dict[str, object]:
    return _run_op("complete_task", {"task_id": _require_uuid(task_id, "task_id")})


@router.patch("/tasks/{task_id}")
def update_task(task_id: str, body: dict) -> dict[str, object]:
    return _run_op("update_task", {**body, "task_id": _require_uuid(task_id, "task_id")})


@router.delete("/tasks/{task_id}")
def archive_task(task_id: str) -> dict[str, object]:
    return _run_op("archive_task", {"task_id": _require_uuid(task_id, "task_id")})


@router.post("/capture")
def capture(body: dict) -> dict[str, object]:
    if not (body.get("text") or "").strip():
        raise HTTPException(400, "capture text must not be blank")
    return _run_op("capture", body)


@router.post("/inbox/{item_id}/convert")
def convert_inbox(item_id: str, body: dict | None = None) -> dict[str, object]:
    args = dict(body or {})
    args["inbox_item_id"] = _require_uuid(item_id, "inbox_item_id")
    return _run_op("convert_inbox", args)


@router.post("/inbox/{item_id}/process")
def process_inbox(item_id: str) -> dict[str, object]:
    return _run_op("process_inbox", {"inbox_item_id": _require_uuid(item_id, "inbox_item_id")})


@router.post("/notes")
def create_note(body: dict) -> dict[str, object]:
    if not (body.get("content_markdown") or "").strip():
        raise HTTPException(400, "a note needs Markdown content")
    return _run_op("create_note", body)


@router.patch("/note/{document_id}")
def update_note(document_id: str, body: dict) -> dict[str, object]:
    return _run_op("update_note", {**body, "document_id": _require_uuid(document_id, "document_id")})


@router.put("/note/{document_id}/tags")
def set_note_tags(document_id: str, body: dict) -> dict[str, object]:
    return _run_op(
        "set_note_tags",
        {"document_id": _require_uuid(document_id, "document_id"), "tags": body.get("tags") or []},
    )


@router.post("/people")
def create_person(body: dict) -> dict[str, object]:
    if not (body.get("display_name") or "").strip():
        raise HTTPException(400, "a person needs a display name")
    return _run_op("create_person", body)


@router.patch("/person/{person_id}")
def update_person(person_id: str, body: dict) -> dict[str, object]:
    return _run_op("update_person", {**body, "person_id": _require_uuid(person_id, "person_id")})


@router.delete("/person/{person_id}")
def archive_person(person_id: str) -> dict[str, object]:
    return _run_op("archive_person", {"person_id": _require_uuid(person_id, "person_id")})


@router.get("/person/{person_id}/dossier")
def person_dossier(person_id: str) -> dict[str, object]:
    return {"dossier": _run_op("person_dossier", {"person_id": _require_uuid(person_id, "person_id")})}


@router.post("/person/{person_id}/brief")
def person_brief(person_id: str) -> dict[str, object]:
    return {"brief": _run_op("person_brief", {"person_id": _require_uuid(person_id, "person_id")})}


@router.put("/person/{person_id}/aliases")
def set_person_aliases(person_id: str, body: dict) -> dict[str, object]:
    return _run_op(
        "set_person_aliases",
        {"person_id": _require_uuid(person_id, "person_id"), "aliases": body.get("aliases") or []},
    )


@router.post("/person/{person_id}/aliases")
def add_person_alias(person_id: str, body: dict) -> dict[str, object]:
    if not (body.get("alias") or "").strip():
        raise HTTPException(400, "an alias is required")
    return _run_op(
        "add_person_alias",
        {"person_id": _require_uuid(person_id, "person_id"), "alias": body["alias"]},
    )


@router.get("/people/suggestions")
def people_suggestions() -> dict[str, object]:
    return _run_op("people_suggestions", {"limit": 15})


@router.post("/people/suggestions/ignore")
def ignore_person_suggestion(body: dict) -> dict[str, object]:
    if not (body.get("name") or "").strip():
        raise HTTPException(400, "a name is required")
    return _run_op("ignore_person_suggestion", {"name": body["name"]})


@router.put("/task/{task_id}/people")
def set_task_people(task_id: str, body: dict) -> dict[str, object]:
    return _run_op(
        "set_task_people",
        {"task_id": _require_uuid(task_id, "task_id"), "person_ids": body.get("person_ids") or []},
    )


@router.put("/project/{project_id}/people")
def set_project_people(project_id: str, body: dict) -> dict[str, object]:
    return _run_op(
        "set_project_people",
        {"project_id": _require_uuid(project_id, "project_id"),
         "person_ids": body.get("person_ids") or []},
    )


@router.post("/search")
def search(body: dict) -> dict[str, object]:
    if not (body.get("query") or "").strip():
        raise HTTPException(400, "a search needs a query")
    return _run_op("search_knowledge", body)


@router.post("/recommend")
def recommend(body: dict | None = None) -> dict[str, object]:
    return _run_op("recommend", dict(body or {}))


@router.post("/note/{document_id}/index")
def index_note(document_id: str) -> dict[str, object]:
    return _run_op("index_note", {"document_id": _require_uuid(document_id, "document_id")})


# ---------------------------------------------------------------- images
#
# Knowledge notes embed images. The editor pastes/drops/uploads them here;
# they persist next to the plugin (profile-aware HERMES_HOME) and are served
# back under this router's auth. This is plugin-local state, not canonical
# harness data — the note itself still stores only markdown text.

def _image_dir() -> Path:
    """Plugin images. ``METIS_PLUGIN_IMAGE_DIR`` is the writable dir when the bundle is read-only."""
    override = os.environ.get("METIS_PLUGIN_IMAGE_DIR", "").strip()
    if override:
        return Path(override)
    return Path(__file__).resolve().parent / "images"
_IMAGE_MAX_BYTES = 8 * 1024 * 1024
_IMAGE_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/svg+xml": ".svg",
}


class ImageUpload(BaseModel):
    data_b64: str
    mime_type: str
    filename: str = ""


@router.post("/image")
def upload_image(body: ImageUpload) -> dict[str, object]:
    import base64

    ext = _IMAGE_TYPES.get((body.mime_type or "").split(";")[0].strip().lower())
    if not ext:
        raise HTTPException(400, "only PNG, JPEG, GIF, WebP or SVG images can be embedded")
    try:
        data = base64.b64decode(body.data_b64, validate=True)
    except Exception:
        raise HTTPException(400, "image payload is not valid base64") from None
    if not data:
        raise HTTPException(400, "image payload is empty")
    if len(data) > _IMAGE_MAX_BYTES:
        raise HTTPException(413, "image is too large (8 MB cap)")
    directory = _image_dir()
    directory.mkdir(parents=True, exist_ok=True)
    import secrets as _secrets
    from datetime import datetime as _dt

    name = f"{_dt.now():%Y%m%d_%H%M%S}_{_secrets.token_hex(4)}{ext}"
    (directory / name).write_bytes(data)
    return {"ok": True, "name": name, "url": f"/api/plugins/personal-assistant/image/{name}", "bytes": len(data)}


@router.get("/image/{name}")
def get_image(name: str):
    from fastapi.responses import FileResponse

    if not re.fullmatch(r"[0-9A-Za-z_.-]+", name or "") or ".." in name:
        raise HTTPException(400, "bad image name")
    directory = _image_dir().resolve()
    target = (directory / name).resolve()
    if not target.is_relative_to(directory) or not target.is_file():
        raise HTTPException(404, "image not found")
    media = next((m for m, e in _IMAGE_TYPES.items() if e == target.suffix), "application/octet-stream")
    return FileResponse(target, media_type=media, headers={"Cache-Control": "private, max-age=86400"})


@router.post("/areas")
def create_area(body: dict) -> dict[str, object]:
    engine = (body.get("engine") or body.get("slug") or "").strip()
    if not (body.get("name") or "").strip():
        raise HTTPException(400, "an area needs a name")
    if body.get("parent_area_id"):
        _require_uuid(body["parent_area_id"], "parent_area_id")
    payload = dict(body)
    if engine:
        payload["engine"] = engine
    return _run_op("create_area", payload)


@router.patch("/areas/{area_id}")
def update_area(area_id: str, body: dict) -> dict[str, object]:
    return _run_op("update_area", {**body, "area_id": _require_uuid(area_id, "area_id")})


@router.delete("/areas/{area_id}")
def archive_area(area_id: str) -> dict[str, object]:
    return _run_op("archive_area", {"area_id": _require_uuid(area_id, "area_id")})


# ---------------------------------------------------------------- review
#
# One place to decide what the AI proposed: pending inbox triage proposals and
# suggested memories. Decisions go through TriageService / MemoryService.


@router.get("/review")
def review_counts() -> dict[str, object]:
    counts = _query_json(
        "select json_build_object("
        "'proposals', (select count(*) from inbox_proposals where status='PENDING'),"
        "'memories', (select count(*) from memories m join entities e on e.id=m.id"
        " where e.archived_at is null and m.status='SUGGESTED'))"
    )
    counts = dict(counts or {})
    if _grooming_available():
        counts["grooming"] = _query_json(
            "select count(*) from grooming_suggestions where status='PENDING'"
        ) or 0
    return {"counts": counts}


# -------------------------------------------------------------- grooming

_GROOMING_KINDS = ("TAG_MERGE", "TAG_TYPO", "TITLE", "PROJECT_REF", "ENTITY_ALIAS")


def _grooming_available() -> bool:
    try:
        return bool(_query_json(
            "select to_regclass('public.grooming_suggestions') is not null"
        ))
    except HTTPException:
        return False


@router.get("/grooming")
def grooming_queue(kind: str = "", offset: int = 0, limit: int = 50) -> dict[str, object]:
    """Pending grooming suggestions (tag merges, typos, title-like tags, project refs, aliases)."""
    if not _grooming_available():
        return {"suggestions": [], "counts": {}}
    limit = max(1, min(int(limit), 200))
    offset = max(0, int(offset))
    where = "status='PENDING'"
    if kind:
        if kind not in _GROOMING_KINDS:
            raise HTTPException(400, "unknown grooming kind")
        where += f" and kind='{kind}'"
    order = ("case kind when 'TAG_MERGE' then 0 when 'TAG_TYPO' then 1 when 'PROJECT_REF' then 2"
             " when 'TITLE' then 3 else 4 end")
    rows = _query_json(
        "select coalesce(json_agg(row_to_json(x) order by x.o, x.weight desc, x.created_at),"
        " '[]'::json) from (select id, kind, title, payload, created_at, " + order + " as o,"
        " coalesce((select sum(value::int) from jsonb_each_text(coalesce(payload->'uses',"
        " '{}'::jsonb))), 0) as weight from grooming_suggestions where " + where +
        " order by o, weight desc, created_at offset " + str(offset) + " limit " + str(limit) + ") x"
    )
    counts = _query_json(
        "select coalesce(json_object_agg(kind, n), '{}'::json) from (select kind, count(*) n"
        " from grooming_suggestions where status='PENDING' group by kind) x"
    )
    return {"suggestions": rows or [], "counts": counts or {}}


@router.post("/grooming/{suggestion_id}/decide")
def grooming_decide(suggestion_id: str, body: dict | None = None) -> dict[str, object]:
    body = body or {}
    decision = str(body.get("decision") or "")
    if decision not in {"merge", "keep", "dismiss"}:
        raise HTTPException(400, "decision must be merge, keep or dismiss")
    into = body.get("into")
    if into is not None and (not isinstance(into, str) or len(into) > 100):
        raise HTTPException(400, "into must be a tag name")
    return _run_op(
        "grooming_decide",
        {"suggestion_id": _require_uuid(suggestion_id, "suggestion_id"), "decision": decision,
         "into": into},
    )


@router.get("/proposals")
def proposals() -> dict[str, object]:
    rows = _query_json(
        "select coalesce(json_agg(row_to_json(x) order by x.captured_at), '[]'::json) from ("
        "select p.id, p.action, p.proposed, p.confidence, p.rationale, p.model, p.created_at,"
        " i.id as inbox_item_id, left(i.captured_text, 800) as captured_text, i.capture_type,"
        " i.captured_at, i.metadata->>'url' as url, e.scope"
        " from inbox_proposals p join inbox_items i on i.id=p.inbox_item_id"
        " join entities e on e.id=i.id where p.status='PENDING' limit 200) x"
    )
    return {"proposals": rows or []}


@router.post("/proposals/{proposal_id}/approve")
def approve_proposal(proposal_id: str, body: dict | None = None) -> dict[str, object]:
    args = {
        k: v
        for k, v in (body or {}).items()
        if k in {"action", "title", "area_id", "engine", "takeaway"}
    }
    if args.get("area_id"):
        _require_uuid(args["area_id"], "area_id")
    return _run_op(
        "approve_proposal", {**args, "proposal_id": _require_uuid(proposal_id, "proposal_id")}
    )


@router.get("/engine-migrations")
def engine_migrations() -> dict[str, object]:
    """Area → Life Engine proposals. Reads go through the service, not dashboard SQL."""
    return _run_op("list_engine_migrations", {})


@router.post("/engine-migrations/{migration_id}/decide")
def decide_engine_migration(migration_id: str, body: dict | None = None) -> dict[str, object]:
    payload = dict(body or {})
    if payload.get("area_id"):
        _require_uuid(payload["area_id"], "area_id")
    return _run_op(
        "decide_engine_migration",
        {**payload, "migration_id": _require_uuid(migration_id, "migration_id")},
    )


@router.get("/planning")
def planning() -> dict[str, object]:
    """Planning tab. Reads go through the service so note-mix and scores stay in one place."""
    return _run_op("planning_board", {})


@router.post("/planning/seeds")
def planning_add(body: dict) -> dict[str, object]:
    if not (body.get("title") or "").strip():
        raise HTTPException(400, "a planning seed needs a title")
    if body.get("area_id"):
        _require_uuid(body["area_id"], "area_id")
    return _run_op("planning_add", body)


@router.patch("/planning/seeds/{seed_id}")
def planning_update(seed_id: str, body: dict) -> dict[str, object]:
    return _run_op("planning_update", {**body, "seed_id": _require_uuid(seed_id, "seed_id")})


@router.post("/planning/seeds/{seed_id}/promote")
def planning_promote(seed_id: str, body: dict | None = None) -> dict[str, object]:
    return _run_op(
        "planning_promote",
        {**(body or {}), "seed_id": _require_uuid(seed_id, "seed_id")},
    )


@router.post("/planning/seeds/{seed_id}/discard")
def planning_discard(seed_id: str) -> dict[str, object]:
    return _run_op("planning_discard", {"seed_id": _require_uuid(seed_id, "seed_id")})


@router.post("/planning/scores")
def planning_score(body: dict) -> dict[str, object]:
    if body.get("area_id"):
        _require_uuid(body["area_id"], "area_id")
    return _run_op("planning_score", body)


@router.put("/planning/focus")
def planning_focus(body: dict) -> dict[str, object]:
    if body.get("area_id"):
        _require_uuid(body["area_id"], "area_id")
    return _run_op("planning_focus", body)


@router.put("/planning/engines/{engine}/definition")
def planning_define(engine: str, body: dict) -> dict[str, object]:
    return _run_op("planning_define", {**body, "engine": engine})


def _optional_uuid(body: dict, key: str) -> dict:
    payload = dict(body)
    if payload.get(key):
        _require_uuid(payload[key], key)
    return payload


@router.get("/writing/worlds")
def writing_worlds() -> dict[str, object]:
    return _run_op("writing_worlds_list", {})


@router.post("/writing/worlds")
def writing_world_create(body: dict) -> dict[str, object]:
    return _run_op("writing_world_create", body)


@router.get("/writing/worlds/{world_id}")
def writing_world_get(world_id: str) -> dict[str, object]:
    return _run_op("writing_world_get", {"world_id": _require_uuid(world_id, "world_id")})


@router.post("/writing/worlds/{world_id}/archive")
def writing_world_archive(world_id: str) -> dict[str, object]:
    return _run_op("writing_world_archive", {"world_id": _require_uuid(world_id, "world_id")})


@router.post("/writing/worlds/{world_id}/entries")
def writing_entry_create(world_id: str, body: dict) -> dict[str, object]:
    return _run_op(
        "writing_entry_create",
        {**body, "world_id": _require_uuid(world_id, "world_id")},
    )


@router.post("/writing/entries/{entry_id}/documents")
def writing_document_link(entry_id: str, body: dict) -> dict[str, object]:
    return _run_op(
        "writing_document_link",
        {
            "entity_id": _require_uuid(entry_id, "entry_id"),
            "document_id": _require_uuid(body.get("document_id"), "document_id"),
        },
    )


@router.get("/writing/search")
def writing_search(q: str = "", scope: str = "") -> dict[str, object]:
    """Keyword snippets across seeds, works, sections, and cut scenes."""
    args: dict[str, object] = {"q": q}
    if scope.strip():
        args["scope"] = scope.strip()
    return _run_op("writing_search", args)


@router.get("/writing/seeds")
def writing_seeds(status: str = "") -> dict[str, object]:
    """Open seeds, or archived seeds when status is ARCHIVED."""
    args: dict[str, object] = {}
    if status.strip():
        args["status"] = status.strip()
    return _run_op("writing_seeds_list", args)


@router.post("/writing/seeds")
def writing_seed_create(body: dict) -> dict[str, object]:
    return _run_op("writing_seed_capture", body)


@router.post("/writing/seeds/{seed_id}/archive")
def writing_seed_archive(seed_id: str) -> dict[str, object]:
    return _run_op("writing_seed_archive", {"seed_id": _require_uuid(seed_id, "seed_id")})


@router.post("/writing/seeds/{seed_id}/promote")
def writing_seed_promote(seed_id: str, body: dict) -> dict[str, object]:
    return _run_op(
        "writing_seed_promote",
        {**body, "seed_id": _require_uuid(seed_id, "seed_id")},
    )


@router.get("/writing/works")
def writing_works() -> dict[str, object]:
    return _run_op("writing_works_list", {})


@router.post("/writing/works")
def writing_work_create(body: dict) -> dict[str, object]:
    return _run_op("writing_work_create", body)


@router.get("/writing/works/{work_id}")
def writing_work_get(work_id: str) -> dict[str, object]:
    return _run_op("writing_work_get", {"work_id": _require_uuid(work_id, "work_id")})


@router.post("/writing/works/{work_id}/archive")
def writing_work_archive(work_id: str) -> dict[str, object]:
    return _run_op("writing_work_archive", {"work_id": _require_uuid(work_id, "work_id")})


@router.get("/writing/sections/{section_id}")
def writing_section_get(section_id: str) -> dict[str, object]:
    return _run_op("writing_section_get", {"section_id": _require_uuid(section_id, "section_id")})


@router.post("/writing/works/{work_id}/sections")
def writing_section_add(work_id: str, body: dict) -> dict[str, object]:
    return _run_op(
        "writing_section_add",
        {**body, "work_id": _require_uuid(work_id, "work_id")},
    )


@router.patch("/writing/sections/{section_id}")
def writing_section_save(section_id: str, body: dict) -> dict[str, object]:
    return _run_op(
        "writing_section_save",
        {**body, "section_id": _require_uuid(section_id, "section_id")},
    )


@router.post("/writing/sections/{section_id}/cut")
def writing_section_cut(section_id: str) -> dict[str, object]:
    return _run_op("writing_section_cut", {"section_id": _require_uuid(section_id, "section_id")})


@router.post("/writing/sections/{section_id}/move")
def writing_section_move(section_id: str, body: dict) -> dict[str, object]:
    return _run_op(
        "writing_section_move",
        {**body, "section_id": _require_uuid(section_id, "section_id")},
    )


@router.post("/writing/sections/{section_id}/snapshot")
def writing_section_snapshot(section_id: str) -> dict[str, object]:
    return _run_op(
        "writing_section_snapshot",
        {"section_id": _require_uuid(section_id, "section_id")},
    )


@router.get("/writing/sections/{section_id}/revisions")
def writing_revisions(section_id: str) -> dict[str, object]:
    return _run_op("writing_revisions", {"section_id": _require_uuid(section_id, "section_id")})


@router.post("/writing/revisions/{revision_id}/restore")
def writing_restore(revision_id: str) -> dict[str, object]:
    return _run_op("writing_restore", {"revision_id": _require_uuid(revision_id, "revision_id")})


@router.get("/engagements")
def engagements(status: str = "") -> dict[str, object]:
    """Career clients. Reads go through the service, same as the Planning tab."""
    args: dict[str, object] = {}
    if status.strip():
        args["status"] = status.strip()
    return _run_op("engagements_list", args)


@router.post("/engagements")
def engagements_create(body: dict) -> dict[str, object]:
    return _run_op("engagements_create", body)


@router.get("/engagements/{client_id}")
def engagements_get(client_id: str) -> dict[str, object]:
    return _run_op("engagements_get", {"client_id": _require_uuid(client_id, "client_id")})


@router.patch("/engagements/{client_id}")
def engagements_update(client_id: str, body: dict) -> dict[str, object]:
    return _run_op(
        "engagements_update", {**body, "client_id": _require_uuid(client_id, "client_id")}
    )


@router.delete("/engagements/{client_id}")
def engagements_delete(client_id: str) -> dict[str, object]:
    return _run_op("engagements_delete", {"client_id": _require_uuid(client_id, "client_id")})


@router.post("/engagements/{client_id}/wbs")
def engagements_wbs_add(client_id: str, body: dict) -> dict[str, object]:
    payload = _optional_uuid(body, "project_id")
    return _run_op(
        "engagements_wbs_add", {**payload, "client_id": _require_uuid(client_id, "client_id")}
    )


@router.patch("/engagements/{client_id}/wbs/{wbs_id}")
def engagements_wbs_update(client_id: str, wbs_id: str, body: dict) -> dict[str, object]:
    payload = _optional_uuid(body, "project_id")
    return _run_op(
        "engagements_wbs_update",
        {
            **payload,
            "client_id": _require_uuid(client_id, "client_id"),
            "wbs_id": _require_uuid(wbs_id, "wbs_id"),
        },
    )


@router.delete("/engagements/{client_id}/wbs/{wbs_id}")
def engagements_wbs_delete(client_id: str, wbs_id: str) -> dict[str, object]:
    return _run_op(
        "engagements_wbs_delete",
        {
            "client_id": _require_uuid(client_id, "client_id"),
            "wbs_id": _require_uuid(wbs_id, "wbs_id"),
        },
    )


@router.post("/engagements/{client_id}/environments")
def engagements_environment_add(client_id: str, body: dict) -> dict[str, object]:
    payload = _optional_uuid(body, "project_id")
    return _run_op(
        "engagements_environment_add",
        {**payload, "client_id": _require_uuid(client_id, "client_id")},
    )


@router.patch("/engagements/{client_id}/environments/{environment_id}")
def engagements_environment_update(
    client_id: str, environment_id: str, body: dict
) -> dict[str, object]:
    payload = _optional_uuid(body, "project_id")
    return _run_op(
        "engagements_environment_update",
        {
            **payload,
            "client_id": _require_uuid(client_id, "client_id"),
            "environment_id": _require_uuid(environment_id, "environment_id"),
        },
    )


@router.delete("/engagements/{client_id}/environments/{environment_id}")
def engagements_environment_delete(client_id: str, environment_id: str) -> dict[str, object]:
    return _run_op(
        "engagements_environment_delete",
        {
            "client_id": _require_uuid(client_id, "client_id"),
            "environment_id": _require_uuid(environment_id, "environment_id"),
        },
    )


@router.post("/engagements/{client_id}/projects")
def engagements_link_project(client_id: str, body: dict) -> dict[str, object]:
    return _run_op(
        "engagements_link_project",
        {
            "client_id": _require_uuid(client_id, "client_id"),
            "project_id": _require_uuid(body.get("project_id") or "", "project_id"),
        },
    )


@router.delete("/engagements/{client_id}/projects/{project_id}")
def engagements_unlink_project(client_id: str, project_id: str) -> dict[str, object]:
    return _run_op(
        "engagements_unlink_project",
        {
            "client_id": _require_uuid(client_id, "client_id"),
            "project_id": _require_uuid(project_id, "project_id"),
        },
    )


@router.post("/engagements/{client_id}/people")
def engagements_link_person(client_id: str, body: dict) -> dict[str, object]:
    return _run_op(
        "engagements_link_person",
        {
            "client_id": _require_uuid(client_id, "client_id"),
            "person_id": _require_uuid(body.get("person_id") or "", "person_id"),
            "role": body.get("role"),
        },
    )


@router.delete("/engagements/{client_id}/people/{person_id}")
def engagements_unlink_person(client_id: str, person_id: str) -> dict[str, object]:
    return _run_op(
        "engagements_unlink_person",
        {
            "client_id": _require_uuid(client_id, "client_id"),
            "person_id": _require_uuid(person_id, "person_id"),
        },
    )


@router.post("/engagements/{client_id}/knowledge")
def engagements_link_knowledge(client_id: str, body: dict) -> dict[str, object]:
    return _run_op(
        "engagements_link_knowledge",
        {
            "client_id": _require_uuid(client_id, "client_id"),
            "document_id": _require_uuid(body.get("document_id") or "", "document_id"),
        },
    )


@router.delete("/engagements/{client_id}/knowledge/{document_id}")
def engagements_unlink_knowledge(client_id: str, document_id: str) -> dict[str, object]:
    return _run_op(
        "engagements_unlink_knowledge",
        {
            "client_id": _require_uuid(client_id, "client_id"),
            "document_id": _require_uuid(document_id, "document_id"),
        },
    )


@router.get("/sunday")
def sunday() -> dict[str, object]:
    """System Sunday packet. The read does not file notes or write a calendar."""
    return _run_op("sunday_brief", {})


@router.put("/sunday/plan")
def sunday_plan(body: dict) -> dict[str, object]:
    return _run_op("sunday_plan", body or {})


@router.post("/sunday/triage")
def sunday_propose(body: dict) -> dict[str, object]:
    if body.get("entity_id"):
        _require_uuid(body["entity_id"], "entity_id")
    if body.get("project_id"):
        _require_uuid(body["project_id"], "project_id")
    return _run_op("sunday_propose", body)


@router.post("/sunday/triage/{proposal_id}/decide")
def sunday_decide(proposal_id: str, body: dict | None = None) -> dict[str, object]:
    payload = dict(body or {})
    if payload.get("project_id"):
        _require_uuid(payload["project_id"], "project_id")
    return _run_op(
        "sunday_decide",
        {**payload, "proposal_id": _require_uuid(proposal_id, "proposal_id")},
    )


@router.post("/sunday/owner")
def sunday_owner(body: dict) -> dict[str, object]:
    if body.get("entity_id"):
        _require_uuid(body["entity_id"], "entity_id")
    if body.get("project_id"):
        _require_uuid(body["project_id"], "project_id")
    return _run_op("sunday_owner", body)


@router.post("/sunday/friction")
def sunday_friction() -> dict[str, object]:
    return _run_op("sunday_friction", {})


@router.post("/proposals/{proposal_id}/reject")
def reject_proposal(proposal_id: str, body: dict | None = None) -> dict[str, object]:
    return _run_op(
        "reject_proposal",
        {"proposal_id": _require_uuid(proposal_id, "proposal_id"),
         "reason": (body or {}).get("reason")},
    )


# -------------------------------------------------------------- memories

_MEMORY_STATUSES = {"SUGGESTED", "CONFIRMED", "DISMISSED"}


@router.get("/memories")
def memories(
    status: str = "CONFIRMED", q: str = "", starred: bool = False, offset: int = 0,
    limit: int = 200,
) -> dict[str, object]:
    """Memories newest first. status is one status or a comma list (e.g. CONFIRMED,SUGGESTED)."""
    wanted = [s for s in (_sql_identifier_literal(x) for x in status.split(",")) if s]
    if not wanted or not set(wanted) <= _MEMORY_STATUSES:
        raise HTTPException(400, "status must be SUGGESTED, CONFIRMED and/or DISMISSED")
    where = " and m.status in (" + ", ".join(f"'{s}'" for s in wanted) + ")"
    if starred:
        where += " and m.starred"
    if q.strip():
        needle = _sql_literal(q.strip())
        where += (
            f" and (m.title ilike '%{needle}%' or coalesce(m.description,'') ilike '%{needle}%')"
        )
    offset, limit = max(0, int(offset)), max(1, min(int(limit), 500))
    base = " from memories m join entities e on e.id=m.id where e.archived_at is null" + where
    rows = _query_json(
        "select json_build_object('total', (select count(*)" + base + "),"
        " 'memories', coalesce((select json_agg(row_to_json(x)) from ("
        "select m.id, m.title, m.description, m.occurred_on, m.date_precision, m.status,"
        " m.starred, m.origin, m.evidence, m.confidence, e.scope,"
        " coalesce(kd.title, st.title) as source_title,"
        " coalesce((select json_agg(p.display_name order by p.display_name)"
        "  from memory_people mp join people p on p.id=mp.person_id"
        "  where mp.memory_id=m.id), '[]'::json) as people,"
        " coalesce((select json_agg(g.name order by g.name) from entity_tags et"
        "  join tags g on g.id=et.tag_id where et.entity_id=m.id), '[]'::json) as tags"
        " from memories m join entities e on e.id=m.id"
        " left join knowledge_documents kd on kd.id=m.source_entity_id"
        " left join tasks st on st.id=m.source_entity_id"
        " where e.archived_at is null" + where
        + f" order by m.occurred_on desc, m.created_at desc offset {offset} limit {limit}) x),"
        " '[]'::json))"
    )
    return rows or {"total": 0, "memories": []}


@router.get("/health/alerts")
def health_alerts() -> dict[str, object]:
    return _run_op("system_alerts", {})


@router.get("/memories/on-this-day")
def memories_on_this_day() -> dict[str, object]:
    return _run_op("memories_on_this_day", {})


# ---------------------------------------------------------------- about me
# Reads go through the service (seed + list). No new direct SQL.


@router.get("/about")
def about(section: str = "", scope: str = "", unanswered: bool = False) -> dict[str, object]:
    """Questions and answers for the About tab. Opening the tab seeds any missing catalog rows."""
    args: dict[str, object] = {"include_archived": True, "seed": True, "unanswered": unanswered}
    if section.strip():
        args["section"] = section.strip()
    if scope.strip():
        wanted = scope.strip().upper()
        if wanted not in {"PERSONAL", "WORK"}:
            raise HTTPException(400, "scope must be PERSONAL or WORK")
        args["scope"] = wanted
    return _run_op("about_list", args)


@router.post("/about/questions")
def about_question_add(body: dict) -> dict[str, object]:
    prompt = str(body.get("prompt") or "").strip()
    section = str(body.get("section") or "").strip()
    if not prompt or not section:
        raise HTTPException(400, "a question needs a prompt and a section")
    scope = str(body.get("scope") or "PERSONAL").strip().upper()
    if scope not in {"PERSONAL", "WORK"}:
        raise HTTPException(400, "scope must be PERSONAL or WORK")
    return _run_op(
        "about_question_add",
        {"prompt": prompt, "section": section, "hint": body.get("hint") or None, "scope": scope},
    )


@router.patch("/about/questions/{question_id}")
def about_question_update(question_id: str, body: dict) -> dict[str, object]:
    """Edit prompt, hint, section or scope. ``archived: true|false`` archives or restores."""
    fields = {
        key: body[key]
        for key in ("prompt", "hint", "section", "scope", "archived")
        if key in (body or {})
    }
    if "scope" in fields and str(fields["scope"]).strip().upper() not in {"PERSONAL", "WORK"}:
        raise HTTPException(400, "scope must be PERSONAL or WORK")
    return _run_op(
        "about_question_update",
        {**fields, "question_id": _require_uuid(question_id, "question_id")},
    )


@router.post("/about/questions/reorder")
def about_reorder(body: dict) -> dict[str, object]:
    ids = [str(item) for item in (body.get("ids") or [])]
    if not ids:
        raise HTTPException(400, "ids must list the questions in order")
    for item in ids:
        _require_uuid(item, "id")
    return _run_op("about_reorder", {"ids": ids})


@router.put("/about/answers/{question_id}")
def about_answer(question_id: str, body: dict) -> dict[str, object]:
    content = str(body.get("content_markdown") or "")
    if not content.strip():
        raise HTTPException(400, "an answer needs content")
    mode = str(body.get("mode") or "replace")
    if mode not in {"replace", "append"}:
        raise HTTPException(400, "mode must be replace or append")
    return _run_op(
        "about_answer",
        {
            "question_id": _require_uuid(question_id, "question_id"),
            "content_markdown": content,
            "mode": mode,
        },
    )


@router.post("/memories")
def add_memory(body: dict) -> dict[str, object]:
    if not (body.get("title") or "").strip() or not (body.get("when") or "").strip():
        raise HTTPException(400, "a memory needs a title and a date (YYYY, YYYY-MM or YYYY-MM-DD)")
    return _run_op("add_memory", body)


@router.patch("/memories/{memory_id}")
def update_memory(memory_id: str, body: dict) -> dict[str, object]:
    return _run_op("update_memory", {**body, "memory_id": _require_uuid(memory_id, "memory_id")})


@router.post("/memories/status")
def set_memories_status(body: dict) -> dict[str, object]:
    ids = [_require_uuid(i, "memory_id") for i in body.get("memory_ids") or []]
    if body.get("status") not in _MEMORY_STATUSES or not ids:
        raise HTTPException(400, "send memory_ids and a status")
    return _run_op("set_memories_status", {"memory_ids": ids, "status": body["status"]})


@router.post("/projects")
def create_project(body: dict) -> dict[str, object]:
    if not (body.get("title") or "").strip():
        raise HTTPException(400, "a project needs a title")
    return _run_op("create_project", body)


@router.post("/dependencies")
def add_dependency(body: dict) -> dict[str, object]:
    _require_uuid(body.get("task_id", ""), "task_id")
    _require_uuid(body.get("depends_on_task_id", ""), "depends_on_task_id")
    return _run_op("add_dependency", body)


@router.post("/imports")
def import_mem(body: dict) -> dict[str, object]:
    if not (body.get("source_path") or "").strip():
        raise HTTPException(400, "a Mem import needs a relative source path")
    return _run_op("import_mem", body)


# -------------------------------------------------------------- mind map
#
# An explore map: a centre (a person, or an extracted concept such as a project, product,
# organisation or topic) and what appears with it in the same notes. Strength is shared notes
# divided by sqrt(the neighbour's total notes), so ubiquitous names (Deloitte, AWS) do not
# swamp everything. People records claim person concepts through their aliases (same rule as
# person_dossier.aliases_of). Reads only, straight from PostgreSQL, so re-centring is fast.

_MAP_OWNER = {"james", "james dolence"}  # mirrors person_dossier.owner_names() default
_MAP_NODE = re.compile(r"^(c|p):([0-9a-fA-F-]{36})$")
_MAP_PER_KIND = 8
_MAP_LIMIT = 30


def _norm_name(name: object) -> str:
    return " ".join(str(name or "").split()).casefold()


def _map_people() -> list[dict]:
    rows = _query_json(
        "select coalesce(json_agg(json_build_object('id', p.id, 'name', p.display_name,"
        " 'aliases', p.metadata->'aliases')), '[]'::json)"
        " from people p join entities e on e.id=p.id where e.archived_at is null"
    ) or []
    people = []
    for row in rows:
        full = _norm_name(row["name"])
        stored = [_norm_name(a) for a in (row.get("aliases") or []) if str(a).strip()]
        base = stored or [full, full.split(" ")[0]]
        people.append({"id": row["id"], "name": row["name"],
                       "aliases": [a for a in dict.fromkeys([full, *base]) if a]})
    return people


def _alias_owner(people: list[dict]) -> dict[str, dict]:
    owners: dict[str, dict] = {}
    for person in people:
        for alias in person["aliases"]:
            owners.setdefault(alias, person)
    return owners


def _uuid_array(ids: list[str]) -> str:
    return "array[" + ",".join(f"'{i}'" for i in ids) + "]::uuid[]" if ids else "array[]::uuid[]"


def _map_center(node: str, people: list[dict]) -> dict:
    """Resolve a node id to its name, kind, name patterns and the entity ids that stand for it."""
    match = _MAP_NODE.match(node or "")
    if not match:
        raise HTTPException(400, "node must be c:<uuid> or p:<uuid>")
    prefix, ident = match.groups()
    if prefix == "p":
        person = next((p for p in people if p["id"] == ident), None)
        if person is None:
            raise HTTPException(404, "person not found")
        aliases = ", ".join(f"'{_sql_literal(a)}'" for a in person["aliases"])
        concepts = _query_json(
            "select coalesce(json_agg(id), '[]'::json) from entities"
            " where entity_type='CONCEPT' and archived_at is null and metadata->>'kind'='person'"
            f" and lower(metadata->>'name') in ({aliases})"
        ) or []
        return {"id": node, "name": person["name"], "kind": "person",
                "names": person["aliases"], "targets": [ident, *concepts]}
    row = _query_json(
        "select row_to_json(x) from (select metadata->>'name' as name, metadata->>'kind' as kind"
        f" from entities where id='{ident}' and entity_type='CONCEPT') x"
    )
    if not row:
        raise HTTPException(404, "map node not found")
    owner = _alias_owner(people).get(_norm_name(row["name"])) if row["kind"] == "person" else None
    if owner:  # a claimed name maps to its person
        return _map_center(f"p:{owner['id']}", people)
    return {"id": node, "name": row["name"], "kind": row["kind"],
            "names": [_norm_name(row["name"])], "targets": [ident]}


# Tree sizes: strongest links of the centre, then of each of those, then of each of those.
_MAP_FANOUT = {1: 30, 2: 3, 3: 2}
_MAP_FIRST_LEVEL_WITH_DEPTH = 12  # fewer first-level nodes when deeper levels share the canvas


def _person_targets(people: list[dict]) -> dict[str, list[str]]:
    """Entity ids that stand for each person: the person row plus concepts named by an alias."""
    owners = _alias_owner(people)
    if not owners:
        return {}
    aliases = ", ".join(f"'{_sql_literal(a)}'" for a in owners)
    rows = _query_json(
        "select coalesce(json_agg(json_build_object('id', id, 'name', lower(metadata->>'name'))),"
        " '[]'::json) from entities where entity_type='CONCEPT' and archived_at is null"
        f" and metadata->>'kind'='person' and lower(metadata->>'name') in ({aliases})"
    ) or []
    targets = {p["id"]: [p["id"]] for p in people}
    for row in rows:
        owner = owners.get(_norm_name(row["name"]))
        if owner:
            targets[owner["id"]].append(row["id"])
    return targets


def _neighbours(parents: dict[str, list[str]], people: list[dict]) -> dict[str, list[dict]]:
    """For each parent (node id → entity ids), its co-mentioned nodes, strongest first.

    One query for all parents. Nodes are merged per name and per person (aliases), the owner
    is dropped, and a node never lists itself.
    """
    pairs = [(key, target) for key, targets in parents.items() for target in targets]
    if not pairs:
        return {}
    values = ", ".join(f"('{key}', '{target}'::uuid)" for key, target in pairs)
    rows = _query_json(
        f"with parents(pkey, t) as (values {values}),"
        " docs as (select distinct p.pkey, r.from_entity_id d from parents p"
        "  join entity_relationships r on r.to_entity_id=p.t and r.relationship_type='MENTIONS'"
        "  join entities de on de.id=r.from_entity_id and de.archived_at is null),"
        " nb as (select docs.pkey, r.to_entity_id c, count(distinct docs.d) shared from docs"
        "  join entity_relationships r on r.from_entity_id=docs.d and r.relationship_type='MENTIONS'"
        "  where not exists (select 1 from parents p where p.pkey=docs.pkey and p.t=r.to_entity_id)"
        "  group by 1, 2 having count(distinct docs.d) >= 2),"
        " tot as (select to_entity_id c, count(distinct from_entity_id) total"
        "  from entity_relationships where relationship_type='MENTIONS'"
        "  and to_entity_id in (select c from nb) group by 1)"
        " select coalesce(json_agg(json_build_object('parent', nb.pkey, 'id', e.id,"
        "  'type', e.entity_type, 'kind', e.metadata->>'kind',"
        "  'name', coalesce(e.metadata->>'name', p.display_name),"
        "  'shared', nb.shared, 'total', tot.total)), '[]'::json)"
        " from nb join tot using (c) join entities e on e.id=nb.c left join people p on p.id=nb.c"
        " where e.archived_at is null and e.entity_type in ('CONCEPT', 'PERSON')"
    ) or []
    owners = _alias_owner(people)
    by_id = {p["id"]: p for p in people}
    merged: dict[str, dict[str, dict]] = {key: {} for key in parents}
    for row in rows:
        name = _norm_name(row["name"])
        if not name or name in _MAP_OWNER:
            continue
        kind = "person" if row["type"] == "PERSON" else (row.get("kind") or "topic")
        person = by_id.get(row["id"]) if row["type"] == "PERSON" else (
            owners.get(name) if kind == "person" else None
        )
        key = f"p:{person['id']}" if person else f"n:{name}"
        node = {"id": key if person else f"c:{row['id']}",
                "name": person["name"] if person else row["name"],
                "kind": kind, "shared": row["shared"], "total": row["total"], "key": key,
                "score": round(row["shared"] / max(row["total"], 1) ** 0.5, 3)}
        bucket = merged[row["parent"]]
        if key not in bucket or node["shared"] > bucket[key]["shared"]:
            bucket[key] = node
    return {
        parent: sorted(nodes.values(), key=lambda n: -n["score"])
        for parent, nodes in merged.items()
    }


def _pick(candidates: list[dict], taken: set[str], limit: int, per_kind: int | None) -> list[dict]:
    kept, kinds = [], {}
    for node in candidates:
        if node["key"] in taken:
            continue
        if per_kind is not None and kinds.get(node["kind"], 0) >= per_kind:
            continue
        kept.append(node)
        taken.add(node["key"])
        kinds[node["kind"]] = kinds.get(node["kind"], 0) + 1
        if len(kept) >= limit:
            break
    return kept


@router.get("/map/node")
def map_node(id: str, depth: int = 1) -> dict[str, object]:
    """The centre and up to three levels of links, each name shown once (strongest first)."""
    depth = max(1, min(int(depth), 3))
    people = _map_people()
    center = _map_center(id, people)
    person_targets = _person_targets(people)
    center_key = center["id"] if center["id"].startswith("p:") else f"n:{_norm_name(center['name'])}"
    taken = {center_key, *(f"n:{name}" for name in center["names"])}
    first = _neighbours({center["id"]: center["targets"]}, people).get(center["id"], [])
    docs = _query_json(
        "select count(distinct from_entity_id) from entity_relationships"
        f" where relationship_type='MENTIONS' and to_entity_id = any({_uuid_array(center['targets'])})"
    ) or 0
    limit = _MAP_FANOUT[1] if depth == 1 else _MAP_FIRST_LEVEL_WITH_DEPTH
    level = _pick(first, taken, limit, _MAP_PER_KIND)
    for node in level:
        node.update(level=1, parent=center["id"])
    nodes = list(level)
    for depth_level in range(2, depth + 1):
        parents = {
            node["id"]: person_targets.get(node["id"][2:], []) if node["id"].startswith("p:")
            else [node["id"][2:]]
            for node in level
        }
        found = _neighbours(parents, people)
        next_level = []
        for parent in level:  # strongest parents choose first, so shared names go to them
            for child in _pick(found.get(parent["id"], []), taken, _MAP_FANOUT[depth_level], None):
                child.update(level=depth_level, parent=parent["id"])
                next_level.append(child)
        nodes += next_level
        level = next_level
    for node in nodes:
        node.pop("key", None)
    return {"center": {k: center[k] for k in ("id", "name", "kind")} | {"docs": docs},
            "neighbours": nodes, "depth": depth}


@router.get("/map/link")
def map_link(a: str, b: str) -> dict[str, object]:
    """What connects two nodes: knowledge items and notes that mention both."""
    people = _map_people()
    left, right = _map_center(a, people), _map_center(b, people)

    def pattern(names: list[str]) -> str:
        return _sql_literal(r"\m(" + "|".join(re.escape(n) for n in names) + r")\M", 2000)

    pa, pb = pattern(left["names"]), pattern(right["names"])
    docs = (
        "(select r.from_entity_id from entity_relationships r where r.relationship_type='MENTIONS'"
        f" and r.to_entity_id = any({_uuid_array(left['targets'])})"
        " intersect select r.from_entity_id from entity_relationships r"
        f" where r.relationship_type='MENTIONS' and r.to_entity_id = any({_uuid_array(right['targets'])}))"
    )
    data = _query_json(
        "select json_build_object("
        f"'shared_notes', (select count(*) from {docs} s),"
        " 'items', coalesce((select json_agg(row_to_json(x)) from ("
        "  select ki.id, ki.item_type as type, ki.statement, ki.occurred_on,"
        "  left(kd.title, 160) as source_title, ki.source_entity_id as source_document_id"
        "  from knowledge_items ki join entities e on e.id=ki.id"
        "  left join knowledge_documents kd on kd.id=ki.source_entity_id"
        f"  where e.archived_at is null and ki.source_entity_id in {docs}"
        f"  and (ki.statement ~* '{pa}' or ki.statement ~* '{pb}')"
        f"  order by (ki.statement ~* '{pa}')::int + (ki.statement ~* '{pb}')::int desc,"
        "  ki.occurred_on desc nulls last limit 15) x), '[]'::json),"
        " 'notes', coalesce((select json_agg(row_to_json(y)) from ("
        "  select kd.id, left(kd.title, 160) as title, kd.document_type from knowledge_documents kd"
        f"  join entities e on e.id=kd.id where e.archived_at is null and kd.id in {docs}"
        "  order by e.updated_at desc limit 10) y), '[]'::json))"
    ) or {"shared_notes": 0, "items": [], "notes": []}
    return data


@router.get("/map/search")
def map_search(q: str = "") -> dict[str, object]:
    """Centres to start from: matching names, or the most-mentioned ones when q is empty."""
    people = _map_people()
    owners = _alias_owner(people)
    where = ""
    if q.strip():
        needle = _sql_literal(q.strip())
        where = f" and (c.metadata->>'name') ilike '%{needle}%'"
    rows = _query_json(
        "select coalesce(json_agg(row_to_json(x)), '[]'::json) from ("
        " select c.id, c.metadata->>'name' as name, c.metadata->>'kind' as kind,"
        " count(distinct r.from_entity_id) as mentions from entities c"
        " join entity_relationships r on r.to_entity_id=c.id and r.relationship_type='MENTIONS'"
        f" where c.entity_type='CONCEPT' and c.archived_at is null{where}"
        " group by 1, 2, 3 order by 4 desc limit 60) x"
    ) or []
    results, seen = [], set()
    needle = _norm_name(q)
    for person in people:
        if not needle or any(needle in alias for alias in person["aliases"]):
            results.append({"id": f"p:{person['id']}", "name": person["name"], "kind": "person",
                            "mentions": None})
            seen.update(person["aliases"])
    for row in rows:
        name = _norm_name(row["name"])
        if name in seen or name in _MAP_OWNER or name in owners:
            continue
        seen.add(name)
        results.append({"id": f"c:{row['id']}", "name": row["name"], "kind": row["kind"],
                        "mentions": row["mentions"]})
    return {"results": results[:24]}


@router.get("/travel")
def travel(start: str, end: str, scope: str = "ALL") -> dict[str, object]:
    """Flights in a date range (inclusive), hotel stays overlapping it, and travel charges.

    scope: WORK, PERSONAL or ALL. The tag is scope_override when James set one, otherwise the
    automatic guess (for a charge, the travel_charges_scoped view).
    """
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
    except ValueError as error:
        raise HTTPException(400, "start and end must be YYYY-MM-DD") from error
    if last < first or (last - first).days > 366:
        raise HTTPException(400, "range must be forward and at most a year")
    if scope not in ("WORK", "PERSONAL", "ALL"):
        raise HTTPException(400, "scope must be WORK, PERSONAL or ALL")
    a, b = first.isoformat(), last.isoformat()
    shown = "coalesce(scope_override, scope) as scope"
    only = "" if scope == "ALL" else f" and coalesce(scope_override, scope) = '{scope}'"
    return _query_json(
        "select json_build_object('flights', coalesce((select json_agg(row_to_json(x)) from ("
        " select id, airline, flight_date, origin, destination, flight_number, confirmation_code,"
        " departs_at, arrives_at, fare_total, currency, not_flown, "
        f"{shown} from flights"
        f" where flight_date between '{a}' and '{b}'{only}"
        " order by flight_date, departs_at nulls last, airline) x), '[]'::json),"
        " 'stays', coalesce((select json_agg(row_to_json(y)) from ("
        " select id, hotel, address, check_in, check_out, confirmation_code, total, currency, "
        f"{shown}"
        f" from hotel_stays where check_in <= '{b}' and check_out >= '{a}'{only}"
        " order by check_in) y), '[]'::json),"
        " 'charges', coalesce((select json_agg(row_to_json(z)) from ("
        " select id, kind, provider, charge_date, description, confirmation_code, total,"
        f" currency, {shown} from travel_charges_scoped"
        f" where charge_date between '{a}' and '{b}'{only}"
        " order by charge_date, description) z), '[]'::json),"
        " 'last_synced', (select max(t) from (select max(synced_at) as t from flights"
        " union all select max(synced_at) from hotel_stays"
        " union all select max(synced_at) from travel_charges) w))"
    ) or {"flights": [], "stays": [], "charges": [], "last_synced": None}


class NotFlown(BaseModel):
    not_flown: bool


@router.put("/travel/flights/{flight_id}/not-flown")
def set_flight_not_flown(flight_id: str, body: NotFlown) -> dict[str, object]:
    """Mark a booked flight as not flown (changed itinerary); kept out of the CSV."""
    return _run_op(
        "set_flight_not_flown",
        {"flight_id": _require_uuid(flight_id, "flight_id"), "not_flown": body.not_flown},
    )


class TravelScope(BaseModel):
    scope: str


@router.put("/travel/{kind}/{item_id}/scope")
def set_travel_scope(kind: str, item_id: str, body: TravelScope) -> dict[str, object]:
    """Save James's work or personal tag. Re-syncs do not overwrite it."""
    if kind not in ("flight", "stay", "charge"):
        raise HTTPException(400, "kind must be flight, stay or charge")
    if body.scope not in ("WORK", "PERSONAL"):
        raise HTTPException(400, "scope must be WORK or PERSONAL")
    return _run_op(
        "set_travel_scope",
        {"kind": kind, "item_id": _require_uuid(item_id, "item_id"), "scope": body.scope},
    )
