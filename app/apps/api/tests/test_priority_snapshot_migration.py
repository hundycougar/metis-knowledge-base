from __future__ import annotations

import re
from pathlib import Path


def test_priority_snapshot_revision_fits_the_existing_alembic_version_column() -> None:
    migration = Path(__file__).parents[1] / "migrations" / "versions" / "0006_priority_snapshots.py"
    revision = re.search(r'^revision: str = "([^"]+)"$', migration.read_text(), re.MULTILINE)

    assert revision is not None
    assert len(revision.group(1)) <= 32
