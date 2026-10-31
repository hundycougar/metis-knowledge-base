"""Conservative, reversible entity resolution through alias links (KG Phase 2, 2026-10-26).

Knowledge enrichment creates one CONCEPT entity per surface form, so "Covered CA", "CoveredCA"
and "Covered California" are three nodes. This module never merges, renames or deletes them:
it writes ``entity_aliases`` rows linking each duplicate to one canonical entity, recording the
method, confidence and evidence of every link.

Only high-confidence, mechanical matches become ACTIVE (used by retrieval):

- ``normalized_name``: identical after lowercasing and removing spaces/punctuation
  ("CoveredCA" = "Covered CA", "WA HBE" = "WAHBE", "T-TEC" = "TTEC").
- ``parenthetical_base``: "Covered California (CCA)" -> "Covered California" when the bracket or
  " - X" suffix is an acronym of the base name.
- ``parenthetical_acronym``: the bare acronym ("CCA") -> its expansion, only when every
  definition in the notes agrees and the two co-occur in James's documents.
- ``state_abbreviation``: "Covered CA" -> "Covered California" (US state codes).

Everything else that looks related is written as PROPOSED for James to review and is ignored by
retrieval: first-name-only and initial-only people ("George", "George G"), spelling variants
("Georgakopoulos" / "Georgeopoulos"), conflicting acronym definitions (SCCAC), very short names,
person-vs-non-person collisions and oversized clusters.

Runs are incremental: entities that already have a row are never touched again, existing
canonicals are kept, and a new entity bridging two canonicals is only proposed. Reversal of a
run is a single statement (see docs in the migration):

    UPDATE entity_aliases SET status = 'RETRACTED', reviewed_at = now(),
           reviewed_by = 'rollback' WHERE run_id = '<run id>' AND status = 'ACTIVE';

Usage (dry run unless --apply):
    python -m personal_assistant_api.entity_resolution [--apply] [--run-id ID]
    python -m personal_assistant_api.entity_resolution --export-review -   # CSV to stdout
"""

from __future__ import annotations

import argparse
import csv
import difflib
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Iterable
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

ACTIVE, PROPOSED = "ACTIVE", "PROPOSED"
MAX_CLUSTER = 25
OWNER_KEYS = frozenset({"james", "jamesdolence", "jdolence", "jimdolence", "me", "i"})
STATES = {
    "AL": "alabama", "AK": "alaska", "AZ": "arizona", "AR": "arkansas", "CA": "california",
    "CO": "colorado", "CT": "connecticut", "DE": "delaware", "FL": "florida", "GA": "georgia",
    "HI": "hawaii", "ID": "idaho", "IL": "illinois", "IN": "indiana", "IA": "iowa",
    "KS": "kansas", "KY": "kentucky", "LA": "louisiana", "ME": "maine", "MD": "maryland",
    "MA": "massachusetts", "MI": "michigan", "MN": "minnesota", "MS": "mississippi",
    "MO": "missouri", "MT": "montana", "NE": "nebraska", "NV": "nevada",
    "NH": "new hampshire", "NJ": "new jersey", "NM": "new mexico", "NY": "new york",
    "NC": "north carolina", "ND": "north dakota", "OH": "ohio", "OK": "oklahoma",
    "OR": "oregon", "PA": "pennsylvania", "RI": "rhode island", "SC": "south carolina",
    "SD": "south dakota", "TN": "tennessee", "TX": "texas", "UT": "utah", "VT": "vermont",
    "VA": "virginia", "WA": "washington", "WV": "west virginia", "WI": "wisconsin",
    "WY": "wyoming", "DC": "district of columbia",
}  # fmt: skip
_PATHLIKE = re.compile(r"[/\\~]|^\.|\.(md|py|json|sh|txt|ya?ml|env)$", re.IGNORECASE)
_SUFFIX = re.compile(
    r"^(?P<base>.*?\S)\s*(?:\((?P<paren>[^()]{1,40})\)|\s[-\u2013\u2014]\s"
    r"(?P<dash>[A-Za-z][A-Za-z0-9&.\-]{1,11}))\s*$"
)
_ACRONYM = re.compile(r"^[A-Za-z][A-Za-z0-9&.\-]{1,11}$")


def norm_key(name: str) -> str:
    """Lowercase alphanumerics only: the duplicate-detection key (matches the SQL index)."""
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def _tokens(name: str) -> list[str]:
    return [t for t in re.split(r"[\s_]+", name.strip()) if t]


