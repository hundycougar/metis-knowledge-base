from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from personal_assistant_api.core import ValidationError
from personal_assistant_api.mem_export import MemExportReader


def _write_export(root: Path) -> None:
    (root / "nested").mkdir(parents=True)
    (root / "Architecture.md").write_text("# Architecture\n\nCanonical data lives in PostgreSQL.\n")
    (root / "nested" / "Unicode.md").write_text("# Café\n\nRésumé notes.\n", encoding="utf-8")
    (root / "ignore.txt").write_text("not a note", encoding="utf-8")


def test_directory_reader_emits_deterministic_provenance_and_checksums() -> None:
    fixture = Path(__file__).parent / "fixtures" / "mem-export"

    notes = MemExportReader().read(fixture)

    assert [note.relative_path for note in notes] == ["Architecture.md", "nested/Unicode.md"]
    assert notes[0].external_id == "Architecture.md"
    assert notes[0].title == "Architecture"
    assert notes[0].content_markdown.startswith("# Architecture")
    assert len(notes[0].checksum) == 64
    assert notes[1].title == "Café"


def test_zip_reader_never_extracts_and_rejects_path_traversal(tmp_path: Path) -> None:
    archive = tmp_path / "mem-export.zip"
    with zipfile.ZipFile(archive, "w") as zip_file:
        zip_file.writestr("valid.md", "# Valid\n\nContent")
        zip_file.writestr("../../escape.md", "# Escape")

    with pytest.raises(ValidationError, match="unsafe archive member path"):
        MemExportReader().read(archive)

    assert not (tmp_path / "escape.md").exists()


def test_reader_rejects_empty_and_invalid_utf8_markdown(tmp_path: Path) -> None:
    (tmp_path / "empty.md").write_text(" \n", encoding="utf-8")
    (tmp_path / "invalid.md").write_bytes(b"\xff\xfe")

    with pytest.raises(ValidationError, match="empty Markdown note"):
        MemExportReader().read(tmp_path)

    (tmp_path / "empty.md").unlink()
    with pytest.raises(ValidationError, match="valid UTF-8"):
        MemExportReader().read(tmp_path)


def test_reader_rejects_unsupported_path_and_oversized_markdown(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="directory or .zip"):
        MemExportReader().read(tmp_path / "missing.md")

    oversized = tmp_path / "large.md"
    oversized.write_text("x" * 101, encoding="utf-8")
    with pytest.raises(ValidationError, match="maximum size"):
        MemExportReader(max_member_bytes=100).read(tmp_path)
