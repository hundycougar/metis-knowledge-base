"""Slice E: the outline board. No migration and no new tools.

Move later reuses the slice B rank. The board posts the rank it loaded.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from personal_assistant_api.mcp_server import READ_ONLY_TOOL_NAMES, declared_tool_names
from personal_assistant_api.writing_service import rank_between

BOARD = (
    Path(__file__).resolve().parents[3]
    / "hermes"
    / "dashboard-plugin"
    / "personal-assistant"
    / "dashboard"
    / "dist"
    / "test-writing-board.js"
)


def test_rank_between_sorts_between_its_neighbors() -> None:
    left = "n"
    right = rank_between(left, None)
    middle = rank_between(left, right)
    assert left < middle < right
    assert rank_between(None, left) < left < right


def test_outline_board_adds_no_tools() -> None:
    assert len(declared_tool_names()) == 106
    assert len(READ_ONLY_TOOL_NAMES) == 43
    assert "assistant.writing.section" not in READ_ONLY_TOOL_NAMES


def test_outline_board_move_later_posts_the_loaded_rank() -> None:
    completed = subprocess.run(
        ["node", str(BOARD)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
