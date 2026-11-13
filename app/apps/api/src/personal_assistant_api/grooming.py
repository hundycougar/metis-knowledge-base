"""Tag grooming: keep James's tag vocabulary consistent (Metis grooming, 2026-10-30).

    python -m personal_assistant_api.grooming run [--dry-run] [--csv PATH] [--run-id ID]
    python -m personal_assistant_api.grooming reverse (--run-id ID | --alias NAME) [--dry-run]
    python -m personal_assistant_api.grooming decide <suggestion-id> merge|keep|dismiss [--into TAG]
    python -m personal_assistant_api.grooming digest      # one line for the morning digest

Auto-merges ONLY three safe kinds of duplicate into one canonical tag:
  (a) spellings that differ only by hyphens / spaces / underscores  (aws-costs ~ aws costs)
  (b) singular vs plural of the last word                           (ai-agent ~ ai-agents)
  (c) spellings joined by an ACTIVE entity alias                    (cca -> covered-california)
The canonical is the full-name form when (c) names one, otherwise the most-used spelling, and only
when it is used at least 5x more than every other acceptable spelling. Everything else (ties,
typos, abbreviations, title-like tags, tags that name a project, proposed entity aliases) goes to
the Review tab "Grooming" queue. Protected tags (system tags and every tag named in job code or
prompts) are never auto-merged.

A merge moves every link onto the canonical tag (de-duplicating), records an ACTIVE tag_aliases
row (so later writes of the old spelling land on the canonical) with the full list of affected
entities, writes an audit event, and only then removes the empty alias tag. ``reverse`` restores
the alias tag with its original id and its exact links. Entity rows are never touched.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from personal_assistant_api.core import ENGINE_SLUGS
from personal_assistant_api.database import session_factory

RATIO_GUARD = 5  # canonical must be used >= 5x every other acceptable spelling
MAX_AUTO_CLUSTER = 8
LOCK_KEY = 703_515_030  # pg advisory lock: one grooming run at a time
SYSTEM_ACTOR = ("SYSTEM", "grooming")

# System tags and tags referenced by name in job code / prompts (built 2026-10-30 by scanning
# apps/api/src, the dashboard plugin, ~/.hermes/scripts, ~/metis/bin and hermes/ for tag-like
# literals and intersecting with existing tag names; see backups/pre-grooming-20261030/
# protected_tags.json). Never auto-merged in either direction.
PROTECTED_TAGS = frozenset(
    """