def _is_acronym_of(acronym: str, base: str) -> bool:
    """True when the acronym's letters appear in order in the base, starting at its first."""
    letters = norm_key(acronym)
    base_key = norm_key(base)
    if len(letters) < 2 or not base_key or letters[0] != base_key[0]:
        return False
    if sum(ch.isupper() for ch in acronym) < 2:
        return False
    position = 0
    for ch in letters:
        position = base_key.find(ch, position)
        if position < 0:
            return False
        position += 1
    return True


def state_variants(name: str) -> set[str]:
    """Normalized keys with US state codes expanded ("Covered CA" -> "coveredcalifornia")."""
    tokens = _tokens(name)
    if len(tokens) < 2:
        return set()
    out = set()
    for index, token in enumerate(tokens):
        if token in STATES:
            out.add(norm_key(" ".join(tokens[:index] + [STATES[token]] + tokens[index + 1 :])))
    return out


@dataclass
class Concept:
    id: UUID
    name: str
    kind: str
    degree: int
    docs: frozenset[UUID] = frozenset()

    @property
    def key(self) -> str:
        return norm_key(self.name)


@dataclass
class Link:
    alias: Concept
    canonical: Concept
    status: str
    method: str
    confidence: float
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass
class Plan:
    links: list[Link]
    stats: dict[str, Any]


class _UnionFind:
    def __init__(self) -> None:
        self.parent: dict[UUID, UUID] = {}

    def find(self, item: UUID) -> UUID:
        self.parent.setdefault(item, item)
        while self.parent[item] != item:
            self.parent[item] = self.parent[self.parent[item]]
            item = self.parent[item]
        return item

    def union(self, a: UUID, b: UUID) -> None:
        self.parent[self.find(a)] = self.find(b)


def _canonical_rank(concept: Concept, expansion_keys: frozenset[str] = frozenset()) -> tuple:
    """Sort key for choosing a cluster's canonical member: clean names, then most documents.

    A bare acronym ("CCA") only loses to a member that spells it out ("Covered California");
    among spellings of the same name ("TTEC", "Ttec", "T-TEC") the best-documented one wins.
    """
    acronym_with_expansion = (
        len(_tokens(concept.name)) == 1
        and concept.name.isupper()
        and len(concept.key) <= 6
        and any(len(k) >= len(concept.key) + 4 for k in expansion_keys)
    )
    return (
        "(" in concept.name or concept.name.startswith("#"),
        acronym_with_expansion,
        -concept.degree,
        -len(concept.name),
        str(concept.id),
    )


