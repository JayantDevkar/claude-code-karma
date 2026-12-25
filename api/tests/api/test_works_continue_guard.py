"""The caller guard shared by the Remote Control toggle and the Works "continue" action."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_api_dir = Path(__file__).resolve().parent.parent.parent
if str(_api_dir) not in sys.path:
    sys.path.insert(0, str(_api_dir))

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from config import Settings
from routers import live_sessions
from routers.live_sessions import trusted_dashboard

TRUSTED = "http://localhost:5180"
ACTION = "continue a Work"
HEADER = "X-Karma-Works"
GOOD = {"origin": TRUSTED, HEADER: "1"}
CONFIG = Settings(rc_trusted_origins=[TRUSTED])


@pytest.fixture
def client():
    app = FastAPI()

    @app.post("/guarded")
    def guarded(request: Request):
        trusted_dashboard(request, CONFIG, ACTION, HEADER)
        return {"passed": True}

    return TestClient(app)


@pytest.fixture
def rc_client(tmp_path, monkeypatch):
    import models.live_session as live_model

    monkeypatch.setattr(live_model, "get_live_sessions_dir", lambda: tmp_path)
    app = FastAPI()
    app.include_router(live_sessions.router, prefix="/live-sessions")
    app.dependency_overrides[live_sessions.get_settings] = lambda: CONFIG
    return TestClient(app)


def test_trusted_dashboard_refuses_no_origin_another_origin_and_a_missing_header(client):
    assert client.post("/guarded", headers=GOOD).json() == {"passed": True}
    assert client.post("/guarded", headers={HEADER: "1"}).status_code == 403
    for origin in ("http://localhost:5173", "http://evil.example", "null"):
        assert client.post("/guarded", headers={"origin": origin, HEADER: "1"}).status_code == 403
    assert client.post("/guarded", headers={"origin": TRUSTED}).status_code == 403
    assert (
        client.post("/guarded", headers={"origin": TRUSTED, "x-karma-rc": "1"}).status_code == 403
    )
    for value in ("0", "true"):
        assert (
            client.post("/guarded", headers={"origin": TRUSTED, HEADER: value}).status_code == 403
        )


def test_remote_control_is_guarded_as_before(rc_client, monkeypatch):
    calls = []
    real = live_sessions.trusted_dashboard

    def spy(request, config, action, header):
        calls.append((action, header))
        return real(request, config, action, header)

    monkeypatch.setattr(live_sessions, "trusted_dashboard", spy)

    url = "/live-sessions/some-session/remote-control"
    body = {"desired": "on"}
    no_origin = rc_client.post(url, json=body, headers={"x-karma-rc": "1"})
    other = rc_client.post(
        url, json=body, headers={"origin": "http://localhost:5173", "x-karma-rc": "1"}
    )
    no_header = rc_client.post(url, json=body, headers={"origin": TRUSTED})
    zero = rc_client.post(url, json=body, headers={"origin": TRUSTED, "x-karma-rc": "0"})

    assert [r.status_code for r in (no_origin, other, no_header, zero)] == [403, 403, 403, 403]
    assert "Origin" in no_origin.json()["detail"]
    assert "Origin http://localhost:5173" in other.json()["detail"]
    assert all(
        "toggle Remote Control" in r.json()["detail"] for r in (no_origin, other, no_header, zero)
    )
    assert set(calls) == {("toggle Remote Control", "X-Karma-RC")}
    assert "X-Karma-RC" in no_header.json()["detail"]

    # Past the guard the route runs as before: no such live session.
    passed = rc_client.post(url, json=body, headers={"origin": TRUSTED, "x-karma-rc": "1"})
    assert passed.status_code == 404
    assert "Live session not found" in passed.json()["detail"]


def test_the_preflight_allows_the_new_header():
    from main import app

    url = "/works/ENG-100/continue-in-terminal"
    preflight = {"Origin": TRUSTED, "Access-Control-Request-Method": "POST"}
    client = TestClient(app)

    ok = client.options(url, headers={**preflight, "Access-Control-Request-Headers": HEADER})
    assert ok.status_code == 200
    assert HEADER.lower() in ok.headers["access-control-allow-headers"].lower()

    other = client.options(
        url, headers={**preflight, "Access-Control-Request-Headers": "x-karma-other"}
    )
    assert other.status_code == 400