adr ai-digest ai-sprint alerts amazon-connect analysis api arkansas atlanta aws-costs background
backups calendar california candidates claude cli comparison context costs cron curriculum
daily-view data decision decisions development discord document draft email exchange family
feedback filters finance git gmail google health hermes hermes-agent hotel hr jp json
knowledge-import latency learning links linux localhost location low-value markdown maryland mcp
md meeting meetings mem metadata metis notes now openai openrouter oregon organization people
personal personal-assistant plan planning plugins postgres priorities priority production project
projects proposals python queues quiz-bank receipt research retrieval rollback s3 sacramento scope
screenshot search sql success suggestions sync tasks terminal timezone tools travel trip-brief uber
usage variant vendor video vision voice-guide wahbe washington work
""".split()
) | ENGINE_SLUGS

# Words whose "plural" is a different word; never singularised.
_PLURAL_STOP = frozenset(
    """news goods means series species sales windows teams glasses lens physics ethics
    economics politics logistics analytics diabetes ios macos chaos atlas canvas alias bias
    status bonus virus campus focus thanks arms jobs terms""".split()
)
_SPLIT = re.compile(r"[\s\-_]+")
_ALNUM = re.compile(r"[^0-9a-z]+")


# ───────────────────────────────────────────────────────────── normalisation ──
def words(name: str) -> list[str]:
    return [w for w in _SPLIT.split(name.strip().casefold()) if w]


def singular(word: str) -> str:
    if len(word) < 4 or word in _PLURAL_STOP or not word.isalpha():
        return word
    if word.endswith(("ss", "us", "is", "ics")):
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("ches", "shes", "xes", "zes", "sses")):
        return word[:-2]
    if word.endswith("s"):
        return word[:-1]
    return word


def nk(name: str) -> str:
    """Hyphen/space/underscore-insensitive key (rule a)."""
    return "".join(words(name))


def pk(name: str) -> str:
    """Rule (b): as nk, with the last word singularised."""
    parts = words(name)
    if not parts:
        return ""
    return "".join(parts[:-1] + [singular(parts[-1])])


def akey(name: str) -> str:
    """Key used to match tags against entity-alias names (punctuation-insensitive)."""
    parts = [w for w in _ALNUM.split(name.casefold()) if w]
    if not parts:
        return ""
    return "".join(parts[:-1] + [singular(parts[-1])])


def style_ok(name: str) -> bool:
    """A canonical tag must be lowercase-hyphenated (no spaces, underscores or '#')."""
    return bool(name) and re.fullmatch(r"[0-9a-z][0-9a-z.+&'/-]*", name) is not None


def tagify(name: str) -> str:
    return "-".join(w for w in _ALNUM.split(name.casefold()) if w)


def damerau(a: str, b: str, cap: int = 3) -> int:
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev2: list[int] = []
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
    return prev[len(b)]


def prefix_abbrev(abbrev: str, parts: list[str]) -> bool:
    """True if ``abbrev`` is non-empty prefixes of every word, in order (covca = cov+ca).

    Either all initials (sbr = skills-based-routing) or the last word contributes at least two
    letters (coveredca = covered+ca); "teams" = team+s or "verint" = verin+t do not count.
    """
    @_memo
    def go(i: int, k: int, sizes: tuple[int, ...]) -> bool:
        if k == len(parts):
            return i == len(abbrev) and (all(n == 1 for n in sizes) or sizes[-1] >= 2)
        word = parts[k]
        for n in range(1, min(len(word), len(abbrev) - i) + 1):
            if abbrev[i : i + n] != word[:n]:
                break
            if go(i + n, k + 1, (*sizes, n)):
                return True
        return False

    return len(abbrev) >= 3 and abbrev not in parts and go(0, 0, ())


def _memo(fn):  # tiny lru_cache stand-in that is re-created per call of prefix_abbrev
    cache: dict = {}

    def wrapper(*args):
        if args not in cache:
            cache[args] = fn(*args)
        return cache[args]

    return wrapper


# ───────────────────────────────────────────────────────────────── loading ──
@dataclass
class Tag:
    id: UUID
    name: str
    uses: int
    description: str | None = None


@dataclass
class Plan:
    run_id: str
    merges: list[dict] = field(default_factory=list)  # auto merges (alias -> canonical)
    suggestions: list[dict] = field(default_factory=list)
    notes: Counter = field(default_factory=Counter)


def load_tags(session: Session) -> dict[str, Tag]:
    rows = session.execute(
        text(
            "SELECT t.id, t.name, t.description, count(et.entity_id) AS uses FROM tags t "
            "LEFT JOIN entity_tags et ON et.tag_id = t.id GROUP BY t.id"
        )
    ).mappings()
    return {r["name"]: Tag(r["id"], r["name"], int(r["uses"]), r["description"]) for r in rows}


def _tables_ready(session: Session) -> bool:
    return (
        session.execute(text("SELECT to_regclass('public.tag_aliases')")).scalar() is not None
        and session.execute(text("SELECT to_regclass('public.grooming_suggestions')")).scalar()
        is not None
    )


def _decided_pairs(session: Session) -> set[frozenset[str]]:
    """Tag pairs James kept apart or dismissed: never auto-merged, never re-suggested."""
    pairs: set[frozenset[str]] = set()
    rows = session.execute(
        text(
            "SELECT payload FROM grooming_suggestions WHERE status IN ('KEPT','DISMISSED') "
            "AND decided_by IS DISTINCT FROM 'grooming' "
            "AND kind IN ('TAG_MERGE','TAG_TYPO','TITLE')"
        )
    ).scalars()
    for payload in rows:
        members = [str(m) for m in (payload or {}).get("members", [])]
        for i, a in enumerate(members):
            for b in members[i + 1 :]:
                pairs.add(frozenset((a, b)))
    return pairs


def _reversed_aliases(session: Session) -> set[str]:
    return set(
        session.execute(
            text("SELECT alias_name FROM tag_aliases WHERE status IN ('RETRACTED','REJECTED')")
        ).scalars()
    )


def _alias_targets(session: Session) -> dict[str, set[str]]:
    """akey(alias name) -> akeys of canonical names, from ACTIVE entity aliases."""
    targets: dict[str, set[str]] = defaultdict(set)
    rows = session.execute(
        text("SELECT alias_name, canonical_name FROM entity_aliases WHERE status = 'ACTIVE'")
    )
    for alias_name, canonical_name in rows:
        a, c = akey(str(alias_name)), akey(str(canonical_name))
        if a and c and a != c and len(a) >= 2:
            targets[a].add(c)
    return targets


# ──────────────────────────────────────────────────────────────── planning ──
class _UF:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def relation(alias: str, canonical: str, alias_targets: dict[str, set[str]]) -> str | None:
    """Which auto-merge rule directly joins alias -> canonical (None if only by a chain)."""
    if nk(alias) == nk(canonical):
        return "hyphen-space"
    if pk(alias) == pk(canonical):
        return "plural"
    targets = alias_targets.get(akey(alias), set())
    if len(targets) == 1 and akey(canonical) in targets:
        return "entity-alias"
    reverse_targets = alias_targets.get(akey(canonical), set())
    if len(reverse_targets) == 1 and akey(alias) in reverse_targets:
        return "entity-alias"  # canonical is the full-name alias of an abbreviated entity name
    return None


def _fingerprint(kind: str, *parts: str) -> str:
    return kind + ":" + "|".join(parts)


def plan(session: Session, run_id: str) -> Plan:
    tags = load_tags(session)
    result = Plan(run_id)
    decided = _decided_pairs(session)
    reversed_aliases = _reversed_aliases(session)
    alias_targets = _alias_targets(session)
    uf = _UF()
    by_nk: dict[str, list[str]] = defaultdict(list)
    by_pk: dict[str, list[str]] = defaultdict(list)
    by_akey: dict[str, list[str]] = defaultdict(list)
    for name in tags:
        by_nk[nk(name)].append(name)
        by_pk[pk(name)].append(name)
        by_akey[akey(name)].append(name)
    for group in list(by_nk.values()) + list(by_pk.values()):
        for other in group[1:]:
            uf.union(group[0], other)
    full_keys: dict[str, set[str]] = defaultdict(set)  # cluster root -> full-name akeys
    for name in tags:
        targets = alias_targets.get(akey(name), set())
        if len(targets) != 1:
            continue
        (target,) = targets
        for other in by_akey.get(target, []):
            uf.union(name, other)
            full_keys[other].add(target)
    clusters: dict[str, list[str]] = defaultdict(list)
    for name in tags:
        clusters[uf.find(name)].append(name)
    roots_full: dict[str, set[str]] = defaultdict(set)
    for name, keys in full_keys.items():
        roots_full[uf.find(name)] |= keys

    clustered: set[frozenset[str]] = set()
    for root, members in clusters.items():
        if len(members) < 2:
            continue
        members.sort(key=lambda n: (-tags[n].uses, n))
        for i, a in enumerate(members):
            for b in members[i + 1 :]:
                clustered.add(frozenset((a, b)))
        _plan_cluster(result, tags, members, roots_full.get(root, set()), alias_targets,
                      decided, reversed_aliases)

    _plan_typos(session, result, tags, clustered, decided)
    _plan_abbreviations(result, tags, clustered, decided, alias_targets)
    _plan_titles(result, tags, decided)
    _plan_project_refs(session, result, tags)
    _plan_entity_aliases(session, result)
    return result


def _queue_tags(result: Plan, kind: str, members: list[str], canonical: str | None,
                tags: dict[str, Tag], reason: str, method: str) -> None:
    ordered = sorted(members)
    result.suggestions.append(
        {
            "kind": kind,
            "subject_ids": [str(tags[m].id) for m in ordered if m in tags],
            "title": (
                f"Merge {', '.join(m for m in members if m != canonical)} into {canonical}"
                if canonical
                else f"Tag {members[0]}"
            ),
            "fingerprint": _fingerprint(kind, *ordered),
            "payload": {
                "members": members,
                "uses": {m: tags[m].uses for m in members if m in tags},
                "canonical": canonical,
                "method": method,
                "reason": reason,
            },
        }
    )


def _plan_cluster(result: Plan, tags: dict[str, Tag], members: list[str], full: set[str],
                  alias_targets: dict[str, set[str]], decided: set[frozenset[str]],
                  reversed_aliases: set[str]) -> None:
    protected = [m for m in members if m in PROTECTED_TAGS]
    acceptable = [m for m in members if style_ok(m)]
    full_named = [m for m in acceptable if akey(m) in full]
    canonical: str | None = None
    reason = ""
    if full_named:
        canonical = full_named[0]  # members are sorted by uses desc
        reason = "full name (entity alias)"
        # Entity canonicals are sometimes the abbreviation (TX SOS <- Texas SOS): James wants
        # full names, so a longer spelling joined by an entity alias wins unless it merely adds
        # a qualifier to the canonical (covered-california-cca keeps covered-california).
        longer = [
            m for m in acceptable
            if m != canonical and len(nk(m)) > len(nk(canonical)) and nk(canonical) not in nk(m)
            and relation(m, canonical, alias_targets) == "entity-alias"
        ]
        if longer:
            longer.sort(key=lambda n: (-len(nk(n)), -tags[n].uses, n))
            canonical, reason = longer[0], "full name (entity alias; longer spelling)"
    elif acceptable:
        top = acceptable[0]
        rivals = [m for m in acceptable[1:] if tags[m].uses * RATIO_GUARD > tags[top].uses]
        if rivals:
            reason = f"usage too close ({top} {tags[top].uses} vs {rivals[0]} " \
                     f"{tags[rivals[0]].uses}; needs {RATIO_GUARD}x)"
            _queue_tags(result, "TAG_MERGE", members, top, tags, reason, "ratio-guard")
            result.notes["queued_ratio_guard"] += 1
            return
        canonical, reason = top, "most used"
    else:
        canonical = members[0]
        _queue_tags(result, "TAG_MERGE", members, tagify(canonical), tags,
                    "no lowercase-hyphenated spelling exists", "style")
        result.notes["queued_style"] += 1
        return
    if protected:
        _queue_tags(result, "TAG_MERGE", members, canonical, tags,
                    f"protected tag(s): {', '.join(protected)}", "protected")
        result.notes["queued_protected"] += 1
        return
    if len(members) > MAX_AUTO_CLUSTER:
        _queue_tags(result, "TAG_MERGE", members, canonical, tags,
                    f"large cluster ({len(members)} spellings)", "large-cluster")
        result.notes["queued_large"] += 1
        return
    leftovers: list[str] = []
    for alias in members:
        if alias == canonical:
            continue
        method = relation(alias, canonical, alias_targets)
        if method == "hyphen-space" and _risky_split(alias, canonical):
            method = None  # medical vs medi-cal: a plain word must not merge into a split name
        if (
            method is None
            or frozenset((alias, canonical)) in decided
            or alias in reversed_aliases
        ):
            if alias not in reversed_aliases and frozenset((alias, canonical)) not in decided:
                leftovers.append(alias)
            continue
        result.merges.append(
            {
                "alias": alias,
                "canonical": canonical,
                "method": method,
                "confidence": 1.0 if method != "entity-alias" else 0.95,
                "alias_uses": tags[alias].uses,
                "canonical_uses": tags[canonical].uses,
                "reason": reason,
            }
        )
    if leftovers:
        _queue_tags(result, "TAG_MERGE", [canonical, *leftovers], canonical, tags,
                    "joined only through another spelling", "chain")
        result.notes["queued_chain"] += 1


def _risky_split(alias: str, canonical: str) -> bool:
    """A one-word alias joining a canonical split into short pieces (medical -> medi-cal)."""
    return len(words(alias)) == 1 and len(words(canonical)) > 1 and any(
        len(w) < 4 for w in words(canonical)
    )


def _typo_shape(lo: str, hi: str) -> bool:
    """Only misspellings: a stray leading 'c' (cdata-retention) or one word misspelled with the
    same first letter (calsheers, cover-california). Not okta-access vs data-access, not
    amazon vs amazon-q, not pipeline vs g-pipeline."""
    a, b = nk(lo), nk(hi)
    if a == "c" + b or b == "c" + a:
        return True
    if a.startswith(b) or b.startswith(a) or a.endswith(b) or b.endswith(a):
        return False
    wa, wb = words(lo), words(hi)
    if len(wa) != len(wb):
        return (len(wa) == 1 or len(wb) == 1) and a[0] == b[0]
    diff = [(x, y) for x, y in zip(wa, wb, strict=True) if x != y]
    return len(diff) == 1 and diff[0][0][:1] == diff[0][1][:1]


def _short_token_swap(a: str, b: str) -> bool:
    """aws-sso vs aws-sts, gpt-4o vs gpt-4: one short word differs -> different things."""
    wa, wb = words(a), words(b)
    if len(wa) != len(wb):
        return False
    diff = [(x, y) for x, y in zip(wa, wb, strict=True) if x != y]
    return len(diff) == 1 and (len(diff[0][0]) <= 3 or len(diff[0][1]) <= 3)


def _plan_typos(session: Session, result: Plan, tags: dict[str, Tag],
                clustered: set[frozenset[str]], decided: set[frozenset[str]]) -> None:
    pairs = session.execute(
        text(
            "SELECT a.name, b.name FROM tags a JOIN tags b ON a.name < b.name "
            "AND abs(length(a.name) - length(b.name)) <= 2 AND length(a.name) >= 5 "
            "AND length(b.name) >= 5 AND similarity(a.name, b.name) > 0.45"
        )
    ).all()
    word_uses: Counter = Counter()
    for t in tags.values():
        for w in words(t.name):
            word_uses[w] += t.uses
    for a, b in pairs:
        if a not in tags or b not in tags:
            continue
        pair = frozenset((a, b))
        if pair in clustered or pair in decided:
            continue
        hi, lo = (a, b) if (tags[a].uses, a) >= (tags[b].uses, b) else (b, a)
        swapped = False
        wh, wl = words(hi), words(lo)
        if len(wh) == len(wl) > 1:
            diff = [(x, y) for x, y in zip(wh, wl, strict=True) if x != y]
            if len(diff) == 1 and word_uses[diff[0][1]] > 3 * word_uses[diff[0][0]]:
                hi, lo = lo, hi  # delloitte-trueserve -> deloitte-trueserve (deloitte is the word)
                swapped = True
        if tags[lo].uses >= 25 or max(tags[hi].uses, tags[lo].uses) < 3:
            continue
        if not swapped and tags[hi].uses < 2 * tags[lo].uses:
            continue
        if not _typo_shape(lo, hi):
            continue
        dist = damerau(nk(lo), nk(hi))
        limit = 2 if min(len(nk(lo)), len(nk(hi))) >= 9 else 1
        if dist == 0 or dist > limit:
            continue
        differing = set(nk(lo)) ^ set(nk(hi))
        if differing and all(ch.isdigit() for ch in differing):
            continue  # hr1 vs hr2, gpt-4 vs gpt-5
        if re.sub(r"\d", "", nk(lo)) == re.sub(r"\d", "", nk(hi)):
            continue
        if _short_token_swap(lo, hi):
            continue
        _queue_tags(result, "TAG_TYPO", [hi, lo], hi, tags,
                    f"looks like a typo of {hi} (edit distance {dist})", "typo")


def _plan_abbreviations(result: Plan, tags: dict[str, Tag], clustered: set[frozenset[str]],
                        decided: set[frozenset[str]],
                        alias_targets: dict[str, set[str]]) -> None:
    multi = [(n, words(n)) for n, t in tags.items() if t.uses >= 2 and len(words(n)) >= 2]
    by_initial: dict[str, list[tuple[str, list[str]]]] = defaultdict(list)
    for name, parts in multi:
        if all(p.isalnum() for p in parts):
            by_initial[parts[0][0]].append((name, parts))
    for name, tag in tags.items():
        if tag.uses < 2 or "-" in name or not name.isalnum() or not 3 <= len(name) <= 10:
            continue
        targets = [
            target
            for target, parts in by_initial.get(name[0], [])
            if len(parts) <= len(name) and prefix_abbrev(name, parts)
            and frozenset((name, target)) not in clustered
            and frozenset((name, target)) not in decided
        ]
        if not targets or len(targets) > 3:
            continue
        targets.sort(key=lambda n: (-tags[n].uses, n))
        _queue_tags(result, "TAG_MERGE", [targets[0], name], targets[0], tags,
                    f"{name} looks like an abbreviation of {targets[0]}"
                    + (f" (also: {', '.join(targets[1:])})" if targets[1:] else ""),
                    "abbreviation")


def _plan_titles(result: Plan, tags: dict[str, Tag], decided: set[frozenset[str]]) -> None:
    shorter = {n: words(n) for n, t in tags.items() if t.uses >= 3 and 1 <= len(words(n)) <= 3}
    for name, tag in tags.items():
        parts = words(name)
        if len(parts) < 5 and len(name) <= 40:
            continue
        joined = "-" + "-".join(parts) + "-"
        best = [
            n for n, p in shorter.items()
            if n != name and ("-" + "-".join(p) + "-") in joined
            and frozenset((name, n)) not in decided and (len(p) >= 2 or len(p[0]) >= 4)
        ]
        best.sort(key=lambda n: (-len(shorter[n]), -tags[n].uses, n))
        target = best[0] if best else None
        result.suggestions.append(
            {
                "kind": "TITLE",
                "subject_ids": [str(tag.id)],
                "title": f"Tag “{name}” looks like a title, not a topic",
                "fingerprint": _fingerprint("TITLE", name),
                "payload": {
                    "members": [name] + ([target] if target else []),
                    "uses": {name: tag.uses, **({target: tags[target].uses} if target else {})},
                    "canonical": target,
                    "method": "title-like",
                    "reason": f"{len(parts)} words / {len(name)} characters",
                },
            }
        )


def _project_keys(session: Session) -> list[dict]:
    projects = session.execute(
        text(
            "SELECT p.id, p.title FROM projects p JOIN entities e ON e.id = p.id "
            "WHERE e.archived_at IS NULL AND p.status = 'ACTIVE'"
        )
    ).all()
    alias_rows = session.execute(
        text("SELECT alias_name, canonical_name FROM entity_aliases WHERE status = 'ACTIVE'")
    ).all()
    out = []
    for pid, title in projects:
        base = re.sub(r"\([^)]*\)", " ", str(title))
        names = {base, *re.split(r"\s+-\s+", base)}
        keys = {akey(n) for n in names if akey(n)}
        for alias_name, canonical_name in alias_rows:
            if akey(str(alias_name)) in keys or akey(str(canonical_name)) in keys:
                keys |= {akey(str(alias_name)), akey(str(canonical_name))}
        out.append({"id": pid, "title": title, "keys": keys, "words": words(tagify(base))})
    return out


def _plan_project_refs(session: Session, result: Plan, tags: dict[str, Tag]) -> None:
    for project in _project_keys(session):
        for name, tag in tags.items():
            parts = words(name)
            subseq = len(parts) >= 2 and _is_subsequence(parts, project["words"])
            if akey(name) not in project["keys"] and not subseq:
                continue
            tasks = session.execute(
                text(
                    "SELECT t.id FROM tasks t JOIN entities e ON e.id = t.id "
                    "JOIN entity_tags et ON et.entity_id = t.id "
                    "WHERE et.tag_id = :tag AND t.project_id IS NULL AND e.archived_at IS NULL"
                ),
                {"tag": tag.id},
            ).scalars().all()
            if not tasks:
                continue
            result.suggestions.append(
                {
                    "kind": "PROJECT_REF",
                    "subject_ids": [str(project["id"]), str(tag.id)],
                    "title": f"{len(tasks)} task(s) tagged “{name}” have no project: "
                             f"link to {project['title']}?",
                    "fingerprint": _fingerprint("PROJECT_REF", str(project["id"]), name,
                                                str(len(tasks))),
                    "payload": {
                        "tag": name,
                        "project_id": str(project["id"]),
                        "project_title": project["title"],
                        "task_ids": [str(t) for t in tasks],
                        "reason": "tag names an active project",
                    },
                }
            )


def _is_subsequence(needle: list[str], hay: list[str]) -> bool:
    it = iter(hay)
    return all(any(w == h for h in it) for w in needle)


def _plan_entity_aliases(session: Session, result: Plan) -> None:
    rows = session.execute(
        text(
            "SELECT id, alias_entity_id, canonical_entity_id, alias_name, canonical_name, "
            "method, confidence, evidence FROM entity_aliases WHERE status = 'PROPOSED'"
        )
    ).mappings()
    for r in rows:
        evidence = r["evidence"] or {}
        result.suggestions.append(
            {
                "kind": "ENTITY_ALIAS",
                "subject_ids": [str(r["alias_entity_id"]), str(r["canonical_entity_id"])],
                "title": f"Is “{r['alias_name']}” the same as “{r['canonical_name']}”?",
                "fingerprint": _fingerprint("ENTITY_ALIAS", str(r["id"])),
                "payload": {
                    "entity_alias_id": str(r["id"]),
                    "alias_name": r["alias_name"],
                    "canonical_name": r["canonical_name"],
                    "method": r["method"],
                    "confidence": float(r["confidence"]),
                    "evidence": {k: evidence[k] for k in list(evidence)[:6]}
                    if isinstance(evidence, dict) else {},
                },
            }
        )


# ──────────────────────────────────────────────────────────────── applying ──
def _audit(session: Session, actor: tuple[str, str], action: str, before: dict, after: dict,
           reason: str | None) -> None:
    session.execute(
        text(
            "INSERT INTO audit_events (id, entity_id, actor_type, actor_id, action, before_state, "
            "after_state, reason, created_at) VALUES (:id, NULL, :at, :ai, :action, "
            "CAST(:before AS jsonb), CAST(:after AS jsonb), :reason, now())"
        ),
        {
            "id": uuid4(), "at": actor[0], "ai": actor[1], "action": action,
            "before": json.dumps(before, default=str), "after": json.dumps(after, default=str),
            "reason": reason,
        },
    )


def merge_tag(session: Session, alias: str, canonical: str, *, method: str, confidence: float,
              run_id: str, actor: tuple[str, str] = SYSTEM_ACTOR,
              reviewed_by: str | None = None) -> dict:
    """Move every link of ``alias`` onto ``canonical`` and retire ``alias``. Caller commits."""
    if alias == canonical:
        raise ValueError("cannot merge a tag into itself")
    rows = session.execute(
        text("SELECT id, name, description FROM tags WHERE name IN (:a, :c) FOR UPDATE"),
        {"a": alias, "c": canonical},
    ).mappings().all()
    found = {r["name"]: r for r in rows}
    if alias not in found or canonical not in found:
        raise LookupError(f"tag not found: {alias if alias not in found else canonical}")
    alias_id, canonical_id = found[alias]["id"], found[canonical]["id"]
    affected = [str(e) for e in session.execute(
        text("SELECT entity_id FROM entity_tags WHERE tag_id = :a ORDER BY entity_id"),
        {"a": alias_id},
    ).scalars()]
    already = [str(e) for e in session.execute(
        text(
            "SELECT a.entity_id FROM entity_tags a JOIN entity_tags c ON c.entity_id = a.entity_id "
            "AND c.tag_id = :c WHERE a.tag_id = :a ORDER BY a.entity_id"
        ),
        {"a": alias_id, "c": canonical_id},
    ).scalars()]
    session.execute(
        text(
            "INSERT INTO entity_tags (entity_id, tag_id) SELECT entity_id, :c FROM entity_tags "
            "WHERE tag_id = :a ON CONFLICT DO NOTHING"
        ),
        {"a": alias_id, "c": canonical_id},
    )
    session.execute(text("DELETE FROM entity_tags WHERE tag_id = :a"), {"a": alias_id})
    repointed = [str(x) for x in session.execute(
        text(
            "UPDATE tag_aliases SET canonical_tag_id = :c WHERE canonical_tag_id = :a "
            "RETURNING alias_name"
        ),
        {"a": alias_id, "c": canonical_id},
    ).scalars()]
    evidence = {
        "alias_tag": {"id": str(alias_id), "name": alias,
                      "description": found[alias]["description"]},
        "canonical_tag": {"id": str(canonical_id), "name": canonical},
        "affected_entities": affected,
        "already_had_canonical": already,
        "repointed_aliases": repointed,
    }
    previous = session.execute(
        text("SELECT status, evidence, run_id FROM tag_aliases WHERE alias_name = :a"),
        {"a": alias},
    ).mappings().first()
    if previous:
        evidence["history"] = [{"status": previous["status"], "run_id": previous["run_id"]}]
        session.execute(
            text(
                "UPDATE tag_aliases SET alias_tag_id = :aid, canonical_tag_id = :c, "
                "status = 'ACTIVE', method = :m, confidence = :conf, "
                "evidence = CAST(:ev AS jsonb), run_id = :run, created_at = now(), "
                "reviewed_at = CASE WHEN CAST(:rb AS text) IS NULL THEN NULL ELSE now() END, "
                "reviewed_by = :rb WHERE alias_name = :a"
            ),
            {"aid": alias_id, "c": canonical_id, "m": method, "conf": confidence,
             "ev": json.dumps(evidence), "run": run_id, "rb": reviewed_by, "a": alias},
        )
    else:
        session.execute(
            text(
                "INSERT INTO tag_aliases (id, alias_name, alias_tag_id, canonical_tag_id, status, "
                "method, confidence, evidence, run_id, reviewed_at, reviewed_by) VALUES "
                "(:id, :a, :aid, :c, 'ACTIVE', :m, :conf, CAST(:ev AS jsonb), :run, "
                "CASE WHEN CAST(:rb AS text) IS NULL THEN NULL ELSE now() END, :rb)"
            ),
            {"id": uuid4(), "a": alias, "aid": alias_id, "c": canonical_id, "m": method,
             "conf": confidence, "ev": json.dumps(evidence), "run": run_id, "rb": reviewed_by},
        )
    session.execute(text("DELETE FROM tags WHERE id = :a"), {"a": alias_id})
    _audit(
        session, actor, "tag.merged",
        {"tag": evidence["alias_tag"], "entities": affected},
        {"tag": evidence["canonical_tag"], "moved": len(affected) - len(already),
         "already_had_canonical": already, "run_id": run_id, "method": method},
        f"grooming {method}",
    )
    return {"alias": alias, "canonical": canonical, "affected": len(affected),
            "deduplicated": len(already)}


def reverse(session: Session, *, run_id: str | None = None, alias: str | None = None,
            dry_run: bool = False, actor: tuple[str, str] = SYSTEM_ACTOR) -> list[dict]:
    """Undo merges (newest first): recreate the alias tag with its old id and its old links."""
    if not run_id and not alias:
        raise ValueError("give --run-id or --alias")
    where, params = ("alias_name = :x", {"x": alias}) if alias else ("run_id = :x", {"x": run_id})
    rows = session.execute(
        text(f"SELECT * FROM tag_aliases WHERE status = 'ACTIVE' AND {where} "
             "ORDER BY created_at DESC"),
        params,
    ).mappings().all()
    done = []
    for row in rows:
        ev = row["evidence"] or {}
        alias_tag = ev.get("alias_tag") or {}
        affected = ev.get("affected_entities") or []
        already = set(ev.get("already_had_canonical") or [])
        canonical_id = row["canonical_tag_id"]
        existing = session.execute(
            text("SELECT id FROM tags WHERE name = :n"), {"n": row["alias_name"]}
        ).scalar()
        if dry_run:
            done.append({"alias": row["alias_name"], "restore_links": len(affected)})
            continue
        session.execute(
            text("UPDATE tag_aliases SET status = 'RETRACTED' WHERE id = :id"), {"id": row["id"]}
        )
        tag_id = existing
        if tag_id is None:
            tag_id = alias_tag.get("id") or row["alias_tag_id"] or uuid4()
            session.execute(
                text("INSERT INTO tags (id, name, description) VALUES (:id, :n, :d)"),
                {"id": tag_id, "n": row["alias_name"], "d": alias_tag.get("description")},
            )
        live = set(str(e) for e in session.execute(
            text("SELECT id FROM entities WHERE id = ANY(CAST(:ids AS uuid[]))"),
            {"ids": affected},
        ).scalars())
        restored = removed = 0
        for entity_id in affected:
            if entity_id not in live:
                continue
            restored += session.execute(
                text("INSERT INTO entity_tags (entity_id, tag_id) VALUES (:e, :t) "
                     "ON CONFLICT DO NOTHING"),
                {"e": entity_id, "t": tag_id},
            ).rowcount
            if entity_id not in already:
                removed += session.execute(
                    text("DELETE FROM entity_tags WHERE entity_id = :e AND tag_id = :c"),
                    {"e": entity_id, "c": canonical_id},
                ).rowcount
        for name in ev.get("repointed_aliases") or []:
            session.execute(
                text("UPDATE tag_aliases SET canonical_tag_id = :t WHERE alias_name = :n "
                     "AND status = 'ACTIVE'"),
                {"t": tag_id, "n": name},
            )
        _audit(session, actor, "tag.merge_reversed",
               {"tag_alias_id": str(row["id"]), "canonical_tag_id": str(canonical_id)},
               {"tag": {"id": str(tag_id), "name": row["alias_name"]},
                "restored_links": restored, "removed_canonical_links": removed},
               "grooming reverse")
        done.append({"alias": row["alias_name"], "restored": restored, "removed": removed})
    return done


def store_suggestions(session: Session, result: Plan) -> Counter:
    added: Counter = Counter()
    fingerprints = []
    for s in result.suggestions:
        fingerprints.append(s["fingerprint"])
        inserted = session.execute(
            text(
                "INSERT INTO grooming_suggestions (id, kind, subject_ids, title, payload, "
                "fingerprint, status, run_id) VALUES (:id, :kind, CAST(:subjects AS uuid[]), "
                ":title, CAST(:payload AS jsonb), :fp, 'PENDING', :run) "
                "ON CONFLICT (fingerprint) DO UPDATE SET title = EXCLUDED.title, "
                "payload = EXCLUDED.payload, subject_ids = EXCLUDED.subject_ids, "
                "status = 'PENDING', decided_at = NULL, decided_by = NULL, decision_note = NULL "
                "WHERE grooming_suggestions.status = 'PENDING' "
                "OR grooming_suggestions.decided_by = 'grooming' "
                "RETURNING (xmax = 0) AS inserted"
            ),
            {"id": uuid4(), "kind": s["kind"], "subjects": s["subject_ids"], "title": s["title"],
             "payload": json.dumps(s["payload"], default=str), "fp": s["fingerprint"],
             "run": result.run_id},
        ).scalar()
        if inserted:
            added[s["kind"]] += 1
    # Pending suggestions this run no longer produces are stale (tags merged / gone).
    stale = session.execute(
        text(
            "UPDATE grooming_suggestions SET status = 'DISMISSED', decided_at = now(), "
            "decided_by = 'grooming', decision_note = 'stale: no longer applies' "
            "WHERE status = 'PENDING' AND NOT (fingerprint = ANY(:fps))"
        ),
        {"fps": fingerprints},
    ).rowcount
    added["stale_closed"] = stale
    return added


def run(session: Session, *, run_id: str, dry_run: bool, csv_path: str | None) -> dict:
    if not _tables_ready(session):
        raise RuntimeError("migration 0035 (tag_aliases, grooming_suggestions) is not applied")
    if not session.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": LOCK_KEY}).scalar():
        raise RuntimeError("another grooming run is in progress")
    try:
        before = _link_totals(session)
        result = plan(session, run_id)
        if csv_path:
            write_csv(result, csv_path)
        applied, failed = [], []
        if not dry_run:
            session.commit()
            for merge in result.merges:
                try:
                    applied.append(merge_tag(session, merge["alias"], merge["canonical"],
                                             method=merge["method"],
                                             confidence=merge["confidence"], run_id=run_id))
                    session.commit()
                except Exception as error:  # one bad merge must not stop the rest
                    session.rollback()
                    failed.append({**merge, "error": f"{type(error).__name__}: {error}"})
            # Re-plan the queue against the post-merge vocabulary.
            queued = store_suggestions(session, plan(session, run_id))
            session.commit()
        else:
            queued = Counter(s["kind"] for s in result.suggestions)
        after = _link_totals(session)
        return {
            "run_id": run_id, "dry_run": dry_run, "before": before, "after": after,
            "auto_merges_planned": len(result.merges), "auto_merges_applied": len(applied),
            "links_affected": sum(a["affected"] for a in applied),
            "links_deduplicated": sum(a["deduplicated"] for a in applied),
            "failed": failed, "queued": dict(queued), "notes": dict(result.notes),
        }
    finally:
        session.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": LOCK_KEY})
        session.commit()


def _link_totals(session: Session) -> dict:
    row = session.execute(
        text(
            "SELECT (SELECT count(*) FROM tags) AS tags, (SELECT count(*) FROM entity_tags) AS "
            "links, (SELECT count(DISTINCT entity_id) FROM entity_tags) AS tagged_entities, "
            "(SELECT count(*) FROM entities) AS entities"
        )
    ).mappings().one()
    return dict(row)


def write_csv(result: Plan, path: str) -> None:
    with open(path, "w", newline="") as handle:
        out = csv.writer(handle)
        out.writerow(["action", "kind", "method", "alias", "canonical", "alias_uses",
                      "canonical_uses", "members", "reason"])
        for m in result.merges:
            out.writerow(["AUTO_MERGE", "TAG_MERGE", m["method"], m["alias"], m["canonical"],
                          m["alias_uses"], m["canonical_uses"], "", m["reason"]])
        for s in result.suggestions:
            p = s["payload"]
            out.writerow([
                "QUEUE", s["kind"], p.get("method", ""), p.get("alias_name", ""),
                p.get("canonical") or p.get("canonical_name") or p.get("project_title") or "",
                "", "", " | ".join(f"{m}({p.get('uses', {}).get(m, '')})"
                                   for m in p.get("members", [])) or p.get("tag", ""),
                p.get("reason", ""),
            ])


# ─────────────────────────────────────────────────────────────── decisions ──
_DECISIONS = {"merge": "ACCEPTED", "keep": "KEPT", "dismiss": "DISMISSED"}


def decide(session: Session, suggestion_id: str, decision: str, *, into: str | None = None,
           actor: tuple[str, str] = ("HERMES", "dashboard"), reviewer: str = "james") -> dict:
    """Apply James's Review-tab decision. Caller commits."""
    if decision not in _DECISIONS:
        raise ValueError("decision must be merge, keep or dismiss")
    row = session.execute(
        text("SELECT * FROM grooming_suggestions WHERE id = :id FOR UPDATE"),
        {"id": UUID(str(suggestion_id))},
    ).mappings().first()
    if row is None:
        raise LookupError("suggestion not found")
    if row["status"] != "PENDING":
        raise ValueError(f"suggestion already {row['status'].lower()}")
    kind, payload = row["kind"], dict(row["payload"] or {})
    outcome: dict = {"kind": kind, "decision": decision}
    run_id = f"review-{datetime.now(UTC):%Y%m%d}"
    if kind == "ENTITY_ALIAS":
        alias_id = UUID(str(payload["entity_alias_id"]))
        status = "ACTIVE" if decision == "merge" else "REJECTED"
        changed = session.execute(
            text(
                "UPDATE entity_aliases SET status = :s, reviewed_at = now(), reviewed_by = :r, "
                "review_note = :n WHERE id = :id AND status = 'PROPOSED'"
            ),
            {"s": status, "r": reviewer, "id": alias_id,
             "n": {"merge": "accepted in Grooming", "keep": "kept separate in Grooming",
                   "dismiss": "dismissed in Grooming"}[decision]},
        ).rowcount
        if not changed:
            raise ValueError("this entity alias is no longer proposed")
        outcome["entity_alias_status"] = status
    elif decision == "merge" and kind in ("TAG_MERGE", "TAG_TYPO", "TITLE"):
        members = [str(m) for m in payload.get("members", [])]
        target = into or payload.get("canonical")
        if not target or target not in members:
            raise ValueError("choose one of the suggested tags to merge into")
        sources = [m for m in members if m != target]
        if kind == "TITLE":
            sources = [members[0]] if members[0] != target else []
        outcome["merged"] = [
            merge_tag(session, m, target, method="review", confidence=1.0, run_id=run_id,
                      actor=actor, reviewed_by=reviewer)
            for m in sources
            if session.execute(text("SELECT 1 FROM tags WHERE name = :n"), {"n": m}).first()
        ]
    elif decision == "merge" and kind == "PROJECT_REF":
        linked = session.execute(
            text(
                "UPDATE tasks SET project_id = :p WHERE id = ANY(CAST(:ids AS uuid[])) "
                "AND project_id IS NULL RETURNING id"
            ),
            {"p": UUID(payload["project_id"]), "ids": payload.get("task_ids", [])},
        ).scalars().all()
        for task_id in linked:
            session.execute(
                text(
                    "INSERT INTO audit_events (id, entity_id, actor_type, actor_id, action, "
                    "before_state, after_state, reason, created_at) VALUES (:id, :e, :at, :ai, "
                    "'task.updated', CAST(:b AS jsonb), CAST(:a AS jsonb), 'grooming project ref',"
                    " now())"
                ),
                {"id": uuid4(), "e": task_id, "at": actor[0], "ai": actor[1],
                 "b": json.dumps({"project_id": None}),
                 "a": json.dumps({"project_id": payload["project_id"]})},
            )
            session.execute(text("UPDATE entities SET updated_at = now() WHERE id = :e"),
                            {"e": task_id})
        outcome["linked_tasks"] = len(linked)
    session.execute(
        text(
            "UPDATE grooming_suggestions SET status = :s, decided_at = now(), decided_by = :r, "
            "decision_note = :n WHERE id = :id"
        ),
        {"s": _DECISIONS[decision], "r": reviewer, "id": row["id"],
         "n": json.dumps({k: v for k, v in outcome.items() if k != "merged"} | (
             {"into": into} if into else {}), default=str)},
    )
    _audit(session, actor, "grooming.decided", {"suggestion_id": str(row["id"]), "kind": kind},
           outcome, f"grooming {decision}")
    return outcome