def plan(concepts: Iterable[Concept], existing: dict[UUID, list[dict[str, Any]]]) -> Plan:
    """Decide new alias rows.

    ``existing`` maps alias_entity_id -> its rows already in entity_aliases (any status); those
    entities are never given another automatic link.
    """
    pool = [c for c in concepts if c.name and c.name.strip()]
    by_id = {c.id: c for c in pool}
    by_key: dict[str, list[Concept]] = defaultdict(list)
    for concept in pool:
        if concept.key:
            by_key[concept.key].append(concept)
    auto: list[tuple[Concept, Concept, str, float, dict[str, Any]]] = []
    review: list[tuple[Concept, list[Concept], str, float, dict[str, Any]]] = []
    stats: dict[str, Any] = defaultdict(int)

    def excluded(concept: Concept) -> bool:
        return bool(_PATHLIKE.search(concept.name)) or concept.key in OWNER_KEYS

    # 1. Identical normalized names.
    for key, members in by_key.items():
        if len(members) < 2:
            continue
        stats["duplicate_groups"] += 1
        members = sorted(members, key=_canonical_rank)
        usable = [m for m in members if not excluded(m)]
        head = usable[0] if usable else None
        for member in members:
            if head is None or member is head:
                continue
            same_kind = member.kind == head.kind
            evidence = {"key": key, "with": head.name, "kinds": [member.kind, head.kind]}
            if excluded(member):
                stats["skipped_pathlike_or_owner"] += 1
                continue
            if len(key) <= 2:
                review.append((member, [head], "normalized_name_short", 0.6, evidence))
            elif (member.kind == "person") != (head.kind == "person"):
                review.append((member, [head], "normalized_name_person_conflict", 0.5, evidence))
            else:
                auto.append(
                    (member, head, "normalized_name", 0.97 if same_kind else 0.92, evidence)
                )

    def best(key: str) -> Concept | None:
        found = [c for c in by_key.get(key, []) if not excluded(c)]
        return min(found, key=_canonical_rank) if found else None

    # 2. "Base (ACR)" / "Base - ACR" suffixes, and the bare acronym's expansion.
    definitions: dict[str, set[str]] = defaultdict(set)
    definers: dict[str, list[Concept]] = defaultdict(list)
    for concept in pool:
        match = _SUFFIX.match(concept.name.strip())
        if not match or excluded(concept):
            continue
        base = match.group("base").strip()
        qualifier = (match.group("paren") or match.group("dash") or "").strip()
        base_key = norm_key(base)
        if len(base_key) < 3:
            continue
        acronym_like = bool(_ACRONYM.match(qualifier)) and _is_acronym_of(qualifier, base)
        target = best(base_key)
        evidence = {"base": base, "qualifier": qualifier}
        if acronym_like:
            definitions[norm_key(qualifier)].add(base_key)
            definers[norm_key(qualifier)].append(concept)
        if target is None or target.key == concept.key:
            continue
        if acronym_like and (target.kind == "person") == (concept.kind == "person"):
            auto.append((concept, target, "parenthetical_base", 0.95, evidence))
        else:
            review.append((concept, [target], "parenthetical_qualifier", 0.6, evidence))
    for acronym_key, bases in definitions.items():
        holders = [c for c in by_key.get(acronym_key, []) if not excluded(c)]
        if not holders or len(acronym_key) < 2:
            continue
        expansions = [b for b in (best(k) for k in sorted(bases)) if b is not None]
        evidence = {
            "acronym": acronym_key.upper(),
            "definitions": sorted({d.name for d in definers[acronym_key]})[:6],
        }
        for holder in holders:
            if len(bases) != 1 or len(expansions) != 1:
                if expansions:
                    review.append(
                        (holder, expansions[:4], "acronym_conflicting_definitions", 0.4, evidence)
                    )
                continue
            target = expansions[0]
            if target.key == holder.key or (target.kind == "person") != (holder.kind == "person"):
                continue
            shared = len(holder.docs & target.docs)
            overlap = shared / max(1, min(len(holder.docs), len(target.docs)))
            evidence_with = {**evidence, "shared_docs": shared, "overlap": round(overlap, 3)}
            if len(acronym_key) >= 3 and shared >= 2 and overlap >= 0.1:
                auto.append((holder, target, "parenthetical_acronym", 0.9, evidence_with))
            else:
                review.append((holder, [target], "acronym_low_cooccurrence", 0.6, evidence_with))

    # 3. US state codes: "Covered CA" -> "Covered California".
    for concept in pool:
        if excluded(concept):
            continue
        for variant in state_variants(concept.name):
            target = best(variant)
            if target is not None and target.key != concept.key:
                if (target.kind == "person") == (concept.kind == "person"):
                    evidence = {"expanded": variant, "with": target.name}
                    auto.append((concept, target, "state_abbreviation", 0.92, evidence))

    # 4. Review-only person heuristics.
    people = [c for c in pool if c.kind == "person" and not excluded(c)]
    by_first: dict[str, list[Concept]] = defaultdict(list)
    for person in people:
        tokens = _tokens(person.name)
        if tokens:
            by_first[norm_key(tokens[0])].append(person)
    for person in people:
        tokens = _tokens(person.name)
        first = norm_key(tokens[0]) if tokens else ""
        if len(first) < 3:
            continue
        fuller = [
            p
            for p in by_first[first]
            if p.key != person.key and len(_tokens(p.name)) >= 2 and len(norm_key(p.name)) > 3
        ]
        if len(tokens) == 1 and fuller:
            ranked = sorted(fuller, key=lambda p: -p.degree)[:3]
            review.append(
                (person, ranked, "first_name_only", 0.5 if len(ranked) == 1 else 0.3,
                 {"first_name": tokens[0], "candidates": len(fuller)})
            )  # fmt: skip
        elif len(tokens) == 2 and len(norm_key(tokens[1])) == 1:
            initial = norm_key(tokens[1])
            ranked = [
                p
                for p in fuller
                if len(_tokens(p.name)) >= 2
                and len(norm_key(_tokens(p.name)[-1])) > 1
                and norm_key(_tokens(p.name)[1]).startswith(initial)
            ]
            if ranked:
                ranked = sorted(ranked, key=lambda p: -p.degree)[:3]
                review.append((person, ranked, "first_name_initial", 0.6 if len(ranked) == 1
                               else 0.4, {"initial": tokens[1]}))  # fmt: skip
        elif len(tokens) >= 2:
            last = norm_key(_tokens(re.sub(r"\(.*?\)", "", person.name))[-1])
            for other in fuller:
                if other.id <= person.id or len(_tokens(other.name)) < 2:
                    continue
                other_last = norm_key(_tokens(re.sub(r"\(.*?\)", "", other.name))[-1])
                if len(last) < 4 or len(other_last) < 4 or last == other_last:
                    continue
                ratio = difflib.SequenceMatcher(None, last, other_last).ratio()
                if ratio >= 0.75:
                    a, b = sorted((person, other), key=_canonical_rank)
                    review.append((b, [a], "person_spelling_variant", 0.6,
                                   {"similarity": round(ratio, 3)}))  # fmt: skip

    # 5. Review-only near-identical non-person names (digits must match: "Sprint 10" != "11").
    blocks: dict[str, list[Concept]] = defaultdict(list)
    for key, members in by_key.items():
        head = min(members, key=_canonical_rank)
        if len(key) >= 6 and head.kind != "person" and not excluded(head):
            blocks[key[:4]].append(head)
    for members in blocks.values():
        for index, a in enumerate(members):
            for b in members[index + 1 :]:
                if re.sub(r"\D", "", a.key) != re.sub(r"\D", "", b.key):
                    continue
                if b.key in state_variants(a.name) or a.key in state_variants(b.name):
                    continue
                ratio = difflib.SequenceMatcher(None, a.key, b.key).ratio()
                if ratio >= 0.92:
                    low, high = sorted((a, b), key=_canonical_rank)
                    review.append((high, [low], "similar_name", 0.55,
                                   {"similarity": round(ratio, 3)}))  # fmt: skip

    return _assemble(by_id, auto, review, existing, stats)


