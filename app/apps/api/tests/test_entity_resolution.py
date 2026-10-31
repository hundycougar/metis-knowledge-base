from __future__ import annotations

from uuid import UUID, uuid4

from personal_assistant_api.entity_resolution import (
    ACTIVE,
    PROPOSED,
    Concept,
    norm_key,
    plan,
    query_keys,
    state_variants,
)


def concept(name: str, kind: str = "organization", degree: int = 1, docs: set | None = None):
    return Concept(uuid4(), name, kind, degree, frozenset(docs or set()))


def links_by_alias(result):
    return {(link.alias.name, link.alias.kind): link for link in result.links}


def test_normalization_and_state_codes() -> None:
    assert norm_key("WA HBE") == norm_key("WAHBE") == "wahbe"
    assert norm_key("T-TEC") == "ttec"
    assert "coveredcalifornia" in state_variants("Covered CA")
    assert state_variants("CA") == set()


def test_high_confidence_matches_are_active_and_choose_best_documented_canonical() -> None:
    shared = {uuid4() for _ in range(5)}
    covered = concept("Covered California", degree=106, docs=shared)
    items = [
        covered,
        concept("CoveredCA", degree=3),
        concept("Covered CA", degree=1),
        concept("Covered California (CCA)", degree=4),
        concept("CCA", degree=161, docs=set(list(shared)[:3]) | {uuid4()}),
        concept("TTEC", degree=124),
        concept("Ttec", "project", degree=2),
        concept("T-TEC", degree=6),
    ]
    result = plan(items, {})
    found = links_by_alias(result)

    for name in ("CoveredCA", "Covered CA", "Covered California (CCA)", "CCA"):
        link = found[(name, "organization")]
        assert link.status == ACTIVE and link.canonical is covered
    assert found[("CoveredCA", "organization")].method == "normalized_name"
    assert found[("Covered CA", "organization")].method in {"state_abbreviation", "normalized_name"}
    assert found[("Covered California (CCA)", "organization")].method == "parenthetical_base"
    assert found[("CCA", "organization")].method == "parenthetical_acronym"
    assert found[("Ttec", "project")].canonical.name == "TTEC"  # most documents wins
    assert found[("Ttec", "project")].confidence == 0.92  # cross-kind
    assert found[("T-TEC", "organization")].confidence == 0.97
    assert all(0 < link.confidence <= 1 for link in result.links)


def test_ambiguous_people_and_conflicting_acronyms_are_only_proposed() -> None:
    items = [
        concept("George", "person", degree=262),
        concept("George Georgakopoulos", "person", degree=15),
        concept("George Georgeopoulos", "person", degree=1),
        concept("George G", "person", degree=1),
        concept("SCCAC", "project", degree=10),
        concept("Salesforce Contact Center Amazon Connect (SCCAC)", "project"),
        concept("Salesforce Contact Center with Amazon Connect (SCCAC)", "project"),
        concept("Salesforce Contact Center Amazon Connect", "project"),
        concept("Salesforce Contact Center with Amazon Connect", "project"),
        concept("Hermes", "person"),
        concept("Hermes", "product", degree=19),
        concept("~/.hermes/", "place"),
    ]
    result = plan(items, {})
    statuses = {(link.alias.name, link.method): link.status for link in result.links}

    assert statuses[("George", "first_name_only")] == PROPOSED
    assert statuses[("George G", "first_name_initial")] == PROPOSED
    assert statuses[("George Georgeopoulos", "person_spelling_variant")] == PROPOSED
    assert statuses[("SCCAC", "acronym_conflicting_definitions")] == PROPOSED
    assert statuses[("Hermes", "normalized_name_person_conflict")] == PROPOSED
    assert not any(link.alias.name == "~/.hermes/" for link in result.links)
    assert not any(link.status == ACTIVE and link.alias.kind == "person" for link in result.links)


def test_incremental_run_keeps_existing_canonical_and_never_relinks() -> None:
    old_canonical = concept("Max Q", "project", degree=16)
    linked = concept("MaxQ", "project", degree=11)
    newcomer = concept("Max-Q", "project", degree=40)
    existing = {
        linked.id: [
            {"alias_entity_id": linked.id, "canonical_entity_id": old_canonical.id,
             "status": ACTIVE}
        ]
    }  # fmt: skip
    result = plan([old_canonical, linked, newcomer], existing)

    assert [(link.alias.name, link.canonical.name, link.status) for link in result.links] == [
        ("Max-Q", "Max Q", ACTIVE)
    ]


def test_retracted_links_are_not_recreated() -> None:
    a, b = concept("WAHBE", degree=14), concept("WA HBE", degree=3)
    existing = {b.id: [{"alias_entity_id": b.id, "canonical_entity_id": a.id,
                        "status": "RETRACTED"}]}  # fmt: skip
    assert plan([a, b], existing).links == []


def test_query_keys_cover_phrases_and_state_expansions() -> None:
    keys = query_keys("What did Covered CA decide about the call center?")
    assert "coveredca" in keys and "coveredcalifornia" in keys
    assert "the" not in keys and "what" not in keys
    assert isinstance(UUID(int=1), UUID)