def digest_line(session: Session) -> str:
    """One line for the morning digest ('' when there is nothing to say)."""
    if not _tables_ready(session):
        return ""
    pending = dict(session.execute(
        text("SELECT kind, count(*) FROM grooming_suggestions WHERE status = 'PENDING' "
             "GROUP BY kind")
    ).all())
    merged = session.execute(
        text("SELECT count(*) FROM tag_aliases WHERE status = 'ACTIVE' AND reviewed_by IS NULL "
             "AND created_at > now() - interval '24 hours'")
    ).scalar() or 0
    total = sum(pending.values())
    if not total and not merged:
        return ""
    labels = {"TAG_MERGE": "tag merges", "TAG_TYPO": "typos", "TITLE": "title-like tags",
              "PROJECT_REF": "project refs", "ENTITY_ALIAS": "entity aliases"}
    parts = ", ".join(f"{pending[k]} {labels[k]}" for k in labels if pending.get(k))
    line = f"Grooming: {total} to review" + (f" ({parts})" if parts else "")
    if merged:
        line += f"; {merged} duplicate tags auto-merged in the last 24h"
    return line + " (Review tab → Grooming)."


# ───────────────────────────────────────────────────────────────────── CLI ──
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grooming")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_run = sub.add_parser("run")
    p_run.add_argument("--dry-run", action="store_true")
    p_run.add_argument("--csv")
    p_run.add_argument("--run-id")
    p_rev = sub.add_parser("reverse")
    p_rev.add_argument("--run-id")
    p_rev.add_argument("--alias")
    p_rev.add_argument("--dry-run", action="store_true")
    p_dec = sub.add_parser("decide")
    p_dec.add_argument("suggestion_id")
    p_dec.add_argument("decision", choices=sorted(_DECISIONS))
    p_dec.add_argument("--into")
    sub.add_parser("digest")
    args = parser.parse_args(argv)
    session = session_factory()()
    try:
        if args.cmd == "run":
            run_id = args.run_id or f"grooming-{datetime.now(UTC):%Y%m%dT%H%M}"
            report = run(session, run_id=run_id, dry_run=args.dry_run, csv_path=args.csv)
            print(json.dumps(report, default=str, indent=1))
            return 1 if report["failed"] else 0
        if args.cmd == "reverse":
            out = reverse(session, run_id=args.run_id, alias=args.alias, dry_run=args.dry_run)
            session.commit()
            print(json.dumps(out, default=str, indent=1))
            return 0
        if args.cmd == "decide":
            out = decide(session, args.suggestion_id, args.decision, into=args.into,
                         actor=("HERMES", "cli"))
            session.commit()
            print(json.dumps(out, default=str, indent=1))
            return 0
        print(digest_line(session))
        return 0
    finally:
        session.close()


if __name__ == "__main__":
    sys.exit(main())