def _assemble(
    by_id: dict[UUID, Concept],
    auto: list[tuple[Concept, Concept, str, float, dict[str, Any]]],
    review: list[tuple[Concept, list[Concept], str, float, dict[str, Any]]],
    existing: dict[UUID, list[dict[str, Any]]],
    stats: dict[str, Any],
) -> Plan:
    union = _UnionFind()
    adjacency: dict[UUID, list[tuple[UUID, str, float, dict[str, Any]]]] = defaultdict(list)
    for a, b, method, confidence, evidence in auto:
        union.union(a.id, b.id)
        adjacency[a.id].append((b.id, method, confidence, evidence))
        adjacency[b.id].append((a.id, method, confidence, evidence))
    existing_canonical: dict[UUID, UUID] = {}
    for alias_id, rows in existing.items():
        for row in rows:
            if row["status"] == ACTIVE and row["canonical_entity_id"] in by_id:
                existing_canonical[alias_id] = row["canonical_entity_id"]
                union.union(alias_id, row["canonical_entity_id"])
                adjacency[alias_id].append((row["canonical_entity_id"], "existing", 1.0, {}))
                adjacency[row["canonical_entity_id"]].append((alias_id, "existing", 1.0, {}))
    clusters: dict[UUID, list[UUID]] = defaultdict(list)
    for item in list(union.parent):
        if item in by_id:
            clusters[union.find(item)].append(item)

    links: list[Link] = []
    canonical_of: dict[UUID, UUID] = {}
    for members in clusters.values():
        if len(members) < 2:
            continue
        fixed = {existing_canonical[m] for m in members if m in existing_canonical}
        oversized = len(members) > MAX_CLUSTER
        if len(fixed) == 1:
            head = by_id[next(iter(fixed))]
        else:
            keys = frozenset(by_id[m].key for m in members if "(" not in by_id[m].name)
            head = min((by_id[m] for m in members), key=lambda c: _canonical_rank(c, keys))
        bridged = len(fixed) > 1
        for member in members:
            canonical_of[member] = head.id
        # Best path from each member to the canonical: method of its first hop, minimum
        # confidence along the path.
        best: dict[UUID, tuple[float, str, dict[str, Any], str]] = {head.id: (1.0, "", {}, "")}
        frontier = [head.id]
        while frontier:
            nxt = []
            for node in frontier:
                for other, method, confidence, evidence in adjacency[node]:
                    score = min(best[node][0], confidence)
                    if other not in best or score > best[other][0]:
                        best[other] = (score, method, evidence, by_id[node].name)
                        nxt.append(other)
            frontier = nxt
        for member_id in members:
            if member_id == head.id or member_id in existing:
                continue
            confidence, method, evidence, via = best.get(member_id, (0.5, "cluster", {}, ""))
            status = PROPOSED if (bridged or oversized) else ACTIVE
            note = {**evidence, "via": via, "cluster_size": len(members)}
            if bridged:
                note["reason"] = "bridges existing canonicals"
            if oversized:
                note["reason"] = f"cluster larger than {MAX_CLUSTER}"
            links.append(Link(by_id[member_id], head, status, method, round(confidence, 3), note))

    proposed_pairs = {(link.alias.id, link.canonical.id) for link in links}
    for alias, candidates, method, confidence, evidence in review:
        if alias.id in existing and any(r["status"] == ACTIVE for r in existing[alias.id]):
            continue
        if canonical_of.get(alias.id) and canonical_of.get(alias.id) != alias.id:
            continue  # already auto-linked this run
        for candidate in candidates:
            target = by_id[canonical_of.get(candidate.id, candidate.id)]
            if target.id == alias.id or canonical_of.get(alias.id) == target.id:
                continue
            pair = (alias.id, target.id)
            if pair in proposed_pairs or any(
                r["canonical_entity_id"] == target.id for r in existing.get(alias.id, [])
            ):
                continue
            proposed_pairs.add(pair)
            links.append(Link(alias, target, PROPOSED, method, confidence, dict(evidence)))

    stats["active"] = sum(link.status == ACTIVE for link in links)
    stats["proposed"] = sum(link.status == PROPOSED for link in links)
    stats["clusters_linked"] = len({link.canonical.id for link in links if link.status == ACTIVE})
    by_method: dict[str, int] = defaultdict(int)
    for link in links:
        by_method[f"{link.status}:{link.method}"] += 1
    stats["by_method"] = dict(sorted(by_method.items()))
    return Plan(links, dict(stats))


