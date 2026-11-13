"""The standalone UI serves login, and the in-process plugin keeps Slice A plus grooming."""

from __future__ import annotations

import sys

from fastapi.testclient import TestClient

from personal_assistant_api.metis_auth import settings_from_env
from personal_assistant_api.metis_ui import create_app, plugin_dir


def test_login_page_returns_200(monkeypatch) -> None:
    monkeypatch.setenv("METIS_UI_FIXTURES", "1")
    monkeypatch.setenv("METIS_UI_USERNAME", "owner")
    monkeypatch.setenv("METIS_UI_PASSWORD", "not-a-real-passphrase")
    monkeypatch.setenv("METIS_UI_SECRET", "test-session-secret")
    monkeypatch.delenv("DEPLOYMENT_ENV", raising=False)

    app = create_app(settings_from_env())
    response = TestClient(app).get("/login")

    assert response.status_code == 200
    assert "Metis" in response.text


def test_ui_plugin_bundle_has_slice_a_and_live_grooming() -> None:
    bundle = (plugin_dir() / "dist" / "index.js").read_text(encoding="utf-8")
    assert "Engine migrations" in bundle
    assert "Takeaway (your words)" in bundle
    assert 'api("/engines")' in bundle
    assert "grooming" in bundle
    from personal_assistant_api.metis_ui import _STATIC

    page = (_STATIC / "desktop" / "index.html").read_text(encoding="utf-8")
    assert 'aria-label="Takeaway"' in page
    assert "get('/engines')" in page


def test_harness_ops_imports_without_reading_stdin() -> None:
    directory = plugin_dir()
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))
    import harness_ops

    assert "grooming_decide" in harness_ops.OPS
    assert "list_engine_migrations" in harness_ops.OPS
    assert "decide_engine_migration" in harness_ops.OPS
    source = (directory / "plugin_api.py").read_text(encoding="utf-8")
    assert "METIS_PLUGIN_BACKEND" in source
    assert "inprocess" in source
    assert '@router.get("/engines")' in source
    assert '@router.get("/engine-migrations")' in source
