"""Read-only endpoints for the Metis desktop view (``/desktop``).

Everything here is a SELECT inside a read-only transaction (``SET TRANSACTION READ ONLY``), so
none of these routes can change data. They are mounted under the same
``/api/plugins/personal-assistant`` prefix as the classic UI's routes, so the login cookie and
the rest of the auth middleware apply unchanged. Writes from the desktop go through the
classic UI's existing endpoints only.

* ``GET /desktop/graph?id=...``: the neighbourhood of one node for the mind map (tags,
  relationships, task people/projects), capped per request.
* ``GET /desktop/entity/{id}``: one task, project, memory, knowledge item, concept or area.
* ``GET /desktop/note/{id}`` and ``/desktop/note/{id}/version``: a note plus its ``updated_at``
  version stamp for the desktop note editor's conflict check (the save itself uses the classic
  ``PATCH /note/{id}`` and ``PUT /note/{id}/tags`` endpoints).
* ``GET /desktop/jobs``: real background-job status: cron run results (the ``=== <start> rc=N``
  lines that run-job.sh writes; job output is never read), agent jobs, LLM activity by purpose,
  nudges and grooming runs, plus each job's schedule parsed from the crontab (read-only mount;
  only the job name and its five schedule fields are used, never the command line).
* ``GET /desktop/weather``: Pensacola, FL conditions + forecast from Open-Meteo (free, no key),
  cached in memory for 30 minutes. The NWS API that trip_assistant.py uses answers 403 from this
  server, so it is not used here. No database access.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from urllib.request import Request, urlopen
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException

router = APIRouter()

_MAX_LIMIT = 60
_CRON_DIR_ENV = "METIS_CRON_LOG_DIR"
_CRON_LINE = re.compile(r"^=== (\S+) rc=(\d+)\s*$")
_CRON_SKIP = re.compile(r"^(\S+) (paused|skipped: still running)\s*$")
_CRON_TAIL_BYTES = 256 * 1024
_JOB_NAME = re.compile(r"^[a-z0-9][a-z0-9._-]{0,80}$")

# Client-side node prefixes for each entity type (INBOX_ITEM is deliberately absent: captured
# text can be raw email, so it never shows up in the graph).
_PREFIX = {
    "KNOWLEDGE_DOCUMENT": "note", "TASK": "task", "PERSON": "p", "PROJECT": "proj",
    "MEMORY": "mem", "KNOWLEDGE_ITEM": "ki", "CONCEPT": "c", "AREA": "area",
}
_GRAPH_TYPES = tuple(_PREFIX)

_LABEL_SQL = """
case e.entity_type
  when 'KNOWLEDGE_DOCUMENT' then (select left(k.title, 160) from knowledge_documents k where k.id=e.id)
  when 'TASK' then (select left(t.title, 160) from tasks t where t.id=e.id)
  when 'PERSON' then (select p.display_name from people p where p.id=e.id)
  when 'PROJECT' then (select left(pr.title, 160) from projects pr where pr.id=e.id)
  when 'MEMORY' then (select left(m.title, 160) from memories m where m.id=e.id)
  when 'KNOWLEDGE_ITEM' then (select left(ki.statement, 160) from knowledge_items ki where ki.id=e.id)
  when 'CONCEPT' then e.metadata->>'name'
  when 'AREA' then (select a.name from areas a where a.id=e.id)