# -- database ------------------------------------------------------------------------------


def load_concepts(session: Session) -> list[Concept]:
    docs: dict[UUID, set[UUID]] = defaultdict(set)
    for row in session.execute(
        text(
            """
            SELECT r.to_entity_id AS concept_id, r.from_entity_id AS document_id
            FROM entity_relationships AS r JOIN entities AS d ON d.id = r.from_entity_id
            WHERE r.relationship_type = 'MENTIONS' AND d.archived_at IS NULL
            """
        )
    ).mappings():
        docs[row["concept_id"]].add(row["document_id"])
    rows = session.execute(
        text(
            """
            SELECT e.id, e.metadata->>'name' AS name, coalesce(e.metadata->>'kind', '') AS kind
            FROM entities AS e
            WHERE e.entity_type = 'CONCEPT' AND e.archived_at IS NULL
              AND coalesce(btrim(e.metadata->>'name'), '') <> ''
            """
        )
    ).mappings()
    return [
        Concept(
            r["id"], str(r["name"]), str(r["kind"]), len(docs[r["id"]]), frozenset(docs[r["id"]])
        )
        for r in rows
    ]


def load_existing(session: Session) -> dict[UUID, list[dict[str, Any]]]:
    existing: dict[UUID, list[dict[str, Any]]] = defaultdict(list)
    for row in session.execute(
        text("SELECT alias_entity_id, canonical_entity_id, status FROM entity_aliases")
    ).mappings():
        existing[row["alias_entity_id"]].append(dict(row))
    return existing


def apply_plan(session: Session, result: Plan, run_id: str) -> int:
    inserted = 0
    for link in result.links:
        inserted += session.execute(
            text(
                """
                INSERT INTO entity_aliases (id, alias_entity_id, canonical_entity_id, alias_name,
                    canonical_name, status, method, confidence, evidence, run_id)
                VALUES (:id, :alias, :canonical, :alias_name, :canonical_name, :status, :method,
                        :confidence, CAST(:evidence AS jsonb), :run_id)
                ON CONFLICT DO NOTHING
                """
            ),
            {
                "id": uuid4(),
                "alias": link.alias.id,
                "canonical": link.canonical.id,
                "alias_name": link.alias.name,
                "canonical_name": link.canonical.name,
                "status": link.status,
                "method": link.method,
                "confidence": link.confidence,
                "evidence": json.dumps(link.evidence, default=str),
                "run_id": run_id,
            },
        ).rowcount
    return inserted


