"""Body-less POSTs refuse a foreign web page.

A browser sends a POST without a JSON body without a CORS preflight, so CORS
hides the response from the page but the action still runs. These routes have
to check the Origin themselves.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_tests_dir = Path(__file__).resolve().parent.parent
_api_dir = _tests_dir.parent
if str(_api_dir) not in sys.path:
    sys.path.insert(0, str(_api_dir))

from fastapi import FastAPI
from fastapi.testclient import TestClient

DASHBOARD = "http://localhost:5180"

# Path, and the status it answers once past the guard, on an empty database.
ROUTES = [
    ("/admin/reindex?force=true", 200),
    ("/admin/rebuild-fts", 200),
    ("/admin/vacuum", 200),
    ("/admin/repair-github-urls", 200),
    ("/live-sessions/cleanup-old", 200),
    ("/live-sessions/cleanup", 200),
    ("/shells/toolu_unknown/kill", 404),
]


@pytest.fixture
def client(tmp_path, monkeypatch):
    import db.connection as connection
    import db.indexer as indexer
    import models.live_session as live_model
    from config import Settings
    from routers import admin, background_shells, live_sessions

    live_dir = tmp_path / "live-sessions"
    live_dir.mkdir()
    monkeypatch.setattr(live_model, "get_live_sessions_dir", lambda: live_dir)
    monkeypatch.setattr(connection, "get_db_path", lambda: tmp_path / "test_karma.db")
    monkeypatch.setattr(indexer, "sync_all_projects", lambda conn: {})
    monkeypatch.setattr(indexer, "is_db_ready", lambda: True)
    connection._writer = None  # type: ignore[attr-defined]
    connection.get_writer_db()

    app = FastAPI()
    app.include_router(admin.router)
    app.include_router(background_shells.router)
    app.include_router(live_sessions.router, prefix="/live-sessions")
    app.dependency_overrides[live_sessions.get_settings] = lambda: Settings(
        cors_origins=[DASHBOARD]
    )

    yield TestClient(app)

    connection._writer = None  # type: ignore[attr-defined]


@pytest.mark.parametrize("path,_status", ROUTES)
def test_foreign_origin_is_refused(client, path, _status):
    res = client.post(path, headers={"Origin": "https://evil.example"})
    assert res.status_code == 403


@pytest.mark.parametrize("path,status", ROUTES)
@pytest.mark.parametrize("headers", [{}, {"Origin": DASHBOARD}], ids=["no-origin", "dashboard"])
def test_other_callers_pass(client, path, status, headers):
    res = client.post(path, headers=headers)
    assert res.status_code == status
