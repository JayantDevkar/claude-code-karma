"""Tool results: nested blocks read as text, and the full text of a long one on request."""

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from main import app
from tests.api_error_fixtures import SESSION_ID, _base, reply_line, user_line, write_jsonl

ENCODED = "-home-alice-project"
LONG = json.dumps({"body": "## Goal\n" + "x" * 1990, "title": "Export"})


def _ts(n):
    return f"2026-01-10T10:{n:02d}:00.000Z"


def tool_use(uid, parent, ts, tool_id, name, tool_input):
    line = reply_line(uid, parent, ts, "")
    line["message"]["content"] = [
        {"type": "tool_use", "id": tool_id, "name": name, "input": tool_input}
    ]
    line["message"]["stop_reason"] = "tool_use"
    return line


def tool_result(uid, parent, ts, tool_id, content):
    line = _base("user", uid, parent, ts)
    line["message"] = {
        "role": "user",
        "content": [{"type": "tool_result", "tool_use_id": tool_id, "content": content}],
    }
    return line


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def session_files(mock_claude_base):
    project_dir = mock_claude_base / "projects" / ENCODED
    write_jsonl(
        project_dir / f"{SESSION_ID}.jsonl",
        [
            user_line("u1", None, _ts(1), "go"),
            tool_use("a1", "u1", _ts(2), "toolu_long", "Bash", {"command": "gh issue view 1"}),
            tool_result("r1", "a1", _ts(3), "toolu_long", LONG),
            tool_use("a2", "r1", _ts(4), "toolu_refs", "ToolSearch", {"query": "task"}),
            tool_result(
                "r2",
                "a2",
                _ts(5),
                "toolu_refs",
                [
                    {"type": "tool_reference", "tool_name": "TaskCreate"},
                    {"type": "tool_reference", "tool_name": "TaskUpdate"},
                ],
            ),
            tool_use("a3", "r2", _ts(6), "toolu_read", "Read", {"file_path": "/tmp/a.png"}),
            tool_result(
                "r3",
                "a3",
                _ts(7),
                "toolu_read",
                [
                    {"type": "text", "text": "Read the image"},
                    {"type": "image", "source": {"type": "base64", "data": "QUFB"}},
                ],
            ),
        ],
    )
    write_jsonl(
        project_dir / SESSION_ID / "subagents" / "agent-ccc3.jsonl",
        [
            user_line("s0", None, _ts(8), "look"),
            tool_use("s1", "s0", _ts(9), "toolu_sub", "Bash", {"command": "ls"}),
            tool_result("s2", "s1", _ts(10), "toolu_sub", "a\nb"),
        ],
    )


def _by_tool(events):
    return {e["metadata"].get("tool_id"): e["metadata"] for e in events if e.get("metadata")}


def test_timeline_sends_a_preview_and_the_full_length(client, session_files):
    meta = _by_tool(client.get(f"/sessions/{SESSION_ID}/timeline").json())

    assert len(meta["toolu_long"]["result_content"]) == 500
    assert meta["toolu_long"]["result_length"] == len(LONG)
    assert "result_length" not in meta["toolu_refs"]


def test_nested_result_blocks_read_as_text(client, session_files):
    meta = _by_tool(client.get(f"/sessions/{SESSION_ID}/timeline").json())

    assert meta["toolu_refs"]["result_content"] == "TaskCreate\nTaskUpdate"
    assert meta["toolu_read"]["result_content"] == "Read the image\n[image]"


def test_full_result_on_request(client, session_files):
    body = client.get(f"/sessions/{SESSION_ID}/tool-results/toolu_long").json()

    assert body == {
        "tool_use_id": "toolu_long",
        "content": LONG,
        "length": len(LONG),
        "truncated": False,
    }


def test_full_result_of_a_subagent_call(client, session_files):
    body = client.get(f"/sessions/{SESSION_ID}/tool-results/toolu_sub").json()

    assert body["content"] == "a\nb"


def test_unknown_result_is_404(client, session_files):
    assert client.get(f"/sessions/{SESSION_ID}/tool-results/toolu_nope").status_code == 404
    assert client.get("/sessions/no-such-session/tool-results/toolu_long").status_code == 404
