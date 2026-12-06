"""Display status for sessions whose claude process or background work is still alive."""

from __future__ import annotations

import asyncio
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

from models.live_session import LiveSessionState, SessionStatus  # noqa: E402
from routers import live_sessions  # noqa: E402
from routers.live_sessions import (  # noqa: E402
    IDLE_THRESHOLD,
    OLD_SESSION_THRESHOLD,
    STARTING_TIMEOUT,
    determine_status,
    state_to_summary,
)
from services import live_transcript  # noqa: E402


def _iso_ago(seconds: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat()


def _subagent(agent_id: str, status: str, **extra) -> dict:
    return {
        "agent_id": agent_id,
        "agent_type": "Explore",
        "status": status,
        "started_at": _iso_ago(600),
        **extra,
    }


def _load(tmp_path: Path, state: str, idle_seconds: int = 5, **fields) -> LiveSessionState:
    data = {
        "session_id": "s-live-api",
        "state": state,
        "cwd": "/home/alice/project",
        "transcript_path": "/home/alice/.claude/projects/-home-alice-project/s-live-api.jsonl",
        "last_hook": "Stop",
        "updated_at": _iso_ago(idle_seconds),
        "started_at": _iso_ago(idle_seconds + 60),
        "session_ids": ["s-live-api"],
        **fields,
    }
    path = tmp_path / "s-live-api.json"
    path.write_text(json.dumps(data))
    return LiveSessionState.from_file(path)


def _patch_probe(monkeypatch, alive: bool, seen: list | None = None) -> None:
    def probe(pid):
        if seen is not None:
            seen.append(pid)
        return alive

    monkeypatch.setattr(live_sessions, "pid_is_live_claude", probe)


# ---------------------------------------------------------------------------
# A3 — STARTING with a live process is not ended
# ---------------------------------------------------------------------------


def test_starting_past_timeout_with_live_pid_stays_starting(tmp_path, monkeypatch):
    seen: list = []
    _patch_probe(monkeypatch, alive=True, seen=seen)
    state = _load(tmp_path, "STARTING", STARTING_TIMEOUT + 60, terminal={"pid": 4242})
    assert determine_status(state) == SessionStatus.STARTING
    assert seen == [4242]


def test_starting_past_timeout_with_dead_pid_is_ended(tmp_path, monkeypatch):
    _patch_probe(monkeypatch, alive=False)
    state = _load(tmp_path, "STARTING", STARTING_TIMEOUT + 60, terminal={"pid": 4242})
    assert determine_status(state) == SessionStatus.ENDED


def test_starting_past_timeout_without_terminal_is_ended_and_never_probes(tmp_path, monkeypatch):
    def boom(pid):
        raise AssertionError("no pid probe without a pid")

    monkeypatch.setattr(live_sessions, "pid_is_live_claude", boom)
    state = _load(tmp_path, "STARTING", STARTING_TIMEOUT + 60)
    assert determine_status(state) == SessionStatus.ENDED
    state = _load(tmp_path, "STARTING", STARTING_TIMEOUT + 60, terminal={"tmux": False})
    assert determine_status(state) == SessionStatus.ENDED


def test_starting_within_timeout_never_probes(tmp_path, monkeypatch):
    def boom(pid):
        raise AssertionError("no pid probe inside the timeout")

    monkeypatch.setattr(live_sessions, "pid_is_live_claude", boom)
    state = _load(tmp_path, "STARTING", 30, terminal={"pid": 4242})
    assert determine_status(state) == SessionStatus.STARTING


# ---------------------------------------------------------------------------
# A3 — /cleanup-old spares sessions whose process is alive
# ---------------------------------------------------------------------------


@pytest.fixture
def client(tmp_path, monkeypatch):
    live_dir = tmp_path / "live-sessions"
    live_dir.mkdir()

    import models.live_session as live_model
    from config import Settings
    from services import live_session_store

    monkeypatch.setattr(live_model, "get_live_sessions_dir", lambda: live_dir)
    monkeypatch.setattr(live_session_store, "get_live_sessions_dir", lambda: live_dir)

    app = FastAPI()
    app.include_router(live_sessions.router, prefix="/live-sessions")
    app.dependency_overrides[live_sessions.get_settings] = lambda: Settings(
        cors_origins=["http://localhost:5173"]
    )
    client = TestClient(app)
    client.live_dir = live_dir  # type: ignore[attr-defined]
    return client


def _write_session(live_dir: Path, session_id: str, state: str, idle: int, pid=None) -> None:
    data = {
        "session_id": session_id,
        "state": state,
        "cwd": "/home/alice/project",
        "transcript_path": f"/home/alice/.claude/projects/-home-alice-project/{session_id}.jsonl",
        "last_hook": "PostToolUse",
        "updated_at": _iso_ago(idle),
        "started_at": _iso_ago(idle + 60),
        "session_ids": [session_id],
    }
    if pid is not None:
        data["terminal"] = {"pid": pid}
    (live_dir / f"{session_id}.json").write_text(json.dumps(data))


def test_cleanup_old_keeps_starting_session_with_live_process(client, monkeypatch):
    _patch_probe(monkeypatch, alive=True)
    _write_session(client.live_dir, "at-prompt", "STARTING", STARTING_TIMEOUT + 60, pid=4242)

    body = client.post("/live-sessions/cleanup-old").json()
    assert body["starting_deleted"] == 0
    assert body["kept"] == 1
    assert (client.live_dir / "at-prompt.json").exists()


def test_cleanup_old_deletes_starting_session_with_dead_process(client, monkeypatch):
    _patch_probe(monkeypatch, alive=False)
    _write_session(client.live_dir, "gone", "STARTING", STARTING_TIMEOUT + 60, pid=4242)
    _write_session(client.live_dir, "legacy", "STARTING", STARTING_TIMEOUT + 60)

    body = client.post("/live-sessions/cleanup-old").json()
    assert body["starting_deleted"] == 2
    assert not (client.live_dir / "gone.json").exists()
    assert not (client.live_dir / "legacy.json").exists()


def test_cleanup_old_keeps_idle_session_with_live_process(client, monkeypatch):
    _patch_probe(monkeypatch, alive=True)
    _write_session(client.live_dir, "quiet", "LIVE", OLD_SESSION_THRESHOLD + 60, pid=4242)

    body = client.post("/live-sessions/cleanup-old").json()
    assert body["deleted"] == 0
    assert body["kept"] == 1
    assert (client.live_dir / "quiet.json").exists()


def test_cleanup_old_deletes_idle_session_with_dead_process(client, monkeypatch):
    _patch_probe(monkeypatch, alive=False)
    _write_session(client.live_dir, "dead", "LIVE", OLD_SESSION_THRESHOLD + 60, pid=4242)
    _write_session(client.live_dir, "legacy", "LIVE", OLD_SESSION_THRESHOLD + 60)

    body = client.post("/live-sessions/cleanup-old").json()
    assert body["deleted"] == 2
    assert not (client.live_dir / "dead.json").exists()
    assert not (client.live_dir / "legacy.json").exists()


# ---------------------------------------------------------------------------
# A4 — STOPPED while the hook saw background subagents still working reads like LIVE
# ---------------------------------------------------------------------------


def _running() -> dict:
    return {"a1": _subagent("a1", "running")}


def test_stopped_awaiting_background_reads_active_when_recent(tmp_path):
    state = _load(tmp_path, "STOPPED", 10, subagents=_running(), awaiting_background=True)
    assert determine_status(state) == SessionStatus.ACTIVE


def test_stopped_awaiting_background_reads_idle_after_idle_threshold(tmp_path):
    state = _load(tmp_path, "STOPPED", 100, subagents=_running(), awaiting_background=True)
    assert determine_status(state) == SessionStatus.IDLE


def test_stopped_awaiting_background_decays_to_stale_after_grace(tmp_path):
    state = _load(tmp_path, "STOPPED", 700, subagents=_running(), awaiting_background=True)
    assert determine_status(state) == SessionStatus.STALE


def test_stopped_awaiting_background_boundaries(tmp_path):
    grace = live_sessions.BACKGROUND_WORK_GRACE
    for idle, expected in (
        (IDLE_THRESHOLD - 5, SessionStatus.ACTIVE),
        (IDLE_THRESHOLD + 5, SessionStatus.IDLE),
        (grace - 5, SessionStatus.IDLE),
        (grace + 5, SessionStatus.STALE),
    ):
        state = _load(tmp_path, "STOPPED", idle, subagents=_running(), awaiting_background=True)
        assert determine_status(state) == expected


@pytest.mark.parametrize("fields", [{}, {"awaiting_background": False}])
def test_stopped_with_leaked_running_record_but_no_hook_evidence_goes_stale(tmp_path, fields):
    state = _load(tmp_path, "STOPPED", 100, subagents=_running(), **fields)
    assert determine_status(state) == SessionStatus.STALE


@pytest.mark.parametrize("fields", [{}, {"awaiting_background": False}])
def test_stopped_with_leaked_running_record_but_no_hook_evidence_reads_stopped(tmp_path, fields):
    state = _load(tmp_path, "STOPPED", 10, subagents=_running(), **fields)
    assert determine_status(state) == SessionStatus.STOPPED


def test_stopped_awaiting_background_without_running_subagents_goes_stale(tmp_path):
    done = {"a1": _subagent("a1", "completed", completed_at=_iso_ago(50))}
    state = _load(tmp_path, "STOPPED", 100, subagents=done, awaiting_background=True)
    assert determine_status(state) == SessionStatus.STALE
    assert determine_status(_load(tmp_path, "STOPPED", 100, awaiting_background=True)) == (
        SessionStatus.STALE
    )


def test_stopped_without_subagents_keeps_stopped_then_stale(tmp_path):
    assert determine_status(_load(tmp_path, "STOPPED", 10)) == SessionStatus.STOPPED
    assert determine_status(_load(tmp_path, "STOPPED", 100)) == SessionStatus.STALE


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ("STALE", SessionStatus.STALE),
        ("WAITING", SessionStatus.WAITING_INPUT),
        ("INTERRUPTED", SessionStatus.INTERRUPTED),
        ("ENDED", SessionStatus.ENDED),
    ],
)
def test_awaiting_background_does_not_change_other_states(tmp_path, state, expected):
    loaded = _load(tmp_path, state, 10, subagents=_running(), awaiting_background=True)
    assert determine_status(loaded) == expected


