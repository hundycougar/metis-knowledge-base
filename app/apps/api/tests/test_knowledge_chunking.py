from __future__ import annotations

import pytest

from personal_assistant_api.knowledge import CHUNKING_VERSION, ChunkingError, chunk_markdown


def test_chunk_markdown_preserves_heading_paths_and_source_offsets() -> None:
    markdown = (
        "# Architecture\n\nPostgreSQL is canonical.\n\n## Retrieval\n\nUse lexical search first.\n"
    )

    chunks = chunk_markdown(markdown, max_characters=120)

    assert [chunk.heading_path for chunk in chunks] == ["Architecture", "Architecture > Retrieval"]
    assert [chunk.chunk_index for chunk in chunks] == [0, 1]
    assert all(chunk.chunking_version == CHUNKING_VERSION for chunk in chunks)
    assert all(markdown[chunk.start_offset : chunk.end_offset] == chunk.content for chunk in chunks)
    assert chunks[0].end_offset <= chunks[1].start_offset
    assert [chunk.token_count for chunk in chunks] == [4, 5]


def test_chunk_markdown_splits_long_sections_at_paragraph_boundaries_deterministically() -> None:
    markdown = "# Notes\n\nalpha beta gamma delta\n\nepsilon zeta eta theta\n\niota kappa lambda mu"

    first = chunk_markdown(markdown, max_characters=35)
    second = chunk_markdown(markdown, max_characters=35)

    assert [chunk.content for chunk in first] == [chunk.content for chunk in second]
    assert [chunk.chunk_index for chunk in first] == list(range(len(first)))
    assert all(len(chunk.content) <= 35 for chunk in first)
    assert all(
        first[index].end_offset <= first[index + 1].start_offset for index in range(len(first) - 1)
    )


def test_chunk_markdown_rejects_empty_source_content() -> None:
    with pytest.raises(ChunkingError, match="empty"):
        chunk_markdown(" \n\t")