end
"""


def _dsn() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise HTTPException(503, "DATABASE_URL is not configured")
    prefix = "postgresql+psycopg://"
    return "postgresql://" + url[len(prefix):] if url.startswith(prefix) else url


def _read(sql: str, params: dict | None = None) -> list[dict]:
    """Run one SELECT in a read-only transaction and return the rows as dicts."""
    import psycopg
    from psycopg.rows import dict_row

    try:
        with psycopg.connect(_dsn(), connect_timeout=5, row_factory=dict_row) as conn:
            conn.read_only = True
            with conn.transaction():
                conn.execute("set local statement_timeout = '20s'")
                return list(conn.execute(sql, params or {}).fetchall())
    except HTTPException:
        raise
    except Exception as error:
        if "timeout" in str(error).lower() or "querycanceled" in type(error).__name__.lower():
            raise HTTPException(504, "the database did not respond in time") from error
        raise HTTPException(502, "the database rejected the read") from error


def _uuid(value: str) -> str:
    try:
        return str(UUID(value))
    except (ValueError, TypeError, AttributeError) as error:
        raise HTTPException(400, "id must be a UUID") from error


def _node_id(entity_type: str, ident: object) -> str:
    return f"{_PREFIX.get(entity_type, 'x')}:{ident}"


def _iso(value: object) -> object:
    return value.isoformat() if isinstance(value, datetime) else value


def _clean(row: dict) -> dict:
    return {k: (str(v) if isinstance(v, UUID) else _iso(v)) for k, v in row.items()}


# ---------------------------------------------------------------- graph


def _tag_graph(name: str, limit: int) -> dict:
    tag = _read("select id, name from tags where lower(name)=lower(%(n)s) limit 1", {"n": name})
    if not tag:
        raise HTTPException(404, "tag not found")
    tag_id = tag[0]["id"]
    rows = _read(
        f"""
        select e.id, e.entity_type, {_LABEL_SQL} as label, count(*) over () as total
        from entity_tags et join entities e on e.id=et.entity_id
        where et.tag_id=%(t)s and e.archived_at is null and e.entity_type = any(%(types)s)
        order by case e.entity_type when 'PROJECT' then 0 when 'TASK' then 1
          when 'KNOWLEDGE_DOCUMENT' then 2 when 'PERSON' then 3 when 'MEMORY' then 4 else 5 end,
          e.updated_at desc nulls last
        limit %(lim)s
        """,
        {"t": tag_id, "types": list(_GRAPH_TYPES), "lim": limit},
    )
    by_type = _read(
        "select e.entity_type as type, count(*) as n from entity_tags et"
        " join entities e on e.id=et.entity_id where et.tag_id=%(t)s and e.archived_at is null"
        " and e.entity_type = any(%(types)s) group by 1",
        {"t": tag_id, "types": list(_GRAPH_TYPES)},
    )
    total = int(rows[0]["total"]) if rows else 0
    return {
        "center": {"id": "tag:" + tag[0]["name"], "type": "tag", "label": tag[0]["name"]},
        "neighbours": [
            {"id": _node_id(r["entity_type"], r["id"]), "type": r["entity_type"],
             "label": r["label"] or "(untitled)", "via": "tagged"}
            for r in rows
        ],
        "total": total,
        "by_type": {r["type"]: int(r["n"]) for r in by_type},
        "truncated": total > len(rows),
    }


def _entity_graph(ident: str, limit: int) -> dict:
    center = _read(
        f"select e.id, e.entity_type, {_LABEL_SQL} as label from entities e"
        " where e.id=%(id)s and e.archived_at is null and e.entity_type = any(%(types)s)",
        {"id": ident, "types": list(_GRAPH_TYPES)},
    )
    if not center:
        raise HTTPException(404, "node not found")
    rows = _read(
        f"""
        with n as (
          select 'tag:' || t.name as nid, 'tag' as type, t.name as label, 'tagged' as via,
                 (select count(*) from entity_tags x where x.tag_id=t.id) as weight, 1 as grp
            from entity_tags et join tags t on t.id=et.tag_id where et.entity_id=%(id)s
          union all
          select o.id::text, o.entity_type, null, min(r.relationship_type), count(*), 2
            from entity_relationships r join entities o on o.id=r.to_entity_id
           where r.from_entity_id=%(id)s and o.archived_at is null and o.entity_type = any(%(types)s)
           group by o.id, o.entity_type
          union all
          select o.id::text, o.entity_type, null, min(r.relationship_type) || ' (from)', count(*), 2
            from entity_relationships r join entities o on o.id=r.from_entity_id
           where r.to_entity_id=%(id)s and o.archived_at is null and o.entity_type = any(%(types)s)
           group by o.id, o.entity_type
          union all
          select tp.person_id::text, 'PERSON', null, 'task person', 1, 0
            from task_people tp join entities o on o.id=tp.person_id
           where tp.task_id=%(id)s and o.archived_at is null
          union all
          select tp.task_id::text, 'TASK', null, 'task person', 1, 0
            from task_people tp join entities o on o.id=tp.task_id
           where tp.person_id=%(id)s and o.archived_at is null
          union all
          select t.project_id::text, 'PROJECT', null, 'project', 1, 0
            from tasks t join entities o on o.id=t.project_id
           where t.id=%(id)s and o.archived_at is null
          union all
          select t.id::text, 'TASK', null, 'project task', 1, 0
            from tasks t join entities o on o.id=t.id
           where t.project_id=%(id)s and o.archived_at is null
          union all
          select src.id::text, src.entity_type, null, 'source', 1, 0
            from knowledge_items ki join entities src on src.id=ki.source_entity_id
           where ki.id=%(id)s and src.archived_at is null and src.entity_type = any(%(types)s)
          union all
          select src.id::text, src.entity_type, null, 'source', 1, 0
            from memories m join entities src on src.id=m.source_entity_id
           where m.id=%(id)s and src.archived_at is null and src.entity_type = any(%(types)s)
        ), d as (
          select distinct on (nid) * from n where nid <> %(id)s::text order by nid, grp, weight desc
        )
        select d.nid, d.type, case when d.type = 'tag' then d.label else (select {_LABEL_SQL}
                 from entities e where e.id = d.nid::uuid) end as label, d.via, d.weight, d.grp,
               count(*) over () as total, count(*) over (partition by d.type) as type_total
          from d
         order by d.grp, d.weight desc, d.nid
        """,
        {"id": ident, "types": list(_GRAPH_TYPES)},
    )
    # Mix kinds so one busy type (e.g. 300 mentioning notes) does not crowd out the rest.
    per_type = max(4, limit // 3)
    picked, seen_types, rest = [], {}, []
    for r in rows:
        if seen_types.get(r["type"], 0) < per_type:
            seen_types[r["type"]] = seen_types.get(r["type"], 0) + 1
            picked.append(r)
        else:
            rest.append(r)
        if len(picked) >= limit:
            break
    if len(picked) < limit:
        picked += rest[: limit - len(picked)]
    c = center[0]
    by_type: dict[str, int] = {}
    for r in rows:
        by_type[r["type"]] = int(r["type_total"])
    return {
        "center": {"id": _node_id(c["entity_type"], c["id"]), "type": c["entity_type"],
                   "label": c["label"] or "(untitled)"},
        "neighbours": [
            {"id": r["nid"] if r["type"] == "tag" else _node_id(r["type"], r["nid"]),
             "type": r["type"], "label": r["label"] or "(untitled)", "via": r["via"],
             "weight": int(r["weight"] or 0)}
            for r in picked
        ],
        "total": len(rows),
        "by_type": by_type,
        "truncated": len(rows) > len(picked),
    }


@router.get("/graph")
def graph(id: str, limit: int = 24) -> dict[str, object]:
    """Neighbours of one node: ``tag:<name>`` or ``<prefix>:<uuid>`` (note, task, p, proj, mem, ki, c, area)."""
    limit = max(1, min(int(limit), _MAX_LIMIT))
    prefix, _, value = (id or "").partition(":")
    if prefix == "tag":
        if not value.strip() or len(value) > 200:
            raise HTTPException(400, "tag name required")
        return _tag_graph(value.strip(), limit)
    if prefix not in set(_PREFIX.values()):
        raise HTTPException(400, "id must be tag:<name> or <type>:<uuid>")
    return _entity_graph(_uuid(value), limit)


# ---------------------------------------------------------------- entity


@router.get("/entity/{ident}")
def entity(ident: str) -> dict[str, object]:
    """One task, project, memory, knowledge item, concept or area for the desktop item window."""
    ident = _uuid(ident)
    head = _read(
        "select e.id, e.entity_type, e.updated_at from entities e"
        " where e.id=%(id)s and e.archived_at is null", {"id": ident}
    )
    if not head or head[0]["entity_type"] not in {"TASK", "PROJECT", "MEMORY", "KNOWLEDGE_ITEM",
                                                   "CONCEPT", "AREA"}:
        raise HTTPException(404, "not found")
    kind = head[0]["entity_type"]
    queries = {
        "TASK": "select t.title as label, t.status, t.due_at, t.description, t.completed_at,"
                " t.recurrence_rule, t.importance, t.urgency, t.project_id,"
                " t.area_id, t.estimated_minutes, t.scheduled_at, t.waiting_for_person_id,"
                " (select pr.title from projects pr where pr.id=t.project_id) as project,"
                " (select a.name from areas a where a.id=t.area_id) as area,"
                " (select p.display_name from people p where p.id=t.waiting_for_person_id) as waiting_for"
                " from tasks t where t.id=%(id)s",
        "PROJECT": "select pr.title as label, pr.status, pr.summary, pr.description,"
                   " pr.desired_outcome, pr.success_criteria, pr.target_date,"
                   " (select count(*) from tasks t join entities te on te.id=t.id where"
                   "  t.project_id=pr.id and te.archived_at is null and t.status not in"
                   "  ('DONE','CANCELLED')) as open_tasks from projects pr where pr.id=%(id)s",
        "MEMORY": "select m.title as label, m.description, m.occurred_on, m.status, m.starred,"
                  " m.source_entity_id from memories m where m.id=%(id)s",
        "KNOWLEDGE_ITEM": "select left(ki.statement, 400) as label, ki.item_type, ki.statement,"
                          " ki.detail, ki.occurred_on, ki.source_entity_id,"
                          " (select k.title from knowledge_documents k where k.id=ki.source_entity_id)"
                          " as source_title from knowledge_items ki where ki.id=%(id)s",
        "CONCEPT": "select e.metadata->>'name' as label, e.metadata->>'kind' as concept_kind,"
                   " (select count(distinct r.from_entity_id) from entity_relationships r"
                   "  where r.to_entity_id=e.id and r.relationship_type='MENTIONS') as mentions"
                   " from entities e where e.id=%(id)s",
        "AREA": "select a.name as label, a.description, a.status from areas a where a.id=%(id)s",
    }
    rows = _read(queries[kind], {"id": ident})
    if not rows:
        raise HTTPException(404, "not found")
    tags = _read(
        "select t.name from entity_tags et join tags t on t.id=et.tag_id"
        " where et.entity_id=%(id)s order by t.name", {"id": ident}
    )
    out = _clean(rows[0])
    return {"entity": {"id": ident, "node": _node_id(kind, ident), "type": kind,
                       "updated_at": _iso(head[0]["updated_at"]), **out,
                       "tags": [t["name"] for t in tags]}}


# ---------------------------------------------------------------- note (editor snapshot)

_NOTE_HEAD = (
    "select k.id, k.title, k.document_type, k.content_hash, e.updated_at"
    " from knowledge_documents k join entities e on e.id=k.id"
    " where k.id=%(id)s and e.archived_at is null"
)


@router.get("/note/{ident}")
def note(ident: str) -> dict[str, object]:
    """One note for the desktop editor: title, type, Markdown, tags and the version stamp.

    ``updated_at`` (entities.updated_at, bumped by every knowledge_document update) is what the
    editor compares before saving, so a note changed elsewhere is never overwritten. Unlike the
    classic ``GET /note/{id}`` this does not record an open. Saves go through the classic
    ``PATCH /note/{id}`` and ``PUT /note/{id}/tags`` endpoints.
    """
    ident = _uuid(ident)
    rows = _read(
        "select k.id, k.title, k.document_type, k.content_hash, k.content_markdown, e.updated_at,"
        " coalesce((select array_agg(t.name order by t.name) from entity_tags et"
        "  join tags t on t.id=et.tag_id where et.entity_id=k.id), '{}') as tags"
        " from knowledge_documents k join entities e on e.id=k.id"
        " where k.id=%(id)s and e.archived_at is null", {"id": ident}
    )
    if not rows:
        raise HTTPException(404, "note not found")
    row = rows[0]
    out = _clean({k: v for k, v in row.items() if k != "tags"})
    out["tags"] = list(row["tags"] or [])
    return {"note": out}


@router.get("/note/{ident}/version")
def note_version(ident: str) -> dict[str, object]:
    """Just the version stamp (updated_at, content_hash, title) for the pre-save conflict check."""
    ident = _uuid(ident)
    rows = _read(_NOTE_HEAD, {"id": ident})
    if not rows:
        raise HTTPException(404, "note not found")
    return {"version": _clean(rows[0])}


# ---------------------------------------------------------------- jobs


def _cron_status(now: datetime) -> dict[str, object]:
    folder = os.environ.get(_CRON_DIR_ENV, "").strip()
    if not folder or not Path(folder).is_dir():
        return {"available": False,
                "reason": "cron logs are not mounted into the UI container"}
    jobs = []
    for path in sorted(Path(folder).glob("*.log")):
        name = path.stem
        if not _JOB_NAME.match(name):
            continue
        try:
            with path.open("rb") as handle:
                size = handle.seek(0, 2)
                handle.seek(max(0, size - _CRON_TAIL_BYTES))
                text = handle.read().decode("utf-8", "replace")
        except OSError:
            continue
        runs, skipped = [], 0
        for line in text.splitlines():
            match = _CRON_LINE.match(line)  # only run-job.sh's own status lines are parsed
            if match:
                try:
                    runs.append((datetime.fromisoformat(match.group(1)), int(match.group(2))))
                except ValueError:
                    pass
            elif _CRON_SKIP.match(line):
                skipped += 1
        if not runs:
            jobs.append({"name": name, "runs": 0})
            continue
        runs.sort()
        last_at, last_rc = runs[-1]
        gaps = [(b[0] - a[0]).total_seconds() for a, b in zip(runs[-12:], runs[-11:])]
        typical = median(gaps) if gaps else None
        day = now - timedelta(hours=24)
        recent = [r for r in runs if r[0] >= day]
        fails = [r for r in runs if r[1] != 0]
        age = (now - last_at).total_seconds()
        jobs.append({
            "name": name,
            "last_start": last_at.isoformat(),
            "last_rc": last_rc,
            "runs_24h": len(recent),
            "failed_24h": sum(1 for r in recent if r[1] != 0),
            "last_failure": fails[-1][0].isoformat() if fails else None,
            "typical_interval_s": int(typical) if typical else None,
            # Late: no run for three typical intervals (and at least an hour past one).
            "stale": bool(typical and age > max(3 * typical, typical + 3600)),
            "recent": [{"start": r[0].isoformat(), "rc": r[1]} for r in runs[-8:]],
        })
    return {"available": True, "jobs": jobs}


@router.get("/jobs")
def jobs() -> dict[str, object]:
    now = datetime.now(timezone.utc)
    agent = _read(
        "select id, kind, status, left(task, 200) as task, left(result_title, 200) as result_title,"
        " left(error, 300) as error, attempts, created_at, started_at, finished_at"
        " from agent_jobs order by created_at desc limit 15"
    )
    llm = _read(
        "select purpose, count(*) filter (where created_at > now() - interval '24 hours') as n_24h,"
        " count(*) as n_7d, count(*) filter (where not success) as failed_7d,"
        " max(created_at) as last_at, max(created_at) filter (where not success) as last_failed_at"
        " from llm_calls where created_at > now() - interval '7 days'"
        " group by purpose order by max(created_at) desc"
    )
    nudges = _read(
        "select feature, count(*) as n_7d, count(*) filter (where status='SENT') as sent_7d,"
        " max(coalesce(sent_at, created_at)) as last_at from nudges"
        " where created_at > now() - interval '7 days' group by feature order by 4 desc"
    )
    grooming = _read(
        "select run_id, count(*) as suggestions, count(*) filter (where status='PENDING') as pending,"
        " min(created_at) as started_at from grooming_suggestions where run_id is not null"
        " group by run_id order by min(created_at) desc limit 8"
    )
    return {
        "generated_at": now.isoformat(),
        "cron": _cron_status(now),
        "schedule": _crontab_schedules(now),
        "agent_jobs": [_clean(r) for r in agent],
        "llm": [_clean(r) for r in llm],
        "nudges": [_clean(r) for r in nudges],
        "grooming_runs": [_clean(r) for r in grooming],
    }


# ---------------------------------------------------------------- crontab schedule

_CRONTAB_ENV = "METIS_CRONTAB"
_CENTRAL = ZoneInfo("America/Chicago")
_NAMES = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8,
    "sep": 9, "oct": 10, "nov": 11, "dec": 12,
    "sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6,
}
_ENV_LINE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$")
_MACROS = {"@yearly": "0 0 1 1 *", "@annually": "0 0 1 1 *", "@monthly": "0 0 1 * *",
           "@weekly": "0 0 * * 0", "@daily": "0 0 * * *", "@midnight": "0 0 * * *",
           "@hourly": "0 * * * *"}


def _cron_field(text: str, low: int, high: int) -> set[int] | None:
    """One cron field -> the set of allowed values (None = '*' unrestricted)."""
    if text == "*":
        return None
    out: set[int] = set()
    for part in text.split(","):
        rng, _, step_text = part.partition("/")
        step = int(step_text) if step_text else 1
        if step < 1:
            raise ValueError("bad step")
        if rng == "*":
            start, end = low, high
        elif "-" in rng:
            a, b = rng.split("-", 1)
            start, end = _cron_value(a), _cron_value(b)
        else:
            start = _cron_value(rng)
            end = high if step_text else start
        if start < low or end > high or start > end:
            raise ValueError("out of range")
        out.update(range(start, end + 1, step))
    return out


def _cron_value(text: str) -> int:
    text = text.strip().lower()
    return _NAMES[text] if text in _NAMES else int(text)


def parse_cron(expr: str) -> dict[str, set[int] | None]:
    fields = expr.split()
    if len(fields) != 5:
        raise ValueError("need five fields")
    dow = _cron_field(fields[4], 0, 7)
    if dow is not None and 7 in dow:
        dow = (dow - {7}) | {0}
    return {"minute": _cron_field(fields[0], 0, 59), "hour": _cron_field(fields[1], 0, 23),
            "dom": _cron_field(fields[2], 1, 31), "month": _cron_field(fields[3], 1, 12),
            "dow": dow, "dom_star": fields[2] == "*", "dow_star": fields[4] == "*"}


def _day_ok(spec: dict, day: datetime) -> bool:
    if spec["month"] is not None and day.month not in spec["month"]:
        return False
    dom_ok = spec["dom"] is None or day.day in spec["dom"]
    dow_ok = spec["dow"] is None or (day.isoweekday() % 7) in spec["dow"]
    if not spec["dom_star"] and not spec["dow_star"]:
        return dom_ok or dow_ok  # cron: both restricted -> either matches
    return dom_ok and dow_ok


def next_runs(expr: str, after: datetime, zone: ZoneInfo = _CENTRAL, count: int = 1) -> list[datetime]:
    """The next ``count`` wall-clock matches of a cron expression in ``zone`` (searches 400 days)."""
    spec = parse_cron(expr)
    minutes = sorted(spec["minute"]) if spec["minute"] is not None else list(range(60))
    hours = sorted(spec["hour"]) if spec["hour"] is not None else list(range(24))
    local = after.astimezone(zone).replace(tzinfo=None, second=0, microsecond=0) + timedelta(minutes=1)
    found: list[datetime] = []
    day = local.replace(hour=0, minute=0)
    for _ in range(400):
        if _day_ok(spec, day):
            for hh in hours:
                for mm in minutes:
                    cand = day.replace(hour=hh, minute=mm)
                    if cand < local:
                        continue
                    aware = cand.replace(tzinfo=zone)
                    if found and aware <= found[-1]:
                        continue
                    found.append(aware)
                    if len(found) >= count:
                        return found
        day += timedelta(days=1)
    return found


def describe_cron(expr: str) -> str:
    """A short human reading of the common shapes; falls back to the expression itself."""
    m, h, dom, mon, dow = expr.split()
    days = {"*": "", "1": " Mon", "0": " Sun", "7": " Sun", "1-5": " weekdays", "6": " Sat"}
    when_days = days.get(dow, f" dow {dow}") if dom == "*" and mon == "*" else ""
    if dom != "*" or mon != "*":
        return expr
    if h == "*" and dow == "*":
        if m.startswith("*/"):
            return f"every {m[2:]} min"
        vals = m.split(",")
        if len(vals) > 1 and all(v.isdigit() for v in vals):
            gaps = {(int(b) - int(a)) for a, b in zip(vals, vals[1:])}
            if len(gaps) == 1 and 60 % len(vals) == 0:
                return f"every {60 // len(vals)} min (:{int(vals[0]):02d})"
            return "hourly at " + ", ".join(f":{int(v):02d}" for v in vals)
        if m.isdigit():
            return f"hourly at :{int(m):02d}"
        return expr
    if all(x.isdigit() for x in m.split(",")) and all(x.isdigit() for x in h.split(",")):
        hs = [int(x) for x in h.split(",")]
        ms = [int(x) for x in m.split(",")]
        if len(hs) > 2 and len(ms) == 1:
            gaps = {b - a for a, b in zip(hs, hs[1:])}
            if len(gaps) == 1:
                return f"every {gaps.pop()}h at :{ms[0]:02d} (from {hs[0]:02d}:{ms[0]:02d})" + when_days
        times = ", ".join(f"{hh:02d}:{mm:02d}" for hh in hs for mm in ms)
        return ("daily " + times) if dow == "*" else f"every{when_days} {times}"
    return expr


def _crontab_schedules(now: datetime) -> dict[str, object]:
    path = os.environ.get(_CRONTAB_ENV, "").strip()
    if not path or not Path(path).is_file():
        return {"available": False, "reason": "the crontab is not mounted into the UI container"}
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {"available": False, "reason": "the crontab could not be read"}
    env: dict[str, str] = {}
    zone = _CENTRAL
    out: dict[str, list[dict]] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = _ENV_LINE.match(line)
        if match and not line.split()[0][:1].isdigit() and not line.startswith(("*", "@")):
            key, value = match.group(1), match.group(2).strip().strip('"').strip("'")
            if key == "CRON_TZ":
                try:
                    zone = ZoneInfo(value)
                except Exception:
                    pass
            elif key == "J":  # only the job-runner path is kept, never other variables
                env["J"] = value
            continue
        parts = line.split()
        if parts[0] in _MACROS:
            expr, rest = _MACROS[parts[0]], parts[1:]
        elif len(parts) >= 6:
            expr, rest = " ".join(parts[:5]), parts[5:]
        else:
            continue
        runner = rest[0] if rest else ""
        if runner == "$J" or runner.endswith("/run-job.sh") or runner == env.get("J"):
            name = rest[1] if len(rest) > 1 else ""
        else:
            continue  # not a run-job.sh job: nothing safe to name it by
        if not _JOB_NAME.match(name):
            continue
        try:
            nxt = next_runs(expr, now, zone, 1)
            desc = describe_cron(expr)
        except (ValueError, KeyError):
            nxt, desc = [], expr
        out.setdefault(name, []).append({
            "expr": expr, "describe": desc,
            "next_run": nxt[0].isoformat() if nxt else None,
        })
    schedules = []
    for name, entries in out.items():
        upcoming = [e["next_run"] for e in entries if e["next_run"]]
        schedules.append({"name": name, "entries": entries,
                          "next_run": min(upcoming, key=lambda v: datetime.fromisoformat(v)) if upcoming else None})
    return {"available": True, "timezone": str(zone.key), "jobs": schedules}


@router.get("/schedule")
def schedule() -> dict[str, object]:
    return _crontab_schedules(datetime.now(timezone.utc))


# ---------------------------------------------------------------- weather

_WEATHER_TTL = 30 * 60
_WEATHER_RETRY = 5 * 60
_WEATHER_STALE_MAX = 6 * 60 * 60
_WEATHER_URL = (
    "https://api.open-meteo.com/v1/forecast?latitude=30.4213&longitude=-87.2169"
    "&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,"
    "wind_speed_10m,wind_gusts_10m,precipitation,is_day"
    "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,"
    "sunrise,sunset&forecast_days=3"
    "&temperature_unit=fahrenheit&wind_speed_unit=mph&precipitation_unit=inch"
    "&timezone=America%2FChicago"
)
_WMO = {
    0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Freezing fog",
    51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle", 56: "Freezing drizzle",
    57: "Freezing drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain",
    67: "Freezing rain", 71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Rain showers", 81: "Rain showers", 82: "Violent rain showers", 85: "Snow showers",
    86: "Snow showers", 95: "Thunderstorms", 96: "Thunderstorms with hail",
    99: "Thunderstorms with hail",
}
_weather_lock = threading.Lock()
_weather_cache: dict[str, object] = {"at": 0.0, "data": None, "failed_at": 0.0, "error": None}


def _fetch_weather() -> dict[str, object]:
    request = Request(_WEATHER_URL, headers={"User-Agent": "Metis personal assistant (self-hosted)"})
    with urlopen(request, timeout=8) as response:  # noqa: S310 - fixed Open-Meteo URL
        raw = json.loads(response.read(512 * 1024))
    cur = raw.get("current") or {}
    daily = raw.get("daily") or {}
    days = []
    for i, day in enumerate(daily.get("time") or []):
        def pick(key: str):
            values = daily.get(key) or []
            return values[i] if i < len(values) else None
        code = pick("weather_code")
        days.append({
            "date": day, "code": code, "summary": _WMO.get(code, "—") if code is not None else "—",
            "high_f": pick("temperature_2m_max"), "low_f": pick("temperature_2m_min"),
            "precip_prob": pick("precipitation_probability_max"),
            "sunrise": pick("sunrise"), "sunset": pick("sunset"),
        })
    code = cur.get("weather_code")
    return {
        "location": "Pensacola, FL",
        "timezone": "America/Chicago",
        "source": "Open-Meteo",
        "observed_at": cur.get("time"),
        "current": {
            "temp_f": cur.get("temperature_2m"), "feels_f": cur.get("apparent_temperature"),
            "humidity": cur.get("relative_humidity_2m"), "code": code,
            "summary": _WMO.get(code, "—") if code is not None else "—",
            "wind_mph": cur.get("wind_speed_10m"), "gust_mph": cur.get("wind_gusts_10m"),
            "precip_in": cur.get("precipitation"), "is_day": cur.get("is_day"),
        },
        "days": days,
    }


def weather_payload(now: float | None = None, fetch=_fetch_weather) -> dict[str, object]:
    now = time.time() if now is None else now
    with _weather_lock:
        data, at = _weather_cache["data"], float(_weather_cache["at"] or 0)
        if data is not None and now - at < _WEATHER_TTL:
            return {"available": True, **data, "fetched_at": at, "cached": True}
        if now - float(_weather_cache["failed_at"] or 0) >= _WEATHER_RETRY:
            try:
                data = fetch()
                _weather_cache.update(at=now, data=data, failed_at=0.0, error=None)
                return {"available": True, **data, "fetched_at": now, "cached": False}
            except Exception as error:  # network, HTTP or JSON problems: report, never raise
                _weather_cache.update(failed_at=now, error=type(error).__name__)
        data, at = _weather_cache["data"], float(_weather_cache["at"] or 0)
        if data is not None and now - at < _WEATHER_STALE_MAX:
            return {"available": True, **data, "fetched_at": at, "cached": True, "stale": True}
        return {"available": False, "reason": "weather service unreachable"
                f" ({_weather_cache['error'] or 'unknown error'})"}


@router.get("/weather")
def weather() -> dict[str, object]:
    out = weather_payload()
    if out.get("fetched_at"):
        out["fetched_at"] = datetime.fromtimestamp(float(out["fetched_at"]), timezone.utc).isoformat()
    return out