def test_summary_of_stopped_awaiting_background_session_is_active(tmp_path):
    state = _load(tmp_path, "STOPPED", 10, subagents=_running(), awaiting_background=True)
    summary = state_to_summary(state)
    assert summary.state == "STOPPED"
    assert summary.status == "active"
    assert summary.active_subagent_count == 1
    assert summary.subagents["a1"]["status"] == "running"


def test_summary_of_stopped_session_with_leaked_running_record_is_stopped(tmp_path):
    summary = state_to_summary(_load(tmp_path, "STOPPED", 10, subagents=_running()))
    assert summary.status == "stopped"


# ---------------------------------------------------------------------------
# terminal.captured_at flows through the state model and response
# ---------------------------------------------------------------------------

CAPTURED_AT = "2026-12-06T09:56:40+00:00"


def test_state_with_captured_at_loads_and_summarises(tmp_path):
    state = _load(
        tmp_path, "LIVE", terminal={"pid": 4242, "tty": "/dev/ttys006", "captured_at": CAPTURED_AT}
    )
    assert state.terminal.captured_at == CAPTURED_AT
    summary = state_to_summary(state)
    assert summary.terminal.pid == 4242
    assert summary.model_dump(mode="json")["session_id"] == "s-live-api"


def test_get_live_session_with_captured_at_validates(client, monkeypatch):
    _patch_probe(monkeypatch, alive=True)
    _write_session(client.live_dir, "cap", "LIVE", 5, pid=4242)
    path = client.live_dir / "cap.json"
    data = json.loads(path.read_text())
    data["terminal"]["captured_at"] = CAPTURED_AT
    path.write_text(json.dumps(data))

    for url in ("/live-sessions/cap", "/live-sessions"):
        resp = client.get(url)
        assert resp.status_code == 200, resp.text
    assert client.get("/live-sessions/cap").json()["terminal"]["pid"] == 4242


