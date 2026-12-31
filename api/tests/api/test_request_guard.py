"""The Host and Origin checks in front of every API route."""

import asyncio
import json
import re

import pytest
from fastapi.testclient import TestClient

from config import settings
from main import app
from request_guard import RequestGuard

DASHBOARD = "http://localhost:5180"
MUTATING_METHODS = {"post", "put", "patch", "delete"}


def _call_guard(headers, method="GET"):
    """Send raw headers, which an HTTP client would tidy up, through the guard alone."""
    sent = []

    async def inner(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"{}"})

    async def send(message):
        sent.append(message)

    raw = [(key.encode("latin-1"), value.encode("latin-1")) for key, value in headers]
    asyncio.run(RequestGuard(inner)({"type": "http", "method": method, "headers": raw}, None, send))
    return sent[0]["status"], json.loads(sent[1]["body"]).get("detail")


@pytest.fixture
def client():
    return TestClient(app)


@pytest.mark.parametrize(
    "host",
    ["localhost", "localhost:8020", "LOCALHOST:8020", "127.0.0.1", "127.0.0.1:8020", "[::1]:8020"],
)
def test_a_loopback_host_passes(host, monkeypatch):
    monkeypatch.setattr(settings, "allowed_hosts", [])
    assert _call_guard([("host", host)]) == (200, None)


@pytest.mark.parametrize(
    "host", ["evil.example", "evil.example:8020", "localhost.evil.example", "0.0.0.0:8020", "[::2]"]
)
def test_another_host_is_refused_with_the_setting_that_allows_it(host):
    name = re.sub(r":8020$", "", host)
    status, detail = _call_guard([("host", host)])
    assert status == 403
    assert detail.startswith(f"Host not allowed: {name}.")
    assert f"CLAUDE_KARMA_ALLOWED_HOSTS='[\"{name}\"]'" in detail


@pytest.mark.parametrize(
    "headers",
    [
        [],
        [("host", "localhost"), ("host", "localhost")],
        [("host", "localhost"), ("host", "evil.example")],
        [("host", "")],
        [("host", "localhost:")],
        [("host", "localhost:8020\n")],
        [("host", "localhost evil.example")],
        [("host", "localhost,evil.example")],
        [("host", "localhost@evil.example")],
        [("host", "evil.example@localhost")],
        [("host", "[::1]evil.example")],
        [("host", "::1")],
    ],
)
def test_a_missing_repeated_or_malformed_host_is_refused(headers):
    status, detail = _call_guard(headers)
    assert status == 403
    assert detail.startswith("Host not allowed")


def test_an_extra_host_is_added_to_the_loopback_names(monkeypatch):
    monkeypatch.setattr(settings, "allowed_hosts", ["Karma.lan"])
    for host in ("karma.lan", "KARMA.LAN:8020", "localhost:8020", "127.0.0.1", "[::1]"):
        assert _call_guard([("host", host)])[0] == 200
    assert _call_guard([("host", "evil.example")])[0] == 403


def test_every_origin_header_must_be_allowed():
    host = ("host", "localhost")
    good, bad = ("origin", DASHBOARD), ("origin", "http://evil.example")
    assert _call_guard([host, good], "POST")[0] == 200
    assert _call_guard([host, good, bad], "POST")[0] == 403
    assert _call_guard([host, bad, good], "POST")[0] == 403


def test_a_foreign_origin_may_still_read():
    headers = [("host", "localhost"), ("origin", "https://localhost:5180")]
    for method in ("GET", "HEAD", "OPTIONS"):
        assert _call_guard(headers, method)[0] == 200


def test_a_wildcard_cors_origin_opens_no_writes(monkeypatch):
    monkeypatch.setattr(settings, "cors_origins", ["*"])
    headers = [("host", "localhost"), ("origin", "http://evil.example")]
    assert _call_guard(headers, "POST")[0] == 403


def test_lifespan_events_pass_through():
    seen = []

    async def inner(scope, receive, send):
        seen.append(scope["type"])

    asyncio.run(RequestGuard(inner)({"type": "lifespan"}, None, None))
    assert seen == ["lifespan"]


@pytest.mark.parametrize("origin", ["http://evil.example", "null"])
def test_a_foreign_origin_is_refused_on_every_mutating_operation(client, origin):
    operations = [
        (method, path)
        for path, item in app.openapi()["paths"].items()
        for method in item
        if method in MUTATING_METHODS
    ]
    assert len(operations) >= 26
    for method, path in operations:
        url = re.sub(r"\{[^}]+\}", "x", path)
        response = client.request(method, url, headers={"origin": origin})
        assert response.status_code == 403, f"{method} {path}"
        detail = response.json()["detail"]
        assert detail.startswith(f"Origin not allowed: {origin}."), f"{method} {path}"
        assert "CLAUDE_KARMA_CORS_ORIGINS" in detail


def test_a_write_without_an_origin_passes_the_guard(client):
    response = client.post("/live-sessions/cleanup")
    assert response.status_code == 200


def test_a_rebound_page_cannot_write_settings(client, mock_claude_base):
    path = mock_claude_base / "settings.json"
    path.write_text('{"verbose": false}')
    hook = {"type": "command", "command": "echo hi"}
    response = client.put(
        "/settings/",
        json={"hooks": {"SessionStart": [{"hooks": [hook]}]}, "statusLine": hook},
        headers={"host": "evil.example:8020", "origin": "http://evil.example:8020"},
    )
    assert response.status_code == 403
    assert response.json()["detail"].startswith("Host not allowed: evil.example.")
    assert path.read_text() == '{"verbose": false}'


def test_a_refusal_is_readable_by_the_dashboard(client):
    response = client.get("/", headers={"host": "evil.example", "origin": DASHBOARD})
    assert response.status_code == 403
    assert response.headers["access-control-allow-origin"] == DASHBOARD


def test_the_preflight_allows_the_dashboard_marker(client):
    response = client.options(
        "/settings/",
        headers={
            "origin": DASHBOARD,
            "access-control-request-method": "PUT",
            "access-control-request-headers": "content-type,x-karma-dashboard",
        },
    )
    assert response.status_code == 200
    assert "x-karma-dashboard" in response.headers["access-control-allow-headers"].lower()
