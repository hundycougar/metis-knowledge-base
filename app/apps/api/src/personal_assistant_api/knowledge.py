"""Deterministic Markdown chunking primitives for canonical knowledge documents."""

from __future__ import annotations

import re
from dataclasses import dataclass

CHUNKING_VERSION = "markdown-heading-v1"
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)
_TOKEN = re.compile(r"\b[\w'-]+\b")


class ChunkingError(ValueError):
    """Raised when source content cannot produce deterministic chunks."""


@dataclass(frozen=True)
class ChunkDraft:
    chunk_index: int
    heading_path: str | None
    content: str
    token_count: int
    start_offset: int
    end_offset: int
    chunking_version: str = CHUNKING_VERSION


def chunk_markdown(markdown: str, max_characters: int = 1_000) -> list[ChunkDraft]:
    """Split Markdown into ordered, heading-aware chunks with source offsets."""
    if not markdown.strip():
        raise ChunkingError("Cannot chunk empty source content")
    if max_characters < 1:
        raise ChunkingError("max_characters must be positive")

    headings = list(_HEADING.finditer(markdown))
    sections: list[tuple[int, int, str | None]] = []
    heading_stack: list[str] = []

    if headings and headings[0].start() > 0:
        sections.append((0, headings[0].start(), None))

    for index, heading in enumerate(headings):
        level = len(heading.group(1))
        heading_stack = heading_stack[: level - 1]
        heading_stack.append(heading.group(2).strip())
        end = headings[index + 1].start() if index + 1 < len(headings) else len(markdown)
        sections.append((heading.start(), end, " > ".join(heading_stack)))

    if not headings:
        sections.append((0, len(markdown), None))

    drafts: list[ChunkDraft] = []
    for start, end, heading_path in sections:
        for part_start, part_end in _split_section(markdown, start, end, max_characters):
            content = markdown[part_start:part_end]
            drafts.append(
                ChunkDraft(
                    chunk_index=len(drafts),
                    heading_path=heading_path,
                    content=content,
                    token_count=len(_TOKEN.findall(content)),
                    start_offset=part_start,
                    end_offset=part_end,
                )
            )
    return drafts


def _split_section(
    markdown: str, start: int, end: int, max_characters: int
) -> list[tuple[int, int]]:
    """Prefer paragraph boundaries, falling back to bounded character windows."""
    while end > start and markdown[end - 1].isspace():
        end -= 1
    if end <= start:
        return []
    if end - start <= max_characters:
        return [(start, end)]

    fragments: list[tuple[int, int]] = []
    cursor = start
    for paragraph in re.finditer(r"\S(?:.*?\S)?(?=\n\s*\n|\Z)", markdown[start:end], re.DOTALL):
        paragraph_start = start + paragraph.start()
        paragraph_end = start + paragraph.end()
        if paragraph_start > cursor:
            cursor = paragraph_start
        if paragraph_end - paragraph_start <= max_characters:
            fragments.append((paragraph_start, paragraph_end))
        else:
            fragments.extend(
                _split_long_fragment(markdown, paragraph_start, paragraph_end, max_characters)
            )
        cursor = paragraph_end
    return fragments


def _split_long_fragment(
    markdown: str, start: int, end: int, max_characters: int
) -> list[tuple[int, int]]:
    fragments: list[tuple[int, int]] = []
    cursor = start
    while cursor < end:
        window_end = min(cursor + max_characters, end)
        if window_end < end:
            break_at = markdown.rfind(" ", cursor, window_end + 1)
            if break_at > cursor:
                window_end = break_at
        while window_end > cursor and markdown[window_end - 1].isspace():
            window_end -= 1
        if window_end == cursor:
            window_end = min(cursor + max_characters, end)
        fragments.append((cursor, window_end))
        cursor = window_end
        while cursor < end and markdown[cursor].isspace():
            cursor += 1
    return fragments