def test_old_state_without_awaiting_background_parses(tmp_path):
    assert _load(tmp_path, "STOPPED").awaiting_background is False


# ---------------------------------------------------------------------------
# A long tool call writes no hook event, so the transcript decides active vs idle
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _clear_transcript_cache():
    live_transcript._pending_cache.clear()
    yield
    live_transcript._pending_cache.clear()


def _use_line(tool_id: str, name: str) -> dict:
    return {
        "type": "assistant",
        "message": {"content": [{"type": "tool_use", "id": tool_id, "name": name, "input": {}}]},
    }


def _result_line(tool_id: str) -> dict:
    return {
        "type": "user",
        "message": {"content": [{"type": "tool_result", "tool_use_id": tool_id, "content": "ok"}]},
    }


def _transcript(path: Path, *tools: str, answered: tuple[str, ...] = ()) -> str:
    """Write a transcript with one tool_use per name (ids t0, t1, ...); ids in answered finish."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [_use_line(f"t{i}", name) for i, name in enumerate(tools)]
    lines += [_result_line(f"t{i}") for i, name in enumerate(tools) if f"t{i}" in answered]
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    return str(path)


def _subagent_transcript(main: str, agent_id: str, *tools: str) -> None:
    _transcript(live_transcript.subagent_transcript_path(main, agent_id), *tools)


def test_live_idle_with_tool_call_still_running_reads_active(tmp_path):
    main = _transcript(tmp_path / "main.jsonl", "Bash")
    state = _load(tmp_path, "LIVE", 100, transcript_path=main)
    assert determine_status(state) == SessionStatus.ACTIVE


def test_live_idle_with_nothing_pending_reads_idle(tmp_path):
    main = _transcript(tmp_path / "main.jsonl", "Bash", answered=("t0",))
    state = _load(tmp_path, "LIVE", 100, transcript_path=main)
    assert determine_status(state) == SessionStatus.IDLE


def test_live_idle_with_missing_transcript_reads_idle(tmp_path):
    state = _load(tmp_path, "LIVE", 100, transcript_path=str(tmp_path / "gone.jsonl"))
    assert determine_status(state) == SessionStatus.IDLE


def test_live_recent_with_tool_call_still_running_reads_active(tmp_path):
    main = _transcript(tmp_path / "main.jsonl", "Bash")
    state = _load(tmp_path, "LIVE", 5, transcript_path=main)
    assert determine_status(state) == SessionStatus.ACTIVE


def test_live_recent_with_nothing_pending_reads_active(tmp_path):
    main = _transcript(tmp_path / "main.jsonl", "Bash", answered=("t0",))
    state = _load(tmp_path, "LIVE", 5, transcript_path=main)
    assert determine_status(state) == SessionStatus.ACTIVE


@pytest.mark.parametrize("tool", ["AskUserQuestion", "ExitPlanMode"])
@pytest.mark.parametrize("idle", [5, 100])
def test_live_with_user_input_tool_pending_reads_waiting(tmp_path, tool, idle):
    main = _transcript(tmp_path / "main.jsonl", tool)
    state = _load(tmp_path, "LIVE", idle, transcript_path=main)
    assert determine_status(state) == SessionStatus.WAITING_INPUT


def test_live_with_user_input_tool_among_parallel_calls_reads_waiting(tmp_path):
    main = _transcript(tmp_path / "main.jsonl", "Bash", "AskUserQuestion")
    state = _load(tmp_path, "LIVE", 100, transcript_path=main)
    assert determine_status(state) == SessionStatus.WAITING_INPUT


def test_live_with_answered_user_input_tool_is_not_waiting(tmp_path):
    main = _transcript(tmp_path / "main.jsonl", "AskUserQuestion", answered=("t0",))
    assert determine_status(_load(tmp_path, "LIVE", 5, transcript_path=main)) == (
        SessionStatus.ACTIVE
    )
    assert determine_status(_load(tmp_path, "LIVE", 100, transcript_path=main)) == (
        SessionStatus.IDLE
    )


def test_live_idle_with_running_subagent_tool_call_reads_active(tmp_path):
    main = _transcript(tmp_path / "main.jsonl", "Task", answered=("t0",))
    _subagent_transcript(main, "a1", "Bash")
    state = _load(tmp_path, "LIVE", 100, transcript_path=main, subagents=_running())
    assert determine_status(state) == SessionStatus.ACTIVE


def test_live_leaked_running_subagent_past_grace_reads_idle(tmp_path):
    main = _transcript(tmp_path / "main.jsonl", "Task", answered=("t0",))
    _subagent_transcript(main, "a1", "Bash")
    state = _load(tmp_path, "LIVE", 700, transcript_path=main, subagents=_running())
    assert determine_status(state) == SessionStatus.IDLE


def test_live_subagent_tool_call_boundary_is_the_background_grace(tmp_path):
    grace = live_sessions.BACKGROUND_WORK_GRACE
    main = _transcript(tmp_path / "main.jsonl", "Task", answered=("t0",))
    _subagent_transcript(main, "a1", "Bash")
    for idle, expected in (
        (grace - 5, SessionStatus.ACTIVE),
        (grace + 5, SessionStatus.IDLE),
    ):
        state = _load(tmp_path, "LIVE", idle, transcript_path=main, subagents=_running())
        assert determine_status(state) == expected


def test_live_main_tool_call_pending_for_hours_still_reads_active(tmp_path):
    main = _transcript(tmp_path / "main.jsonl", "Bash")
    state = _load(tmp_path, "LIVE", 7000, transcript_path=main)
    assert determine_status(state) == SessionStatus.ACTIVE


def test_live_idle_with_running_subagent_recorded_transcript_pending_reads_active(tmp_path):
    main = _transcript(tmp_path / "main.jsonl", "Task", answered=("t0",))
    elsewhere = _transcript(tmp_path / "elsewhere" / "agent-a1.jsonl", "Bash")
    running = {"a1": _subagent("a1", "running", transcript_path=elsewhere)}
    state = _load(tmp_path, "LIVE", 100, transcript_path=main, subagents=running)
    assert determine_status(state) == SessionStatus.ACTIVE


def test_live_recorded_subagent_transcript_wins_over_the_derived_one(tmp_path):
    main = _transcript(tmp_path / "main.jsonl", "Task", answered=("t0",))
    _subagent_transcript(main, "a1", "Bash")
    elsewhere = _transcript(tmp_path / "elsewhere" / "agent-a1.jsonl", "Bash", answered=("t0",))
    running = {"a1": _subagent("a1", "running", transcript_path=elsewhere)}
    state = _load(tmp_path, "LIVE", 100, transcript_path=main, subagents=running)
    assert determine_status(state) == SessionStatus.IDLE


def test_live_idle_with_completed_subagent_tool_call_reads_idle(tmp_path):
    main = _transcript(tmp_path / "main.jsonl", "Task", answered=("t0",))
    _subagent_transcript(main, "a1", "Bash")
    done = {"a1": _subagent("a1", "completed", completed_at=_iso_ago(50))}
    state = _load(tmp_path, "LIVE", 100, transcript_path=main, subagents=done)
    assert determine_status(state) == SessionStatus.IDLE


def test_live_idle_with_running_subagent_but_nothing_pending_reads_idle(tmp_path):
    main = _transcript(tmp_path / "main.jsonl", "Task", answered=("t0",))
    _subagent_transcript(main, "a1", "Bash")
    _transcript(live_transcript.subagent_transcript_path(main, "a1"), "Bash", answered=("t0",))
    state = _load(tmp_path, "LIVE", 100, transcript_path=main, subagents=_running())
    assert determine_status(state) == SessionStatus.IDLE


def test_stopped_awaiting_background_idle_with_subagent_tool_call_reads_active(tmp_path):
    main = _transcript(tmp_path / "main.jsonl", "Task", answered=("t0",))
    _subagent_transcript(main, "a1", "Bash")
    state = _load(
        tmp_path,
        "STOPPED",
        100,
        transcript_path=main,
        subagents=_running(),
        awaiting_background=True,
    )
    assert determine_status(state) == SessionStatus.ACTIVE


def test_stopped_awaiting_background_idle_without_subagent_tool_call_reads_idle(tmp_path):
    main = _transcript(tmp_path / "main.jsonl", "Task", answered=("t0",))
    state = _load(
        tmp_path,
        "STOPPED",
        100,
        transcript_path=main,
        subagents=_running(),
        awaiting_background=True,
    )
    assert determine_status(state) == SessionStatus.IDLE


def test_stopped_awaiting_background_past_grace_stays_stale_despite_pending_tool(tmp_path):
    main = _transcript(tmp_path / "main.jsonl", "Task", answered=("t0",))
    _subagent_transcript(main, "a1", "Bash")
    state = _load(
        tmp_path,
        "STOPPED",
        700,
        transcript_path=main,
        subagents=_running(),
        awaiting_background=True,
    )
    assert determine_status(state) == SessionStatus.STALE


def test_stopped_awaiting_background_only_consults_subagent_transcripts(tmp_path, monkeypatch):
    main = _transcript(tmp_path / "main.jsonl", "Bash")
    seen: list = []

    def spy(path):
        seen.append(path)
        return []

    monkeypatch.setattr(live_sessions, "pending_tool_names", spy)
    state = _load(
        tmp_path,
        "STOPPED",
        100,
        transcript_path=main,
        subagents=_running(),
        awaiting_background=True,
    )
    assert determine_status(state) == SessionStatus.IDLE
    assert seen == [live_transcript.subagent_transcript_path(main, "a1")]


@pytest.mark.parametrize(
    ("state", "idle", "expected"),
    [
        ("STOPPED", 100, SessionStatus.STALE),
        ("STOPPED", 10, SessionStatus.STOPPED),
        ("STALE", 100, SessionStatus.STALE),
        ("WAITING", 100, SessionStatus.WAITING_INPUT),
        ("INTERRUPTED", 100, SessionStatus.INTERRUPTED),
        ("ENDED", 100, SessionStatus.ENDED),
    ],
)
def test_pending_main_tool_call_does_not_change_other_states(tmp_path, state, idle, expected):
    main = _transcript(tmp_path / "main.jsonl", "Bash")
    loaded = _load(tmp_path, state, idle, transcript_path=main)
    assert determine_status(loaded) == expected


def test_summary_of_live_idle_session_with_tool_call_running_is_active(tmp_path):
    main = _transcript(tmp_path / "main.jsonl", "Bash")
    summary = state_to_summary(_load(tmp_path, "LIVE", 100, transcript_path=main))
    assert summary.state == "LIVE"
    assert summary.status == "active"
    assert summary.idle_seconds > IDLE_THRESHOLD


def test_summary_of_live_session_waiting_on_a_dialog_is_waiting(tmp_path):
    main = _transcript(tmp_path / "main.jsonl", "AskUserQuestion")
    summary = state_to_summary(_load(tmp_path, "LIVE", 100, transcript_path=main))
    assert summary.status == "waiting"


@pytest.mark.parametrize(
    "url", ["/live-sessions/active", "/live-sessions/project/-home-alice-project"]
)
def test_list_endpoints_compute_status_off_the_event_loop(client, monkeypatch, url):
    _write_session(client.live_dir, "busy", "LIVE", 100)
    real = live_sessions.determine_status
    on_loop: list[bool] = []

    def spy(state):
        try:
            asyncio.get_running_loop()
            on_loop.append(True)
        except RuntimeError:
            on_loop.append(False)
        return real(state)

    monkeypatch.setattr(live_sessions, "determine_status", spy)
    resp = client.get(url)
    assert resp.status_code == 200, resp.text
    assert len(resp.json()) == 1
    assert on_loop
    assert not any(on_loop)
