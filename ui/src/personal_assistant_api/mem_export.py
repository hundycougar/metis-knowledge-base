"""Safe, pure adapter for a user-provided Mem Markdown directory or ZIP export."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

from personal_assistant_api.core import ValidationError


@dataclass(frozen=True)
class MemNote:
    """Normalized source envelope; no persistence or side effects occur in this adapter."""

    relative_path: str
    external_id: str
    title: str
    content_markdown: str
    checksum: str


class MemExportReader:
    """Enumerate Markdown safely without extracting archives or trusting member paths."""

    def __init__(self, *, max_member_bytes: int = 5_000_000, max_members: int = 10_000) -> None:
        self.max_member_bytes = max_member_bytes
        self.max_members = max_members

    def read(self, source_path: Path) -> list[MemNote]:
        if source_path.is_dir():
            return self._read_directory(source_path)
        if source_path.is_file() and source_path.suffix.lower() == ".zip":
            return self._read_zip(source_path)
        raise ValidationError("Mem export path must be an existing directory or .zip archive")

    def _read_directory(self, root: Path) -> list[MemNote]:
        paths = sorted(path for path in root.rglob("*.md") if path.is_file())
        self._check_member_count(len(paths))
        return [
            self._note(root, path.relative_to(root).as_posix(), path.read_bytes()) for path in paths
        ]

    def _read_zip(self, archive_path: Path) -> list[MemNote]:
        try:
            with ZipFile(archive_path) as archive:
                members = [member for member in archive.infolist() if not member.is_dir()]
                self._check_member_count(len(members))
                notes: list[MemNote] = []
                for member in sorted(members, key=lambda item: item.filename):
                    relative_path = self._safe_archive_path(member.filename)
                    if not relative_path.lower().endswith(".md"):
                        continue
                    if member.file_size > self.max_member_bytes:
                        raise ValidationError("Markdown note exceeds configured maximum size")
                    notes.append(self._note(archive_path, relative_path, archive.read(member)))
                return notes
        except BadZipFile as error:
            raise ValidationError("Mem export ZIP archive is invalid") from error

    def _note(self, root: Path, relative_path: str, contents: bytes) -> MemNote:
        if len(contents) > self.max_member_bytes:
            raise ValidationError("Markdown note exceeds configured maximum size")
        try:
            markdown = contents.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ValidationError(
                f"Markdown note {relative_path!r} must use valid UTF-8"
            ) from error
        if not markdown.strip():
            raise ValidationError(f"Markdown note {relative_path!r} is an empty Markdown note")
        title = self._title(markdown, relative_path)
        return MemNote(
            relative_path=relative_path,
            external_id=relative_path,
            title=title,
            content_markdown=markdown,
            checksum=sha256(contents).hexdigest(),
        )

    def _check_member_count(self, count: int) -> None:
        if count > self.max_members:
            raise ValidationError("Mem export exceeds configured member count")

    @staticmethod
    def _safe_archive_path(member_name: str) -> str:
        path = PurePosixPath(member_name)
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise ValidationError("Mem export contains an unsafe archive member path")
        return path.as_posix()

    @staticmethod
    def _title(markdown: str, relative_path: str) -> str:
        for line in markdown.splitlines():
            if line.startswith("# ") and line[2:].strip():
                return line[2:].strip()
        return Path(relative_path).stem
