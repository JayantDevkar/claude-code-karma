"""A waiting session says whether a question, a plan or a permission prompt is open."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

_tests_dir = Path(__file__).resolve().parent.parent
_api_dir = _tests_dir.parent
if str(_api_dir) not in sys.path:
    sys.path.insert(0, str(_api_dir))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from models.live_session import LiveSessionState  # noqa: E402
from routers import live_sessions  # noqa: E402
from routers.live_sessions import state_to_summary  # noqa: E402
from services import live_transcript  # noqa: E402


@pytest.fixture(autouse=True)
def _clear_transcript_cache():
    live_transcript._pending_cache.clear()
    yield
    live_transcript._pending_cache.clear()


@pytest.fixture
def live_dir(tmp_path, monkeypatch):
    folder = tmp_path / "live-sessions"
    folder.mkdir()

    import models.live_session as live_model
    from services import live_session_store

    monkeypatch.setattr(live_model, "get_live_sessions_dir", lambda: folder)
    monkeypatch.setattr(live_session_store, "get_live_sessions_dir", lambda: folder)
    return folder


def _iso_ago(seconds: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat()


def _fields(session_id: str, state: str, idle_seconds: int, **extra) -> dict:
    return {
        "session_id": session_id,
        "state": state,
        "cwd": "/home/sam/billing",
        "transcript_path": "/home/sam/.claude/projects/-home-sam-billing/missing.jsonl",
        "last_hook": "Stop",
        "updated_at": _iso_ago(idle_seconds),
        "started_at": _iso_ago(idle_seconds + 60),
        "session_ids": [session_id],
        **extra,
    }


def _load(folder: Path, state: str, idle_seconds: int = 5, **fields) -> LiveSessionState:
    path = folder / "s-waiting.json"
    path.write_text(json.dumps(_fields("s-waiting", state, idle_seconds, **fields)))
    return LiveSessionState.from_file(path)


def _use_line(tool_id: str, name: str, tool_input) -> dict:
    block = {"type": "tool_use", "id": tool_id, "name": name, "input": tool_input}
    return {"type": "assistant", "message": {"content": [block]}}


def _result_line(tool_id: str) -> dict:
    block = {"type": "tool_result", "tool_use_id": tool_id, "content": "ok"}
    return {"type": "user", "message": {"content": [block]}}


def _write(path: Path, *lines: dict) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    return str(path)


def _ask(tool_id: str = "q1") -> dict:
    return _use_line(tool_id, "AskUserQuestion", {"questions": [{"question": "Which way?"}]})


def _plan(tool_id: str = "p1") -> dict:
    return _use_line(tool_id, "ExitPlanMode", {"plan": "Do it"})


def _bash(tool_id: str = "b1") -> dict:
    return _use_line(tool_id, "Bash", {"command": "ls", "description": "List"})


def _running_agent(agent_id: str = "a1") -> dict:
    return {
        agent_id: {
            "agent_id": agent_id,
            "agent_type": "Explore",
            "status": "running",
            "started_at": _iso_ago(600),
        }
    }


def test_state_waiting_with_a_pending_question_reads_question(tmp_path, live_dir):
    main = _write(tmp_path / "main.jsonl", _ask())
    state = _load(live_dir, "WAITING", transcript_path=main)
    summary = state_to_summary(state)
    assert summary.status == "waiting"
    assert summary.waiting_for == "question"


def test_state_live_with_a_pending_question_reads_question(tmp_path, live_dir):
    main = _write(tmp_path / "main.jsonl", _ask())
    state = _load(live_dir, "LIVE", 2, transcript_path=main)
    summary = state_to_summary(state)
    assert summary.state == "LIVE"
    assert summary.status == "waiting"
    assert summary.waiting_for == "question"


def test_a_pending_plan_reads_plan(tmp_path, live_dir):
    main = _write(tmp_path / "main.jsonl", _plan())
    summary = state_to_summary(_load(live_dir, "LIVE", 2, transcript_path=main))
    assert summary.status == "waiting"
    assert summary.waiting_for == "plan"


def test_waiting_with_only_a_tool_call_reads_permission(tmp_path, live_dir):
    main = _write(tmp_path / "main.jsonl", _bash())
    summary = state_to_summary(_load(live_dir, "WAITING", transcript_path=main))
    assert summary.status == "waiting"
    assert summary.waiting_for == "permission"


def test_a_question_in_a_running_agents_transcript_is_found(tmp_path, live_dir):
    main = _write(tmp_path / "main.jsonl", _use_line("t1", "Task", {"prompt": "go"}))
    _write(live_transcript.subagent_transcript_path(main, "a1"), _ask())
    state = _load(live_dir, "WAITING", transcript_path=main, subagents=_running_agent())
    assert state_to_summary(state).waiting_for == "question"


@pytest.mark.parametrize(("state", "idle"), [("LIVE", 5), ("STOPPED", 10)])
def test_a_session_that_is_not_waiting_has_none(tmp_path, live_dir, state, idle):
    main = _write(tmp_path / "main.jsonl", _bash())
    summary = state_to_summary(_load(live_dir, state, idle, transcript_path=main))
    assert summary.status != "waiting"
    assert summary.waiting_for is None


def test_waiting_with_no_transcript_reads_permission(tmp_path, live_dir):
    gone = str(tmp_path / "gone.jsonl")
    assert state_to_summary(_load(live_dir, "WAITING", transcript_path=gone)).waiting_for == (
        "permission"
    )
    assert state_to_summary(_load(live_dir, "WAITING", transcript_path="")).waiting_for == (
        "permission"
    )


def test_a_transcript_that_cannot_be_read_reads_permission(tmp_path, live_dir, monkeypatch):
    def broken(path):
        raise RuntimeError("unexpected")

    monkeypatch.setattr(live_sessions, "pending_calls", broken)
    summary = state_to_summary(_load(live_dir, "WAITING", transcript_path=str(tmp_path / "x")))
    assert summary.waiting_for == "permission"


def test_a_transcript_entry_of_a_bad_shape_does_not_fail_the_feed(tmp_path, live_dir):
    odd = _write(
        tmp_path / "odd.jsonl",
        _use_line("t1", "Bash", None),
        {"type": "assistant", "message": {"content": "text"}},
        {"type": "assistant", "message": None},
        {"type": "user", "message": {"content": [None, 3, {"type": "tool_result"}]}},
        _use_line("t2", "AskUserQuestion", None),
    )
    fine = _write(tmp_path / "fine.jsonl", _ask())
    for name, transcript in (("s-odd", odd), ("s-fine", fine)):
        data = _fields(name, "WAITING", 5, transcript_path=transcript)
        (live_dir / f"{name}.json").write_text(json.dumps(data))

    app = FastAPI()
    app.include_router(live_sessions.router, prefix="/live-sessions")
    resp = TestClient(app).get("/live-sessions/active")

    assert resp.status_code == 200, resp.text
    waiting = {row["session_id"]: row["waiting_for"] for row in resp.json()}
    assert waiting == {"s-odd": "permission", "s-fine": "question"}


@pytest.mark.parametrize(
    ("state", "idle", "expected"), [("WAITING", 5, "permission"), ("LIVE", 100, None)]
)
def test_a_session_path_with_no_file_name_does_not_fail_the_feed(live_dir, state, idle, expected):
    root = _fields("s-root", state, idle, transcript_path="/", subagents=_running_agent())
    (live_dir / "s-root.json").write_text(json.dumps(root))
    (live_dir / "s-fine.json").write_text(json.dumps(_fields("s-fine", "STOPPED", 5)))

    app = FastAPI()
    app.include_router(live_sessions.router, prefix="/live-sessions")
    resp = TestClient(app).get("/live-sessions/active")

    assert resp.status_code == 200, resp.text
    waiting = {row["session_id"]: row["waiting_for"] for row in resp.json()}
    assert waiting == {"s-root": expected, "s-fine": None}


BYPASS = "bypassPermissions"


def test_a_bypass_session_waiting_with_no_call_in_its_transcript_waits_on_a_question(
    tmp_path, live_dir
):
    main = _write(tmp_path / "main.jsonl", _bash(), _result_line("b1"))
    summary = state_to_summary(
        _load(live_dir, "WAITING", transcript_path=main, permission_mode=BYPASS)
    )
    assert summary.status == "waiting"
    assert summary.waiting_for == "question"


# ---------------------------------------------------------------------------
# the call the hook recorded: the kind comes from it, not from the transcript
# ---------------------------------------------------------------------------

MARK = "zqmark"


def _stored(name: str, **tool_input) -> dict:
    return {"name": name, "input": tool_input}


def _stored_question() -> dict:
    return _stored("AskUserQuestion", questions=[{"question": "Which way?"}])


@pytest.mark.parametrize("mode", ["default", BYPASS])
def test_a_pending_question_call_gives_question_in_any_mode(tmp_path, live_dir, mode):
    main = _write(tmp_path / "main.jsonl", _bash())
    state = _load(
        live_dir,
        "WAITING",
        transcript_path=main,
        permission_mode=mode,
        pending_call=_stored_question(),
    )
    summary = state_to_summary(state)
    assert summary.status == "waiting"
    assert summary.waiting_for == "question"


@pytest.mark.parametrize("mode", ["default", BYPASS])
def test_a_pending_plan_call_gives_plan(tmp_path, live_dir, mode):
    main = _write(tmp_path / "main.jsonl", _ask())
    call = _stored("ExitPlanMode")
    state = _load(
        live_dir, "WAITING", transcript_path=main, permission_mode=mode, pending_call=call
    )
    assert state_to_summary(state).waiting_for == "plan"


@pytest.mark.parametrize(
    "call",
    [
        _stored("Bash", command="curl", description="Fetch the page"),
        _stored("Agent", description="Look around"),
        _stored("Bash", command="sleep", run_in_background=True),
    ],
)
def test_a_pending_shell_call_gives_permission_even_in_bypass_mode(tmp_path, live_dir, call):
    main = _write(tmp_path / "main.jsonl", _ask())
    state = _load(
        live_dir, "WAITING", transcript_path=main, permission_mode=BYPASS, pending_call=call
    )
    assert state_to_summary(state).waiting_for == "permission"
    # and in default mode the transcript's question does not outvote it
    state = _load(live_dir, "WAITING", transcript_path=main, pending_call=call)
    assert state_to_summary(state).waiting_for == "permission"


def test_a_pending_call_on_a_record_that_is_not_waiting_is_ignored(tmp_path, live_dir):
    main = _write(tmp_path / "main.jsonl", _ask())
    state = _load(live_dir, "LIVE", 2, transcript_path=main, pending_call=_stored("ExitPlanMode"))
    summary = state_to_summary(state)
    assert summary.state == "LIVE"
    assert summary.status == "waiting"
    assert summary.waiting_for == "question"  # the transcript's call, not the stored plan

    quiet = _load(live_dir, "LIVE", 2, pending_call=_stored_question())
    assert state_to_summary(quiet).status != "waiting"
    assert state_to_summary(quiet).waiting_for is None


@pytest.mark.parametrize("stored", [None, {"name": ""}, {"name": 7}])
def test_no_pending_call_falls_back_to_the_transcript_and_the_bypass_rule(
    tmp_path, live_dir, stored
):
    asking = _write(tmp_path / "asking.jsonl", _ask())
    running = _write(tmp_path / "running.jsonl", _bash())
    nothing = _write(tmp_path / "nothing.jsonl", _bash(), _result_line("b1"))

    def kind(transcript: str, mode: str = "default") -> str | None:
        fields = {"transcript_path": transcript, "permission_mode": mode, "pending_call": stored}
        return state_to_summary(_load(live_dir, "WAITING", **fields)).waiting_for

    assert kind(asking) == "question"
    assert kind(running) == "permission"
    assert kind(nothing) == "permission"
    assert kind(running, BYPASS) == "question"
    assert kind(nothing, BYPASS) == "question"


def test_nothing_stored_in_a_pending_call_is_served_raw(live_dir):
    call = {
        "name": f"mcp__{MARK}_tool",
        "input": {
            "command": f"{MARK}-command",
            "description": f"{MARK}-description",
            "file_path": f"/{MARK}-folder/{MARK}-file.py",
            "run_in_background": True,
            "questions": [{"question": f"{MARK}-question"}],
            "content": f"{MARK}-content",
        },
        "extra": f"{MARK}-extra",
    }
    data = _fields("s-mark", "WAITING", 5, pending_call=call)
    (live_dir / "s-mark.json").write_text(json.dumps(data))
    ask = _fields("s-mark-ask", "WAITING", 5, pending_call={**call, "name": "AskUserQuestion"})
    (live_dir / "s-mark-ask.json").write_text(json.dumps(ask))

    app = FastAPI()
    app.include_router(live_sessions.router, prefix="/live-sessions")
    client = TestClient(app)

    seen = 0
    for url in (
        "/live-sessions",
        "/live-sessions/active",
        "/live-sessions/s-mark",
        "/live-sessions/s-mark-ask",
        "/live-sessions/project/-home-sam-billing",
    ):
        resp = client.get(url)
        assert resp.status_code in (200, 404), (url, resp.text)
        assert MARK not in resp.text, url
        assert "pending_call" not in resp.text, url
        seen += resp.status_code == 200
    assert seen >= 3
