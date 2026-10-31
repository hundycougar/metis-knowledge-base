"""Inbox-triage reply handling for the Metis Discord bot (pure functions; unit-testable).

James answers the daily inbox digest (personal_assistant_api.inbox_digest, numbered in
assistant.inbox.proposals order) with replies like "approve 1 3, reject 4". Simple replies
(only approve/reject + numbers) are executed deterministically through the same Metis MCP tools
Hermes used (assistant.inbox.approve / assistant.inbox.reject). Anything with overrides
("2 as note due friday") goes to Claude with the Hermes triage procedure.

Numbers are mapped by the TITLE shown in the most recent digest message when it can be found,
so items handled since the digest (which shift the live order) are never confused.
"""
from __future__ import annotations

import re

VERBS = {"approve": "approve", "approved": "approve", "accept": "approve", "ok": "approve",
         "yes": "approve", "reject": "reject", "rejected": "reject", "decline": "reject",
         "no": "reject"}
TRIGGER = re.compile(r"^\s*(approve|accept|reject|decline)\b", re.I)
DIGEST_HEADER = re.compile(r"\*\*Metis inbox — (\d+) to review\*\*")
DIGEST_LINE = re.compile(
    r"^(\d+)\.\s+\S+\s+\*\*(TASK|NOTE|REFERENCE|DISCARD)\*\*\s+(.*?)(?:\s{2}·\s{2}.*)?$")


def looks_like_triage(text: str) -> bool:
    return bool(TRIGGER.match(text or ""))


def _numbers(spec: str) -> list[int] | None:
    """'1 3', '1,3', '1-3', '1 and 3' -> [1, 3]; None if anything else is in there."""
    out: list[int] = []
    for token in re.split(r"[\s,]+|\band\b|&", spec.strip()):
        if not token:
            continue
        if m := re.fullmatch(r"#?(\d{1,2})", token):
            out.append(int(m.group(1)))
        elif m := re.fullmatch(r"(\d{1,2})-(\d{1,2})", token):
            a, b = int(m.group(1)), int(m.group(2))
            if a > b or b - a > 30:
                return None
            out.extend(range(a, b + 1))
        else:
            return None
    return out


def parse_simple(text: str) -> list[tuple[str, int | str]] | None:
    """Parse a reply made only of approve/reject clauses with numbers (or 'all').

    Returns [(verb, number|'all'), ...] in order, or None when the reply needs Claude
    (overrides, free text, unknown words). A number decided twice -> None (ambiguous).
    """
    text = (text or "").strip().rstrip(".!")
    if not looks_like_triage(text):
        return None
    clauses = [c.strip() for c in re.split(r"[;,\n]+|\band then\b|\bthen\b", text) if c.strip()]
    plan: list[tuple[str, int | str]] = []
    verb: str | None = None
    for clause in clauses:
        m = re.match(r"^(\w+)\b(.*)$", clause)
        if m and m.group(1).lower() in VERBS:
            verb, rest = VERBS[m.group(1).lower()], m.group(2)
        elif verb is not None:
            rest = clause  # "approve 1, 3" -> the 3 continues the previous verb
        else:
            return None
        rest = rest.strip()
        if rest.lower() in ("all", "everything", "all of them"):
            plan.append((verb, "all"))
            continue
        nums = _numbers(rest)
        if not nums:
            return None
        plan.extend((verb, n) for n in nums)
    seen: dict[object, str] = {}
    for v, n in plan:
        if n in seen and seen[n] != v:
            return None
        seen[n] = v
    if any(n == "all" for _, n in plan) and len(plan) > 1:
        return None
    return list(dict.fromkeys(plan))


def parse_digest(messages: list[str]) -> dict[int, tuple[str, str]] | None:
    """Number -> (action, title) from the most recent digest; messages oldest first.

    The digest may be split across several Discord messages; lines after the newest header
    are collected until the 'Reply to Metis' footer.
    """
    start = None
    for i, text in enumerate(messages):
        if DIGEST_HEADER.search(text):
            start = i
    if start is None:
        return None
    items: dict[int, tuple[str, str]] = {}
    for text in messages[start:]:
        for line in text.splitlines():
            if line.startswith("Reply to Metis"):
                return items
            if m := DIGEST_LINE.match(line.strip()):
                items[int(m.group(1))] = (m.group(2), m.group(3).strip())
    return items


def _title(p: dict) -> str:
    return str((p.get("proposed") or {}).get("title") or "").strip()


def resolve(plan: list[tuple[str, int | str]], proposals: list[dict],
            digest: dict[int, tuple[str, str]] | None) -> tuple[list[tuple[str, int, dict]], list[str]]:
    """Map the parsed plan to live proposals. Returns (actions, problems)."""
    actions: list[tuple[str, int, dict]] = []
    problems: list[str] = []
    if plan and plan[0][1] == "all":
        verb = plan[0][0]
        if digest:
            plan = [(verb, n) for n in sorted(digest)]
        else:
            return [(verb, i, p) for i, p in enumerate(proposals, 1)], problems
    for verb, n in plan:
        assert isinstance(n, int)
        if digest is not None:
            if n not in digest:
                problems.append(f"#{n} is not in the latest digest")
                continue
            action, title = digest[n]
            # The digest truncates nothing in titles, but Discord may reflow whitespace.
            norm = " ".join(title.split())
            matches = [p for p in proposals if " ".join(_title(p).split()) == norm]
            if len(matches) == 1:
                actions.append((verb, n, matches[0]))
            elif not matches:
                problems.append(f"#{n} “{title}” is no longer pending (already handled?)")
            else:
                problems.append(f"#{n} “{title}” matches {len(matches)} pending items; tell me which")
        else:
            if 1 <= n <= len(proposals):
                actions.append((verb, n, proposals[n - 1]))
            else:
                problems.append(f"#{n} is out of range (only {len(proposals)} pending)")
    return actions, problems
