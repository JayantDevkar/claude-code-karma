"""Refuse requests that a foreign web page can aim at this machine's API."""

import json
import re

from starlette.responses import JSONResponse

from config import settings

LOOPBACK_NAMES = frozenset({"localhost", "127.0.0.1", "[::1]"})
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_HOST_RE = re.compile(r"(\[[0-9a-f:.]+\]|[a-z0-9._-]+)(:\d+)?", re.IGNORECASE)


def _header_values(scope, name: bytes) -> list[str]:
    return [value.decode("latin-1") for key, value in scope["headers"] if key.lower() == name]


def _host_problem(scope) -> str | None:
    hosts = _header_values(scope, b"host")
    match = _HOST_RE.fullmatch(hosts[0]) if len(hosts) == 1 else None
    if match is None:
        return "Host not allowed: the request needs exactly one valid Host header."
    name = match.group(1).lower()
    if name in LOOPBACK_NAMES or name in {extra.lower() for extra in settings.allowed_hosts}:
        return None
    return (
        f"Host not allowed: {name}. If this is your Karma, "
        f"set CLAUDE_KARMA_ALLOWED_HOSTS='{json.dumps([name])}'."
    )


def _origin_problem(scope) -> str | None:
    if scope["method"] in SAFE_METHODS:
        return None
    for origin in _header_values(scope, b"origin"):
        if origin not in settings.cors_origins:
            return (
                f"Origin not allowed: {origin}. If this is your Karma dashboard, "
                "add it to CLAUDE_KARMA_CORS_ORIGINS."
            )
    return None


class RequestGuard:
    """Check Host on every request, and Origin on every request that can change something."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            problem = _host_problem(scope) or _origin_problem(scope)
            if problem:
                await JSONResponse({"detail": problem}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)
