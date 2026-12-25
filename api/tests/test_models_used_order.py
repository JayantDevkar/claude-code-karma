"""models_used lists the model that gave the most replies first."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from db import indexer
from db.schema import ensure_schema
from models.agent import Agent
from models.session import Session
from models.usage import ModelTally

from .api_error_fixtures import SESSION_ID, limit_line, reply_line, user_line, write_jsonl

OPUS = "claude-opus-4-8"
SONNET = "claude-sonnet-5-5"
HAIKU = "claude-haiku-4-5-20251001"
ENCODED = "-home-alice-project"


def _ts(n):
    return f"2026-01-10T10:{n // 60:02d}:{n % 60:02d}.000Z"


def _lines(*replies):
    """One line per (message id, model); a repeated id is another content block of that reply."""
    lines = [user_line("u0", None, _ts(0), "go")]
    for i, (message_id, model) in enumerate(replies, start=1):
        line = reply_line(f"a{i}", "u0", _ts(i), "ok", model=model)
        line["message"]["id"] = message_id
        lines.append(line)
    return lines


MINORITY_FIRST = _lines(("m1", SONNET), ("m2", OPUS), ("m3", OPUS), ("m4", HAIKU), ("m5", OPUS))
# Sonnet writes four lines but one reply
MANY_BLOCKS = _lines(*[("m1", SONNET)] * 4, ("m2", OPUS), ("m3", OPUS))
TIE = _lines(("m1", SONNET), ("m2", OPUS), ("m3", HAIKU), ("m4", HAIKU), ("m5", OPUS))
WITH_SYNTHETIC = [
    *_lines(("m1", OPUS)),
    limit_line("l1", "a1", _ts(10)),
    limit_line("l2", "a1", _ts(11)),
]

CASES = [
    pytest.param(MINORITY_FIRST, [OPUS, SONNET, HAIKU], id="most replies first, tie by first seen"),
    pytest.param(MANY_BLOCKS, [OPUS, SONNET], id="a reply counts once"),
    pytest.param(TIE, [OPUS, HAIKU, SONNET], id="tie by first seen"),
    pytest.param(WITH_SYNTHETIC, [OPUS], id="synthetic skipped"),
    pytest.param(_lines(), [], id="no replies"),
]


@pytest.fixture(autouse=True)
def _fresh_caches():
    Session.clear_all_caches()
    Agent.clear_all_caches()


@pytest.mark.parametrize("lines, expected", CASES)
def test_session_order(tmp_path, lines, expected):
    path = write_jsonl(tmp_path / ENCODED / f"{SESSION_ID}.jsonl", lines)
    assert Session.from_path(path).get_models_used() == expected


@pytest.mark.parametrize("lines, expected", CASES)
def test_agent_order(tmp_path, lines, expected):
    path = write_jsonl(tmp_path / ENCODED / "agent-abc123.jsonl", lines)
    assert Agent.from_path(path).get_models_used() == expected


@pytest.mark.parametrize("lines, expected", CASES)
async def test_async_session_order(tmp_path, lines, expected):
    pytest.importorskip("aiofiles")
    from models.async_session import AsyncSession

    path = write_jsonl(tmp_path / f"{SESSION_ID}.jsonl", lines)
    assert (await AsyncSession(path).get_metadata())["models_used"] == expected


async def test_async_analytics_sum_replies_over_sessions(tmp_path):
    pytest.importorskip("aiofiles")
    from models.async_session import calculate_analytics_async

    paths = [
        write_jsonl(tmp_path / "s1.jsonl", _lines(("m1", SONNET), ("m2", SONNET), ("m3", HAIKU))),
        write_jsonl(tmp_path / "s2.jsonl", _lines(*[(f"n{i}", OPUS) for i in range(5)])),
        write_jsonl(tmp_path / "s3.jsonl", _lines(*[(f"o{i}", HAIKU) for i in range(3)])),
    ]
    result = await calculate_analytics_async(paths)
    assert result["models_used"] == [OPUS, HAIKU, SONNET]


def test_a_reply_without_an_id_falls_back_to_request_id_then_uuid():
    tally = ModelTally()
    for request_id, uuid, model in (
        ("req_1", "u1", SONNET),
        ("req_1", "u2", SONNET),
        (None, "u3", OPUS),
        (None, "u4", OPUS),
    ):
        tally.add(SimpleNamespace(message_id=None, request_id=request_id, uuid=uuid, model=model))
    assert tally.counts == {SONNET: 1, OPUS: 2}
    assert tally.models == [OPUS, SONNET]


def test_v35_upgrade_makes_the_next_sync_rewrite_the_old_order(tmp_path, monkeypatch):
    monkeypatch.setattr("services.subagent_types.get_all_subagent_types", lambda *a, **k: {})
    project = tmp_path / ENCODED
    write_jsonl(project / "s-multi.jsonl", MINORITY_FIRST)
    write_jsonl(project / "s-single.jsonl", _lines(("m1", OPUS)))
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    ensure_schema(conn)
    assert indexer.sync_project(conn, project)["indexed"] == 2
    assert indexer.sync_project(conn, project)["indexed"] == 0

    old_order = json.dumps([SONNET, OPUS, HAIKU])
    conn.execute("UPDATE sessions SET models_used = ? WHERE uuid = 's-multi'", (old_order,))
    conn.execute("DELETE FROM schema_version")
    conn.execute("INSERT INTO schema_version (version) VALUES (34)")
    conn.commit()
    ensure_schema(conn)

    assert indexer.sync_project(conn, project)["indexed"] == 1
    stored = conn.execute("SELECT models_used FROM sessions WHERE uuid = 's-multi'").fetchone()[0]
    assert json.loads(stored) == [OPUS, SONNET, HAIKU]
