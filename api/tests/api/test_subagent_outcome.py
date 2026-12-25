"""Each subagent row carries its result, cost, tokens and timing, on both the few- and many-agent paths."""

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from main import app
from tests.api_error_fixtures import (
    SESSION_ID,
    limit_line,
    reply_line,
    user_line,
    write_jsonl,
)

ENCODED = "-home-alice-project"


def _ts(minute, second=0):
    return f"2026-01-10T10:{minute:02d}:{second:02d}.000Z"


def _agent_lines(n):
    return [
        user_line(f"u{n}", None, _ts(n), f"Look into part {n}"),
        reply_line(f"a{n}", f"u{n}", _ts(n, 20), "Checking."),
        reply_line(f"b{n}", f"a{n}", _ts(n, 50), f"Part {n} is fine.\nDetails follow."),
    ]


def _session(mock_claude_base, agents):
    project_dir = mock_claude_base / "projects" / ENCODED
    write_jsonl(
        project_dir / f"{SESSION_ID}.jsonl",
        [user_line("m1", None, _ts(0), "go"), reply_line("m2", "m1", _ts(0, 5), "On it.")],
    )
    sub_dir = project_dir / SESSION_ID / "subagents"
    for name, lines in agents.items():
        write_jsonl(sub_dir / f"agent-{name}.jsonl", lines)


@pytest.fixture
def client():
    return TestClient(app)


def _by_id(client):
    return {a["agent_id"]: a for a in client.get(f"/sessions/{SESSION_ID}/subagents").json()}


def test_few_agents_carry_result_cost_and_time(client, mock_claude_base):
    _session(
        mock_claude_base,
        {
            "aaa1": _agent_lines(1),
            "bbb2": [user_line("u9", None, _ts(9), "go"), limit_line("l9", "u9", _ts(9, 10))],
        },
    )
    rows = _by_id(client)

    done = rows["aaa1"]
    assert done["result"] == "Part 1 is fine.\nDetails follow."
    assert done["total_cost"] > 0
    assert (done["input_tokens"], done["output_tokens"]) == (20, 10)
    assert done["start_time"].startswith("2026-01-10T10:01:00")
    assert done["duration_seconds"] == 50

    # A usage-limit turn is not an answer
    assert rows["bbb2"]["result"] is None
    assert rows["bbb2"]["ended_by"] == "limit"


def test_many_agents_take_the_parallel_path_with_the_same_fields(client, mock_claude_base):
    _session(mock_claude_base, {f"c{n}": _agent_lines(n) for n in range(1, 7)})
    rows = _by_id(client)

    assert len(rows) == 6
    assert rows["c3"]["result"] == "Part 3 is fine.\nDetails follow."
    assert rows["c3"]["total_cost"] > 0
    assert rows["c3"]["output_tokens"] == 10
    assert rows["c3"]["duration_seconds"] == 50


def test_a_workflow_agent_answers_through_structured_output(client, mock_claude_base):
    answer = reply_line("w2", "w1", _ts(5, 30), "")
    answer["message"]["content"] = [
        {
            "type": "tool_use",
            "id": "toolu_w",
            "name": "StructuredOutput",
            "input": {"approved": True, "notes": "Tests pass.\nNo changes."},
        }
    ]
    _session(mock_claude_base, {"wf1": [user_line("w1", None, _ts(5), "review it"), answer]})

    assert _by_id(client)["wf1"]["result"] == "approved: true · notes: Tests pass. No changes."
