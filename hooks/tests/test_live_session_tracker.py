"""Tests for hooks/live_session_tracker.py terminal capture and state logic.

Direct-import unit tests (unlike the subprocess-driven ticket detector
tests): the interesting logic here is pure functions plus locked file
writes, and LIVE_SESSIONS_DIR is a module global we can point at tmp.
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

_hooks_dir = Path(__file__).resolve().parent.parent
if str(_hooks_dir) not in sys.path:
    sys.path.insert(0, str(_hooks_dir))

import live_session_tracker as tracker


class _FakeCompleted:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


@pytest.fixture
def live_dir(tmp_path, monkeypatch) -> Path:
    """Redirect state files (and the error log) to a tmp dir."""
    d = tmp_path / "live-sessions"
    monkeypatch.setattr(tracker, "LIVE_SESSIONS_DIR", d)
    monkeypatch.setattr(tracker, "ERROR_LOG", d / ".errors.log")
    return d


def _read_state(live_dir: Path, session_id: str) -> dict:
    return json.loads((live_dir / f"{session_id}.json").read_text())


# ---------------------------------------------------------------------------
# resolve_terminal
# ---------------------------------------------------------------------------


def test_resolve_terminal_captures_identity(monkeypatch):
    env = {
        "TERM_PROGRAM": "Apple_Terminal",
        "TERM_SESSION_ID": "UUID-1",
        "ITERM_SESSION_ID": "w0t2p0:UUID-2",
        "__CFBundleIdentifier": "com.apple.Terminal",
    }
    monkeypatch.setattr(tracker.os, "environ", env)
    monkeypatch.setattr(tracker.os, "getppid", lambda: 4242)
    monkeypatch.setattr(
        tracker.subprocess, "run", lambda *a, **k: _FakeCompleted(stdout="ttys004\n")
    )

    t = tracker.resolve_terminal()
    assert t["term_program"] == "Apple_Terminal"
    assert t["term_session_id"] == "UUID-1"
    assert t["iterm_session_id"] == "w0t2p0:UUID-2"
    assert t["bundle_id"] == "com.apple.Terminal"
    assert t["pid"] == 4242
    assert t["tty"] == "/dev/ttys004"
    assert t["tmux"] is False


def test_resolve_terminal_headless_stores_nones(monkeypatch):
    monkeypatch.setattr(tracker.os, "environ", {})
    monkeypatch.setattr(tracker.os, "getppid", lambda: 4242)
    monkeypatch.setattr(
        tracker.subprocess, "run", lambda *a, **k: _FakeCompleted(stdout="??\n")
    )

    t = tracker.resolve_terminal()
    assert t["term_program"] is None
    assert t["bundle_id"] is None
    assert t["tty"] is None  # "??" means no controlling tty
    assert "tty" in t  # key presence marks current-format capture


def test_tty_of_pid_survives_ps_failure(monkeypatch):
    def boom(*a, **k):
        raise OSError("ps unavailable")

    monkeypatch.setattr(tracker.subprocess, "run", boom)
    assert tracker._tty_of_pid(4242) is None
    assert tracker._tty_of_pid(None) is None


# ---------------------------------------------------------------------------
# terminal backfill / upgrade
# ---------------------------------------------------------------------------


def test_terminal_for_keeps_current_format(monkeypatch):
    def boom():
        raise AssertionError("must not re-resolve a current-format capture")

    monkeypatch.setattr(tracker, "resolve_terminal", boom)
    current = {"term_program": "Apple_Terminal", "pid": 1, "tty": None}
    assert tracker._terminal_for(current) is current


def test_terminal_for_upgrades_legacy_and_missing(monkeypatch):
    fresh = {"term_program": "X", "pid": 2, "tty": "/dev/ttys009"}
    monkeypatch.setattr(tracker, "resolve_terminal", lambda: fresh)
    legacy = {"term_program": "Apple_Terminal", "pid": 1}  # predates tty capture
    assert tracker._terminal_for(legacy) is fresh
    assert tracker._terminal_for(None) is fresh


def test_write_state_upgrades_legacy_terminal_once(live_dir, monkeypatch):
    fresh = {"term_program": "Apple_Terminal", "pid": 7, "tty": "/dev/ttys001"}
    monkeypatch.setattr(tracker, "resolve_terminal", lambda: fresh)

    tracker.write_state("s1", "LIVE", {}, terminal={"term_program": "Apple_Terminal", "pid": 7})
    tracker.write_state("s1", "LIVE", {})  # legacy dict on disk → upgraded
    assert _read_state(live_dir, "s1")["terminal"] == fresh


# ---------------------------------------------------------------------------
# Stop semantics
# ---------------------------------------------------------------------------


def test_stop_without_flag_marks_stopped(live_dir, monkeypatch):
    monkeypatch.setattr(tracker, "resolve_terminal", lambda: {"tty": None})
    tracker._handle_event({"hook_event_name": "Stop", "session_id": "s2"})
    assert _read_state(live_dir, "s2")["state"] == "STOPPED"


def test_stop_with_active_stop_hook_is_ignored(live_dir, monkeypatch):
    monkeypatch.setattr(tracker, "resolve_terminal", lambda: {"tty": None})
    tracker._handle_event(
        {"hook_event_name": "Stop", "session_id": "s3", "stop_hook_active": True}
    )
    assert not (live_dir / "s3.json").exists()


# ---------------------------------------------------------------------------
# idle_prompt vs WAITING (locked, no TOCTOU)
# ---------------------------------------------------------------------------


def _notification(session_id: str, notification_type: str) -> dict:
    return {
        "hook_event_name": "Notification",
        "session_id": session_id,
        "notification_type": notification_type,
        "message": "msg",
    }


def test_idle_prompt_does_not_demote_waiting(live_dir, monkeypatch):
    monkeypatch.setattr(tracker, "resolve_terminal", lambda: {"tty": None})
    tracker._handle_event(_notification("s4", "permission_prompt"))
    before = _read_state(live_dir, "s4")
    assert before["state"] == "WAITING"

    tracker._handle_event(_notification("s4", "idle_prompt"))
    after = _read_state(live_dir, "s4")
    assert after["state"] == "WAITING"
    assert after["updated_at"] == before["updated_at"]  # true no-op skip


def test_idle_prompt_marks_live_session_stale(live_dir, monkeypatch):
    monkeypatch.setattr(tracker, "resolve_terminal", lambda: {"tty": None})
    tracker._handle_event(
        {"hook_event_name": "UserPromptSubmit", "session_id": "s5", "prompt": "hi"}
    )
    tracker._handle_event(_notification("s5", "idle_prompt"))
    assert _read_state(live_dir, "s5")["state"] == "STALE"


# ---------------------------------------------------------------------------
# StopFailure (API error / usage limit)
# ---------------------------------------------------------------------------


def _event(name: str, session_id: str, **extra) -> dict:
    return {"hook_event_name": name, "session_id": session_id, **extra}


def _stop_failure(session_id: str, error: str = "rate_limit", **extra) -> dict:
    return _event("StopFailure", session_id, error=error, **extra)


@pytest.fixture
def no_terminal(monkeypatch):
    monkeypatch.setattr(tracker, "resolve_terminal", lambda: {"tty": None})


def test_stop_failure_interrupts_until_next_prompt(live_dir, no_terminal):
    tracker._handle_event(_event("UserPromptSubmit", "s-int-1", prompt="hi"))
    tracker._handle_event(
        _stop_failure(
            "s-int-1",
            error_details="429 Too Many Requests",
            last_assistant_message="You've hit your limit",
        )
    )
    state = _read_state(live_dir, "s-int-1")
    assert state["state"] == "INTERRUPTED"
    err = state["stop_error"]
    assert err["kind"] == "limit"
    assert err["code"] == "rate_limit"
    assert err["details"] == "429 Too Many Requests"
    assert err["message"] == "You've hit your limit"

    tracker._handle_event(_event("UserPromptSubmit", "s-int-1", prompt="go on"))
    state = _read_state(live_dir, "s-int-1")
    assert state["state"] == "LIVE"
    assert state["stop_error"] is None


def test_stop_failure_survives_idle_prompt_and_post_tool_use(live_dir, no_terminal):
    tracker._handle_event(_stop_failure("s-int-2"))
    before = _read_state(live_dir, "s-int-2")

    tracker._handle_event(_notification("s-int-2", "idle_prompt"))
    tracker._handle_event(_event("PostToolUse", "s-int-2", tool_name="Bash"))
    after = _read_state(live_dir, "s-int-2")
    assert after["state"] == "INTERRUPTED"
    assert after["stop_error"] == before["stop_error"]


def test_session_end_keeps_stop_error(live_dir, no_terminal):
    tracker._handle_event(_stop_failure("s-int-3", error="server_error"))
    tracker._handle_event(_event("SessionEnd", "s-int-3", reason="other"))
    state = _read_state(live_dir, "s-int-3")
    assert state["state"] == "ENDED"
    assert state["stop_error"]["kind"] == "api_error"
    assert state["stop_error"]["code"] == "server_error"


def test_stop_failure_without_optional_fields(live_dir, no_terminal):
    tracker._handle_event(_stop_failure("s-int-4", error="overloaded"))
    err = _read_state(live_dir, "s-int-4")["stop_error"]
    assert err["kind"] == "api_error"
    assert err["details"] is None
    assert err["message"] is None
    assert tracker._parse_iso(err["at"]) is not None


def test_stop_failure_non_string_fields_are_stored_as_text(live_dir, no_terminal):
    # The API types these as str; a dict here would hide the session from the live view.
    tracker._handle_event(
        _stop_failure(
            "s-int-6",
            error={"type": "rate_limit"},
            error_details={"status": 429},
            last_assistant_message=["limit"],
        )
    )
    err = _read_state(live_dir, "s-int-6")["stop_error"]
    assert all(isinstance(err[k], str) for k in ("code", "details", "message"))


def test_subagent_stop_failure_marks_only_that_subagent(live_dir, no_terminal):
    tracker._handle_event(_event("UserPromptSubmit", "s-int-5", prompt="hi"))
    tracker._handle_event(
        _event("SubagentStart", "s-int-5", agent_id="agent-x1", agent_type="Explore")
    )
    tracker._handle_event(
        _event("SubagentStart", "s-int-5", agent_id="agent-x2", agent_type="Explore")
    )
    tracker._handle_event(_stop_failure("s-int-5", agent_id="agent-x1"))

    state = _read_state(live_dir, "s-int-5")
    assert state["state"] == "LIVE"
    x1 = state["subagents"]["agent-x1"]
    assert x1["status"] == "error"
    assert x1["stop_error"]["kind"] == "limit"
    assert x1["completed_at"] is not None
    assert isinstance(x1["duration_ms"], int) and x1["duration_ms"] >= 0
    assert state["subagents"]["agent-x2"]["status"] == "running"

    tracker._handle_event(
        _event(
            "SubagentStop",
            "s-int-5",
            agent_id="agent-x1",
            agent_transcript_path="/home/alice/t/agent-x1.jsonl",
        )
    )
    x1 = _read_state(live_dir, "s-int-5")["subagents"]["agent-x1"]
    assert x1["status"] == "error"
    assert x1["transcript_path"] == "/home/alice/t/agent-x1.jsonl"


# ---------------------------------------------------------------------------
# SessionStart(source="compact") keeps the session's state
# ---------------------------------------------------------------------------


def _session_start(session_id: str, source: str = "startup", **extra) -> dict:
    return _event("SessionStart", session_id, source=source, model="claude-test", **extra)


def test_compact_session_start_keeps_live_state(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-cmp-1"))
    tracker._handle_event(_event("UserPromptSubmit", "s-cmp-1", prompt="hi"))
    tracker._handle_event(_session_start("s-cmp-1", source="compact"))
    state = _read_state(live_dir, "s-cmp-1")
    assert state["state"] == "LIVE"
    assert state["source"] == "compact"
    assert state["last_hook"] == "SessionStart"


def test_compact_session_start_keeps_stopped_state(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-cmp-2"))
    tracker._handle_event(_event("UserPromptSubmit", "s-cmp-2", prompt="hi"))
    tracker._handle_event(_event("Stop", "s-cmp-2"))
    tracker._handle_event(_session_start("s-cmp-2", source="compact"))
    assert _read_state(live_dir, "s-cmp-2")["state"] == "STOPPED"


def test_compact_session_start_keeps_waiting_and_pending_message(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-cmp-3"))
    tracker._handle_event(
        _event(
            "Notification",
            "s-cmp-3",
            notification_type="permission_prompt",
            message="Allow Bash?",
        )
    )
    tracker._handle_event(_session_start("s-cmp-3", source="compact"))
    state = _read_state(live_dir, "s-cmp-3")
    assert state["state"] == "WAITING"
    assert state["pending_permission_message"] == "Allow Bash?"


def test_compact_session_start_keeps_interrupted_and_stop_error(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-cmp-4"))
    tracker._handle_event(_stop_failure("s-cmp-4"))
    before = _read_state(live_dir, "s-cmp-4")["stop_error"]
    tracker._handle_event(_session_start("s-cmp-4", source="compact"))
    state = _read_state(live_dir, "s-cmp-4")
    assert state["state"] == "INTERRUPTED"
    assert state["stop_error"] == before


def test_compact_session_start_without_state_file_is_stopped(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-cmp-5", source="compact"))
    assert _read_state(live_dir, "s-cmp-5")["state"] == "STOPPED"


def test_compact_session_start_after_session_end_is_stopped(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-cmp-6"))
    tracker._handle_event(_event("SessionEnd", "s-cmp-6", reason="other"))
    tracker._handle_event(_session_start("s-cmp-6", source="compact"))
    assert _read_state(live_dir, "s-cmp-6")["state"] == "STOPPED"


def test_resume_session_start_after_stop_is_starting(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-cmp-7"))
    tracker._handle_event(_event("Stop", "s-cmp-7"))
    tracker._handle_event(_session_start("s-cmp-7", source="resume"))
    assert _read_state(live_dir, "s-cmp-7")["state"] == "STARTING"


def test_compact_session_start_preserves_started_at_and_subagents(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-cmp-8"))
    tracker._handle_event(_event("UserPromptSubmit", "s-cmp-8", prompt="hi"))
    tracker._handle_event(
        _event("SubagentStart", "s-cmp-8", agent_id="a1", agent_type="Explore")
    )
    before = _read_state(live_dir, "s-cmp-8")
    tracker._handle_event(_session_start("s-cmp-8", source="compact"))
    after = _read_state(live_dir, "s-cmp-8")
    assert after["started_at"] == before["started_at"]
    assert after["subagents"] == before["subagents"]
    assert after["updated_at"] != before["updated_at"]


# ---------------------------------------------------------------------------
# Stop reconciles running subagents against background_tasks
# ---------------------------------------------------------------------------


def _bg_task(agent_id: str, **over) -> dict:
    task = {
        "id": agent_id,
        "type": "subagent",
        "status": "running",
        "description": "Read note.txt contents",
        "agent_type": "Explore",
    }
    return {**task, **over}


def _two_running_subagents(session_id: str) -> None:
    tracker._handle_event(_session_start(session_id))
    tracker._handle_event(_event("UserPromptSubmit", session_id, prompt="hi"))
    for agent_id in ("agent-A", "agent-B"):
        tracker._handle_event(
            _event("SubagentStart", session_id, agent_id=agent_id, agent_type="Explore")
        )


def test_stop_interrupts_subagents_missing_from_background_tasks(live_dir, no_terminal):
    _two_running_subagents("s-bg-1")
    tracker._handle_event(
        _event("Stop", "s-bg-1", stop_hook_active=False, background_tasks=[_bg_task("agent-A")])
    )
    state = _read_state(live_dir, "s-bg-1")
    assert state["state"] == "STOPPED"
    assert state["subagents"]["agent-A"]["status"] == "running"
    b = state["subagents"]["agent-B"]
    assert b["status"] == "interrupted"
    assert b["completed_at"] is not None
    assert isinstance(b["duration_ms"], int) and b["duration_ms"] >= 0


def test_stop_without_background_tasks_key_leaves_subagents_running(live_dir, no_terminal):
    _two_running_subagents("s-bg-2")
    tracker._handle_event(_event("Stop", "s-bg-2"))
    state = _read_state(live_dir, "s-bg-2")
    assert state["state"] == "STOPPED"
    assert {r["status"] for r in state["subagents"].values()} == {"running"}


def test_stop_with_empty_background_tasks_interrupts_all(live_dir, no_terminal):
    _two_running_subagents("s-bg-3")
    tracker._handle_event(_event("Stop", "s-bg-3", background_tasks=[]))
    subagents = _read_state(live_dir, "s-bg-3")["subagents"]
    assert {r["status"] for r in subagents.values()} == {"interrupted"}


def test_stop_background_task_of_other_type_does_not_keep_subagent_running(
    live_dir, no_terminal
):
    _two_running_subagents("s-bg-4")
    tracker._handle_event(
        _event(
            "Stop",
            "s-bg-4",
            background_tasks=[_bg_task("agent-A", type="shell"), _bg_task("agent-B")],
        )
    )
    subagents = _read_state(live_dir, "s-bg-4")["subagents"]
    assert subagents["agent-A"]["status"] == "interrupted"
    assert subagents["agent-B"]["status"] == "running"


def test_stop_background_task_not_running_does_not_keep_subagent_running(
    live_dir, no_terminal
):
    _two_running_subagents("s-bg-5")
    tracker._handle_event(
        _event(
            "Stop",
            "s-bg-5",
            background_tasks=[_bg_task("agent-A", status="completed"), _bg_task("agent-B")],
        )
    )
    subagents = _read_state(live_dir, "s-bg-5")["subagents"]
    assert subagents["agent-A"]["status"] == "interrupted"
    assert subagents["agent-B"]["status"] == "running"


def test_subagent_stop_after_interrupt_completes_record(live_dir, no_terminal):
    _two_running_subagents("s-bg-6")
    tracker._handle_event(
        _event("Stop", "s-bg-6", background_tasks=[_bg_task("agent-A")])
    )
    assert _read_state(live_dir, "s-bg-6")["subagents"]["agent-B"]["status"] == "interrupted"

    tracker._handle_event(
        _event(
            "SubagentStop",
            "s-bg-6",
            agent_id="agent-B",
            agent_type="Explore",
            agent_transcript_path="/home/alice/t/agent-B.jsonl",
        )
    )
    b = _read_state(live_dir, "s-bg-6")["subagents"]["agent-B"]
    assert b["status"] == "completed"
    assert b["transcript_path"] == "/home/alice/t/agent-B.jsonl"


def test_stop_hook_active_does_not_reconcile_subagents(live_dir, no_terminal):
    _two_running_subagents("s-bg-7")
    before = _read_state(live_dir, "s-bg-7")
    tracker._handle_event(
        _event("Stop", "s-bg-7", stop_hook_active=True, background_tasks=[])
    )
    assert _read_state(live_dir, "s-bg-7") == before


def test_stop_reconcile_leaves_completed_and_error_records_alone(live_dir, no_terminal):
    _two_running_subagents("s-bg-8")
    tracker._handle_event(_event("SubagentStop", "s-bg-8", agent_id="agent-A", agent_type="Explore"))
    tracker._handle_event(_stop_failure("s-bg-8", agent_id="agent-B"))
    before = _read_state(live_dir, "s-bg-8")["subagents"]
    tracker._handle_event(_event("Stop", "s-bg-8", background_tasks=[]))
    assert _read_state(live_dir, "s-bg-8")["subagents"] == before


def test_stop_interrupt_without_started_at_has_null_duration(live_dir, no_terminal):
    _two_running_subagents("s-bg-9")
    path = live_dir / "s-bg-9.json"
    data = json.loads(path.read_text())
    data["subagents"]["agent-A"]["started_at"] = None
    data["subagents"]["agent-B"]["started_at"] = "not-a-date"
    path.write_text(json.dumps(data))

    tracker._handle_event(_event("Stop", "s-bg-9", background_tasks=[]))
    for record in _read_state(live_dir, "s-bg-9")["subagents"].values():
        assert record["status"] == "interrupted"
        assert record["completed_at"] is not None
        assert record["duration_ms"] is None


@pytest.mark.parametrize("bad", [None, "oops", {"id": "agent-A"}, 7])
def test_stop_with_non_list_background_tasks_changes_nothing(live_dir, no_terminal, bad):
    _two_running_subagents("s-bg-10")
    tracker._handle_event(_event("Stop", "s-bg-10", background_tasks=bad))
    state = _read_state(live_dir, "s-bg-10")
    assert state["state"] == "STOPPED"
    assert {r["status"] for r in state["subagents"].values()} == {"running"}


def test_stop_tolerates_junk_background_task_entries(live_dir, no_terminal):
    _two_running_subagents("s-bg-11")
    junk = ["x", None, 3, {}, {"type": "subagent"}, {"id": ["a"], "type": "subagent"}]
    tracker._handle_event(
        _event("Stop", "s-bg-11", background_tasks=[*junk, _bg_task("agent-A")])
    )
    subagents = _read_state(live_dir, "s-bg-11")["subagents"]
    assert subagents["agent-A"]["status"] == "running"
    assert subagents["agent-B"]["status"] == "interrupted"


# ---------------------------------------------------------------------------
# Internal agents (compaction) leave no phantom subagent records
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("extra", [{"agent_type": ""}, {}])
def test_subagent_stop_for_unseen_untyped_agent_is_ignored(live_dir, no_terminal, extra):
    tracker._handle_event(_session_start("s-ph-1"))
    tracker._handle_event(_event("UserPromptSubmit", "s-ph-1", prompt="hi"))
    before = _read_state(live_dir, "s-ph-1")
    tracker._handle_event(
        _event(
            "SubagentStop",
            "s-ph-1",
            agent_id="compactor",
            agent_transcript_path="/nonexistent/agent-compactor.jsonl",
            **extra,
        )
    )
    after = _read_state(live_dir, "s-ph-1")
    assert after.get("subagents", {}) == {}
    assert after["last_hook"] == before["last_hook"]
    assert after["updated_at"] == before["updated_at"]


def test_subagent_stop_for_unseen_typed_agent_uses_payload_type(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-ph-2"))
    tracker._handle_event(
        _event(
            "SubagentStop",
            "s-ph-2",
            agent_id="late",
            agent_type="Explore",
            agent_transcript_path="/home/alice/t/agent-late.jsonl",
        )
    )
    record = _read_state(live_dir, "s-ph-2")["subagents"]["late"]
    assert record["status"] == "completed"
    assert record["agent_type"] == "Explore"
    assert record["started_at"] is None
    assert record["duration_ms"] is None
    assert record["transcript_path"] == "/home/alice/t/agent-late.jsonl"


def test_subagent_stop_keeps_known_agent_type(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-ph-3"))
    tracker._handle_event(
        _event("SubagentStart", "s-ph-3", agent_id="a1", agent_type="Explore")
    )
    tracker._handle_event(
        _event("SubagentStop", "s-ph-3", agent_id="a1", agent_type="")
    )
    record = _read_state(live_dir, "s-ph-3")["subagents"]["a1"]
    assert record["status"] == "completed"
    assert record["agent_type"] == "Explore"


def test_subagent_stop_failure_for_unseen_agent_still_creates_record(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-ph-4"))
    tracker._handle_event(_stop_failure("s-ph-4", agent_id="ghost"))
    tracker._handle_event(_stop_failure("s-ph-4", agent_id="typed", agent_type="Plan"))
    subagents = _read_state(live_dir, "s-ph-4")["subagents"]
    assert subagents["ghost"]["status"] == "error"
    assert subagents["ghost"]["agent_type"] == "unknown"
    assert subagents["typed"]["status"] == "error"
    assert subagents["typed"]["agent_type"] == "Plan"


# ---------------------------------------------------------------------------
# end_reason only lives while the session is ENDED
# ---------------------------------------------------------------------------


def test_end_reason_is_cleared_when_session_resumes(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-end-1"))
    tracker._handle_event(_event("SessionEnd", "s-end-1", reason="prompt_input_exit"))
    state = _read_state(live_dir, "s-end-1")
    assert state["state"] == "ENDED"
    assert state["end_reason"] == "prompt_input_exit"

    tracker._handle_event(_session_start("s-end-1", source="resume"))
    state = _read_state(live_dir, "s-end-1")
    assert state["state"] == "STARTING"
    assert state["end_reason"] is None

    tracker._handle_event(_event("UserPromptSubmit", "s-end-1", prompt="back"))
    state = _read_state(live_dir, "s-end-1")
    assert state["state"] == "LIVE"
    assert state["end_reason"] is None


def test_end_reason_set_by_reaper_is_cleared_by_next_hook(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-end-2"))
    path = live_dir / "s-end-2.json"
    data = json.loads(path.read_text())
    data.update(state="ENDED", end_reason="process_died")
    path.write_text(json.dumps(data))

    tracker._handle_event(_event("PostToolUse", "s-end-2", tool_name="Bash"))
    state = _read_state(live_dir, "s-end-2")
    assert state["state"] == "LIVE"
    assert state["end_reason"] is None


def test_session_end_without_reason_keeps_existing_end_reason(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-end-3"))
    path = live_dir / "s-end-3.json"
    data = json.loads(path.read_text())
    data.update(state="ENDED", end_reason="process_died")
    path.write_text(json.dumps(data))

    tracker._handle_event(_event("SessionEnd", "s-end-3"))
    state = _read_state(live_dir, "s-end-3")
    assert state["state"] == "ENDED"
    assert state["end_reason"] == "process_died"


# ---------------------------------------------------------------------------
# MCP elicitation dialogs wait on the user like permission prompts
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("ntype", ["elicitation_dialog", "elicitation_url_dialog"])
def test_elicitation_notification_marks_waiting(live_dir, no_terminal, ntype):
    tracker._handle_event(_session_start("s-el-1"))
    tracker._handle_event(_event("UserPromptSubmit", "s-el-1", prompt="hi"))
    tracker._handle_event(
        _event("Notification", "s-el-1", notification_type=ntype, message="Server wants input")
    )
    state = _read_state(live_dir, "s-el-1")
    assert state["state"] == "WAITING"
    assert state["pending_permission_message"] == "Server wants input"
    assert state["last_notification_message"] == "Server wants input"


def test_other_notification_types_are_ignored(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-el-2"))
    tracker._handle_event(_event("UserPromptSubmit", "s-el-2", prompt="hi"))
    before = _read_state(live_dir, "s-el-2")
    tracker._handle_event(
        _event("Notification", "s-el-2", notification_type="auth_success", message="ok")
    )
    assert _read_state(live_dir, "s-el-2") == before


# ---------------------------------------------------------------------------
# Interrupt (user stopped the turn mid-flight)
# ---------------------------------------------------------------------------


def _interrupt(session_id: str, **extra) -> dict:
    return _event("Interrupt", session_id, source="user", reason="stop", via="client", **extra)


def test_interrupt_marks_stopped_without_touching_source(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-irq-1"))
    tracker._handle_event(_event("UserPromptSubmit", "s-irq-1", prompt="hi"))
    tracker._handle_event(_interrupt("s-irq-1"))
    state = _read_state(live_dir, "s-irq-1")
    assert state["state"] == "STOPPED"
    assert state["last_hook"] == "Interrupt"
    assert state["source"] == "startup"


def test_interrupt_clears_pending_permission_message(live_dir, no_terminal):
    tracker._handle_event(
        _event(
            "Notification",
            "s-irq-2",
            notification_type="permission_prompt",
            message="Allow Bash?",
        )
    )
    assert _read_state(live_dir, "s-irq-2")["state"] == "WAITING"
    tracker._handle_event(_interrupt("s-irq-2"))
    state = _read_state(live_dir, "s-irq-2")
    assert state["state"] == "STOPPED"
    assert state["pending_permission_message"] is None


def test_interrupt_keeps_interrupted_state_and_stop_error(live_dir, no_terminal):
    tracker._handle_event(_stop_failure("s-irq-3"))
    before = _read_state(live_dir, "s-irq-3")
    tracker._handle_event(_interrupt("s-irq-3"))
    after = _read_state(live_dir, "s-irq-3")
    assert after["state"] == "INTERRUPTED"
    assert after["stop_error"] == before["stop_error"]


def test_interrupt_does_not_revive_ended_session(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-irq-4"))
    tracker._handle_event(_event("SessionEnd", "s-irq-4", reason="prompt_input_exit"))
    tracker._handle_event(_interrupt("s-irq-4"))
    state = _read_state(live_dir, "s-irq-4")
    assert state["state"] == "ENDED"
    assert state["end_reason"] == "prompt_input_exit"


def test_interrupt_with_agent_id_is_ignored(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-irq-5"))
    tracker._handle_event(_event("UserPromptSubmit", "s-irq-5", prompt="hi"))
    before = _read_state(live_dir, "s-irq-5")
    tracker._handle_event(_interrupt("s-irq-5", agent_id="a1"))
    assert _read_state(live_dir, "s-irq-5") == before


def test_interrupt_leaves_running_subagents_running(live_dir, no_terminal):
    _two_running_subagents("s-irq-6")
    tracker._handle_event(_interrupt("s-irq-6"))
    state = _read_state(live_dir, "s-irq-6")
    assert state["state"] == "STOPPED"
    assert {r["status"] for r in state["subagents"].values()} == {"running"}


# ---------------------------------------------------------------------------
# terminal.captured_at marks when the terminal was last resolved
# ---------------------------------------------------------------------------


@pytest.fixture
def real_terminal(monkeypatch):
    """Run the real resolve_terminal, minus the ``ps`` subprocess."""
    monkeypatch.setattr(tracker, "_tty_of_pid", lambda pid: None)


def test_resolve_terminal_stamps_captured_at(monkeypatch):
    monkeypatch.setattr(tracker, "_tty_of_pid", lambda pid: None)
    before = datetime.now(timezone.utc)
    captured = tracker._parse_iso(tracker.resolve_terminal()["captured_at"])
    after = datetime.now(timezone.utc)
    assert captured is not None and captured.tzinfo is not None
    assert before <= captured <= after


def test_captured_at_is_kept_by_later_hooks(live_dir, real_terminal):
    tracker._handle_event(_session_start("s-cap-1"))
    first = _read_state(live_dir, "s-cap-1")["terminal"]["captured_at"]
    tracker._handle_event(_event("UserPromptSubmit", "s-cap-1", prompt="hi"))
    tracker._handle_event(_event("PostToolUse", "s-cap-1", tool_name="Bash"))
    assert _read_state(live_dir, "s-cap-1")["terminal"]["captured_at"] == first


@pytest.mark.parametrize("source", ["resume", "compact"])
def test_session_start_replaces_captured_at(live_dir, real_terminal, source):
    tracker._handle_event(_session_start("s-cap-2"))
    path = live_dir / "s-cap-2.json"
    data = json.loads(path.read_text())
    old = "2000-01-01T00:00:00+00:00"
    data["terminal"]["captured_at"] = old
    path.write_text(json.dumps(data))

    tracker._handle_event(_session_start("s-cap-2", source=source))
    new = _read_state(live_dir, "s-cap-2")["terminal"]["captured_at"]
    assert tracker._parse_iso(new) > tracker._parse_iso(old)


def test_legacy_terminal_upgrade_stamps_captured_at(live_dir, real_terminal):
    tracker.write_state("s-cap-3", "LIVE", {}, terminal={"term_program": "X", "pid": 7})
    tracker.write_state("s-cap-3", "LIVE", {})
    terminal = _read_state(live_dir, "s-cap-3")["terminal"]
    assert tracker._parse_iso(terminal["captured_at"]) is not None


# ---------------------------------------------------------------------------
# SubagentStart racing behind its own SubagentStop
# ---------------------------------------------------------------------------


def test_subagent_start_after_unseen_stop_keeps_completed_record(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-race-1"))
    tracker._handle_event(
        _event(
            "SubagentStop",
            "s-race-1",
            agent_id="a1",
            agent_type="Explore",
            agent_transcript_path="/home/alice/t/agent-a1.jsonl",
        )
    )
    before = _read_state(live_dir, "s-race-1")["subagents"]["a1"]
    tracker._handle_event(
        _event("SubagentStart", "s-race-1", agent_id="a1", agent_type="General")
    )
    record = _read_state(live_dir, "s-race-1")["subagents"]["a1"]
    assert record["status"] == "completed"
    assert record["completed_at"] == before["completed_at"]
    assert record["transcript_path"] == "/home/alice/t/agent-a1.jsonl"
    assert record["agent_type"] == "Explore"
    assert tracker._parse_iso(record["started_at"]) is not None
    assert record["duration_ms"] is None


def test_subagent_start_after_unseen_error_keeps_error_and_fills_type(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-race-2"))
    tracker._handle_event(_stop_failure("s-race-2", agent_id="a1"))
    assert _read_state(live_dir, "s-race-2")["subagents"]["a1"]["agent_type"] == "unknown"

    tracker._handle_event(
        _event("SubagentStart", "s-race-2", agent_id="a1", agent_type="Explore")
    )
    record = _read_state(live_dir, "s-race-2")["subagents"]["a1"]
    assert record["status"] == "error"
    assert record["stop_error"]["kind"] == "limit"
    assert record["agent_type"] == "Explore"
    assert tracker._parse_iso(record["started_at"]) is not None


def test_subagent_start_after_finished_run_resumes_it(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-race-3"))
    tracker._handle_event(
        _event("SubagentStart", "s-race-3", agent_id="a1", agent_type="Explore")
    )
    tracker._handle_event(_event("SubagentStop", "s-race-3", agent_id="a1", agent_type="Explore"))
    assert _read_state(live_dir, "s-race-3")["subagents"]["a1"]["status"] == "completed"

    tracker._handle_event(
        _event("SubagentStart", "s-race-3", agent_id="a1", agent_type="Explore")
    )
    record = _read_state(live_dir, "s-race-3")["subagents"]["a1"]
    assert record["status"] == "running"
    assert record["completed_at"] is None
    assert record["duration_ms"] is None


# ---------------------------------------------------------------------------
# awaiting_background: a Stop that left background subagents running
# ---------------------------------------------------------------------------


def test_stop_listing_running_subagent_sets_awaiting_background(live_dir, no_terminal):
    _two_running_subagents("s-awb-1")
    tracker._handle_event(
        _event("Stop", "s-awb-1", background_tasks=[_bg_task("agent-A")])
    )
    assert _read_state(live_dir, "s-awb-1")["awaiting_background"] is True


def test_stop_with_empty_background_tasks_clears_awaiting_background(live_dir, no_terminal):
    _two_running_subagents("s-awb-2")
    tracker._handle_event(
        _event("Stop", "s-awb-2", background_tasks=[_bg_task("agent-A")])
    )
    tracker._handle_event(_event("Stop", "s-awb-2", background_tasks=[]))
    assert _read_state(live_dir, "s-awb-2")["awaiting_background"] is False


def test_stop_without_background_tasks_key_clears_awaiting_background(live_dir, no_terminal):
    _two_running_subagents("s-awb-3")
    tracker._handle_event(
        _event("Stop", "s-awb-3", background_tasks=[_bg_task("agent-A")])
    )
    tracker._handle_event(_event("Stop", "s-awb-3"))
    assert _read_state(live_dir, "s-awb-3")["awaiting_background"] is False


def test_awaiting_background_survives_subagent_hooks_and_compact(live_dir, no_terminal):
    _two_running_subagents("s-awb-4")
    tracker._handle_event(
        _event("Stop", "s-awb-4", background_tasks=[_bg_task("agent-A")])
    )
    tracker._handle_event(_event("SubagentStop", "s-awb-4", agent_id="agent-B", agent_type="Explore"))
    tracker._handle_event(_event("SubagentStart", "s-awb-4", agent_id="agent-C", agent_type="Plan"))
    assert _read_state(live_dir, "s-awb-4")["awaiting_background"] is True

    tracker._handle_event(_session_start("s-awb-4", source="compact"))
    state = _read_state(live_dir, "s-awb-4")
    assert state["state"] == "STOPPED"
    assert state["awaiting_background"] is True


def test_compact_without_prior_state_is_not_awaiting_background(live_dir, no_terminal):
    tracker._handle_event(_session_start("s-awb-5", source="compact"))
    assert _read_state(live_dir, "s-awb-5")["awaiting_background"] is False


@pytest.mark.parametrize(
    "reset",
    [
        _event("UserPromptSubmit", "s-awb-6", prompt="next"),
        _event("PostToolUse", "s-awb-6", tool_name="Bash"),
        _event("Notification", "s-awb-6", notification_type="permission_prompt", message="m"),
        _event("StopFailure", "s-awb-6", error="rate_limit"),
        _event("SessionStart", "s-awb-6", source="startup"),
        _event("SessionEnd", "s-awb-6", reason="other"),
        _interrupt("s-awb-6"),
    ],
    ids=lambda e: e["hook_event_name"],
)
def test_other_writes_reset_awaiting_background(live_dir, no_terminal, reset):
    _two_running_subagents("s-awb-6")
    tracker._handle_event(
        _event("Stop", "s-awb-6", background_tasks=[_bg_task("agent-A")])
    )
    assert _read_state(live_dir, "s-awb-6")["awaiting_background"] is True
    tracker._handle_event(reset)
    assert _read_state(live_dir, "s-awb-6")["awaiting_background"] is False


# ---------------------------------------------------------------------------
# UTF-8 input and git output (Windows locale is cp1252)
# ---------------------------------------------------------------------------


def _cp1252_stdin(payload: dict) -> io.TextIOWrapper:
    """Hook JSON as Claude Code sends it (UTF-8), read through a cp1252 text stream."""
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return io.TextIOWrapper(io.BytesIO(raw), encoding="cp1252")


def test_main_reads_non_ascii_hook_input_as_utf8(live_dir, monkeypatch):
    cwd = "/Users/José/Ásia"
    payload = {"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": cwd}
    monkeypatch.setattr(sys, "stdin", _cp1252_stdin(payload))
    tracker.main()
    assert _read_state(live_dir, "s1")["cwd"] == cwd


def test_resolve_git_root_keeps_non_ascii(monkeypatch):
    def run(cmd, **kwargs):
        raw = "/Users/José/Ásia\n/Users/José/Ásia/.git\n".encode("utf-8")
        text = raw.decode(
            kwargs.get("encoding") or "cp1252", errors=kwargs.get("errors") or "strict"
        )
        return subprocess.CompletedProcess(cmd, 0, stdout=text, stderr="")

    monkeypatch.setattr(tracker.subprocess, "run", run)
    assert tracker.resolve_git_root("/Users/José/Ásia") == "/Users/José/Ásia"
