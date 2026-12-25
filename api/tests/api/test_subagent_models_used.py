"""Each subagent says which models really answered, on the list (both paths) and on its own page."""

import pytest
from fastapi.testclient import TestClient

from main import app
from tests.api_error_fixtures import SESSION_ID, limit_line, reply_line, user_line, write_jsonl

ENCODED = "-home-alice-project"
OPUS = "claude-opus-4-8"
SONNET = "claude-sonnet-5-5"


def _ts(second):
    return f"2026-01-10T10:00:{second:02d}.000Z"


def _mixed_agent():
    """Sonnet writes three lines of one reply, then Opus replies twice, then a usage limit."""
    blocks = [reply_line(f"s{i}", "u1", _ts(i), "part", model=SONNET) for i in range(1, 4)]
    for line in blocks:
        line["message"]["id"] = "msg_s"
    return [
        user_line("u1", None, _ts(0), "look"),
        *blocks,
        reply_line("o1", "s3", _ts(5), "ok", model=OPUS),
        reply_line("o2", "o1", _ts(6), "done", model=OPUS),
        limit_line("l1", "o2", _ts(7)),
    ]


@pytest.fixture
def client():
    return TestClient(app)


def _session(mock_claude_base, count):
    project = mock_claude_base / "projects" / ENCODED
    main = [user_line("m1", None, _ts(0), "go"), reply_line("m2", "m1", _ts(1), "On it.")]
    write_jsonl(project / f"{SESSION_ID}.jsonl", main)
    sub_dir = project / SESSION_ID / "subagents"
    write_jsonl(sub_dir / "agent-e0.jsonl", [user_line("u1", None, _ts(0), "look")])
    for n in range(1, count):
        write_jsonl(sub_dir / f"agent-e{n}.jsonl", _mixed_agent())


@pytest.mark.parametrize("endpoint", ["subagents", "subagents/parallel"])
@pytest.mark.parametrize("count", [2, 6], ids=["few", "many"])
def test_list_gives_the_models_that_ran(client, mock_claude_base, endpoint, count):
    _session(mock_claude_base, count)
    rows = {r["agent_id"]: r for r in client.get(f"/sessions/{SESSION_ID}/{endpoint}").json()}

    assert len(rows) == count
    assert rows["e1"]["models_used"] == [OPUS, SONNET]
    assert rows["e1"]["model"] is None
    assert rows["e0"]["models_used"] == []


def test_detail_gives_the_models_that_ran(client, mock_claude_base):
    _session(mock_claude_base, 2)
    body = client.get(f"/agents/{ENCODED}/{SESSION_ID}/agents/e1").json()

    assert body["models_used"] == [OPUS, SONNET]
    assert body["model"] is None