REVIEW_COLUMNS = (
    "id", "alias_name", "alias_kind", "alias_docs", "canonical_name", "canonical_kind",
    "canonical_docs", "method", "confidence", "evidence", "run_id", "created_at",
)  # fmt: skip


def export_review(session: Session, out: Any) -> int:
    rows = session.execute(
        text(
            """
            SELECT a.id, a.alias_name, ea.metadata->>'kind' AS alias_kind,
                   (SELECT count(*) FROM entity_relationships r
                    WHERE r.to_entity_id = a.alias_entity_id
                      AND r.relationship_type = 'MENTIONS') AS alias_docs,
                   a.canonical_name, ec.metadata->>'kind' AS canonical_kind,
                   (SELECT count(*) FROM entity_relationships r
                    WHERE r.to_entity_id = a.canonical_entity_id
                      AND r.relationship_type = 'MENTIONS') AS canonical_docs,
                   a.method, a.confidence, a.evidence::text AS evidence, a.run_id, a.created_at
            FROM entity_aliases AS a
            JOIN entities AS ea ON ea.id = a.alias_entity_id
            JOIN entities AS ec ON ec.id = a.canonical_entity_id
            WHERE a.status = 'PROPOSED'
            ORDER BY a.method, a.confidence DESC, alias_docs DESC, a.alias_name
            """
        )
    ).mappings()
    writer = csv.writer(out)
    writer.writerow(REVIEW_COLUMNS)
    count = 0
    for row in rows:
        writer.writerow([row[c] for c in REVIEW_COLUMNS])
        count += 1
    return count


# -- query-time helpers ----------------------------------------------------------------------

_QUERY_STOP = frozenset(
    "the and for with what when where which who how did does was were are is about from into "
    "that this those these have has had our you your notes note meeting status update latest "
    "project team".split()
)


def query_keys(query: str, max_words: int = 5) -> list[str]:
    """Normalized 1-5 word n-grams of a query (plus state-code expansions), for alias lookup."""
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9&.'\-]*", query or "")
    keys: list[str] = []
    for size in range(1, max_words + 1):
        for start in range(0, len(words) - size + 1):
            phrase = " ".join(words[start : start + size])
            key = norm_key(phrase)
            if len(key) < 3 or key in OWNER_KEYS or (size == 1 and key in _QUERY_STOP):
                continue
            keys.append(key)
            keys.extend(state_variants(phrase))
    return list(dict.fromkeys(keys))


def canonical_map(session: Session, entity_ids: list[UUID]) -> dict[UUID, tuple[UUID, str]]:
    """ACTIVE alias -> (canonical id, canonical name) for the given entity ids."""
    if not entity_ids:
        return {}
    rows = session.execute(
        text(
            """
            SELECT alias_entity_id, canonical_entity_id, canonical_name FROM entity_aliases
            WHERE status = 'ACTIVE' AND alias_entity_id = ANY(:ids)
            """
        ),
        {"ids": entity_ids},
    ).mappings()
    return {r["alias_entity_id"]: (r["canonical_entity_id"], r["canonical_name"]) for r in rows}


def main() -> None:
    from personal_assistant_api.database import session_factory

    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--apply", action="store_true", help="write the planned rows")
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--export-review", metavar="PATH", help="write PROPOSED rows as CSV")
    parser.add_argument("--show", type=int, default=0, help="print N sample planned links")
    arguments = parser.parse_args()
    session = session_factory()()
    try:
        if arguments.export_review:
            if arguments.export_review == "-":
                count = export_review(session, sys.stdout)
            else:
                with open(arguments.export_review, "w", newline="") as handle:
                    count = export_review(session, handle)
            print(json.dumps({"exported": count}), file=sys.stderr)
            return
        run_id = arguments.run_id or "entity-resolution-" + datetime.now(
            ZoneInfo("America/Chicago")
        ).strftime("%Y%m%d")
        result = plan(load_concepts(session), load_existing(session))
        report: dict[str, Any] = {"run_id": run_id, "apply": arguments.apply, **result.stats}
        if arguments.show:
            report["sample"] = [
                f"{link.status} {link.method} {link.confidence}: {link.alias.name} "
                f"[{link.alias.kind}] -> {link.canonical.name} [{link.canonical.kind}]"
                for link in result.links[: arguments.show]
            ]
        if arguments.apply:
            report["inserted"] = apply_plan(session, result, run_id)
            session.commit()
        print(json.dumps(report, indent=1, default=str))
    finally:
        session.close()


if __name__ == "__main__":
    main()
