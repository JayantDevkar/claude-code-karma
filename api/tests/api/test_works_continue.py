"""POST /works/{key}/continue-in-terminal: continue a Work in a new session, guarded."""

from __future__ import annotations

import json
import shlex
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import models.live_session as live_model
from config import Settings
from routers import live_sessions, works
from services import terminal_launch

KEY = "ENG-101"
LEAD = "0a0a0a0a-0a0a-4a0a-8a0a-0a0a0a0a0a0a"
EARLIER = "3d3d3d3d-3d3d-4d3d-8d3d-3d3d3d3d3d3d"
PEER = "1b1b1b1b-1b1b-4b1b-8b1b-1b1b1b1b1b1b"
NEW = "4e4e4e4e-4e4e-4e4e-8e4e-4e4e4e4e4e4e"
ORIGIN = "http://localhost:5180"
GOOD = {"origin": ORIGIN, "x-karma-works": "1"}
NO_TERMINAL = "The lead is already running; find it in your terminal"


def cache_works(change: dict) -> None:
    """The made-up Work the route can find; the dict overrides its fields."""
    base = {
        "key": KEY,
        "lead_session": LEAD,
        "lead_state": "not running",
        "sessions": [works.WorkSession(id=EARLIER, how="took_lead")],
        "peers": [works.WorkPeer(repo="api", session_id=PEER)],
        "can_continue": True,
    }
    answer = works.WorksResponse(
        works=[works.Work(**{**base, **change})], source="local-agent", fetched_at=""
    )
    works._cache[False] = (time.time(), answer)


@pytest.fixture(autouse=True)
def _on_a_mac(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    works._cache.clear()
    works._launched.clear()
    works._continue_locks.clear()
    folder = tmp_path / "live-sessions"
    folder.mkdir()
    monkeypatch.setattr(live_model, "get_live_sessions_dir", lambda: folder)
    monkeypatch.setattr(works, "local_agent_bin", lambda: "/usr/bin/local-agent")
    repo = tmp_path / "billing"
    repo.mkdir()
    cache_works({"lead_cwd": str(repo)})
    yield
    works._cache.clear()
    works._launched.clear()
    works._continue_locks.clear()


@pytest.fixture
def repo(tmp_path) -> Path:
    return tmp_path / "billing"


@pytest.fixture
def live_dir(tmp_path) -> Path:
    return tmp_path / "live-sessions"


class Calls:
    """What the patched launcher and focuser were asked."""

    def __init__(self) -> None:
        self.launched: list[tuple] = []
        self.focused: list[dict] = []
        self.launch_result = {"launched": True, "method": "terminal-window", "detail": "opened"}
        self.focus_result = {"focused": True, "method": "tmux", "detail": "raised the pane"}
        self.launch_takes = 0.0


@pytest.fixture
def calls(monkeypatch) -> Calls:
    seen = Calls()

    def launch(folder, key, term_program=None):
        seen.launched.append((folder, key, term_program))
        time.sleep(seen.launch_takes)
        return seen.launch_result

    def focus(terminal):
        seen.focused.append(terminal)
        return seen.focus_result

    monkeypatch.setattr(works, "launch_continue_in_terminal", launch)
    monkeypatch.setattr(works, "focus_terminal", focus)
    monkeypatch.setattr(works, "pid_is_live_claude", lambda pid: True)
    return seen


def make_client(peer: str = "127.0.0.1") -> TestClient:
    app = FastAPI()
    app.include_router(works.router)
    app.dependency_overrides[live_sessions.get_settings] = lambda: Settings(
        rc_trusted_origins=[ORIGIN]
    )
    return TestClient(app, base_url="http://localhost:8020", client=(peer, 50000))


@pytest.fixture
def client() -> TestClient:
    return make_client()


def post(client: TestClient, key: str = KEY, headers: dict | None = None):
    return client.post(
        f"/works/{key}/continue-in-terminal", headers=GOOD if headers is None else headers
    )


def iso_ago(seconds: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat()


def put_live(
    folder: Path,
    session_id: str,
    state: str = "LIVE",
    idle: int = 5,
    cwd: str = "/Users/sam/elsewhere",
    started_ago: float = 600,
    terminal: dict | None = None,
) -> Path:
    data = {
        "session_id": session_id,
        "state": state,
        "cwd": cwd,
        "transcript_path": str(folder.parent / "projects" / f"{session_id}.jsonl"),
        "last_hook": "Stop",
        "updated_at": iso_ago(idle),
        "started_at": iso_ago(started_ago),
        "session_ids": [session_id],
    }
    if terminal is not None:
        data["terminal"] = terminal
    path = folder / f"{session_id}.json"
    path.write_text(json.dumps(data))
    return path


def test_no_origin_another_origin_and_no_header_are_403_and_start_nothing(client, calls, live_dir):
    put_live(live_dir, LEAD, terminal={"pid": 4242})
    refused = [
        {"x-karma-works": "1"},
        {"origin": "http://localhost:5173", "x-karma-works": "1"},
        {"origin": "http://evil.example", "x-karma-works": "1"},
        {"origin": ORIGIN},
    ]
    for headers in refused:
        assert post(client, headers=headers).status_code == 403, headers
    assert calls.launched == [] and calls.focused == []


def test_a_non_loopback_caller_is_403_and_the_text_says_continuing_a_work(calls):
    answer = post(make_client(peer="203.0.113.9"))
    assert answer.status_code == 403
    assert "Continuing a Work" in answer.json()["detail"]
    assert calls.launched == []


def test_an_unknown_key_is_404(client, calls):
    assert post(client, "ENG-999").status_code == 404
    assert calls.launched == []


def test_cannot_continue_is_409_with_the_reason(client, calls, repo):
    cache_works({"lead_cwd": str(repo), "can_continue": False, "continue_why": "the lead is busy"})
    answer = post(client)
    assert answer.status_code == 409
    assert answer.json()["detail"] == "the lead is busy"
    assert calls.launched == []


def test_a_folder_deleted_since_the_read_is_409(client, calls, repo):
    repo.rmdir()
    answer = post(client)
    assert answer.status_code == 409
    assert answer.json()["detail"] == "the lead's folder no longer exists"
    assert calls.launched == []


def test_a_key_that_fails_the_rule_starts_nothing(client, calls, repo):
    for bad in ("eng-1", "ENG-101\n"):
        cache_works({"key": bad, "lead_cwd": str(repo)})
        answer = post(client, quote(bad, safe=""))
        assert answer.status_code == 409, bad
        assert answer.json()["detail"] == "its key cannot be typed safely"
    assert calls.launched == []


def test_off_macos_is_ok_false_not_409(client, calls, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    answer = post(client)
    assert answer.status_code == 200
    body = answer.json()
    assert body["ok"] is False and body["action"] == "failed"
    assert "macOS" in body["detail"]
    assert calls.launched == []


def test_a_running_lead_is_focused_and_nothing_starts(client, calls, live_dir):
    put_live(live_dir, LEAD, terminal={"pid": 4242, "tmux_pane": "%3"})
    body = post(client).json()
    assert (body["ok"], body["action"]) == (True, "focused")
    assert body["detail"] == "raised the pane"
    assert [t["tmux_pane"] for t in calls.focused] == ["%3"]
    assert calls.launched == []


def test_an_earlier_lead_that_is_running_is_focused(client, calls, live_dir):
    put_live(live_dir, EARLIER, terminal={"pid": 4243, "tmux_pane": "%7"})
    body = post(client).json()
    assert (body["ok"], body["action"]) == (True, "focused")
    assert [t["tmux_pane"] for t in calls.focused] == ["%7"]
    assert calls.launched == []


def test_a_running_peer_does_not_block_continue(client, calls, live_dir):
    put_live(live_dir, PEER, terminal={"pid": 4244})
    body = post(client).json()
    assert (body["ok"], body["action"]) == (True, "launched")
    assert len(calls.launched) == 1
    assert calls.focused == []


def test_a_live_lead_without_a_pid_is_focused(client, calls, live_dir):
    put_live(live_dir, LEAD)
    body = post(client).json()
    assert (body["ok"], body["action"]) == (False, "focused")
    assert body["detail"] == NO_TERMINAL
    assert calls.launched == [] and calls.focused == []


@pytest.mark.parametrize("state", ["STOPPED", "STALE"])
def test_an_idle_lead_whose_process_is_alive_is_focused(client, calls, live_dir, state):
    put_live(live_dir, LEAD, state=state, idle=600, terminal={"pid": 4242, "tmux_pane": "%3"})
    body = post(client).json()
    assert (body["ok"], body["action"]) == (True, "focused")
    assert [t["tmux_pane"] for t in calls.focused] == ["%3"]
    assert calls.launched == []


@pytest.mark.parametrize("how", ["ended file", "dead pid"])
def test_an_ended_file_for_the_lead_does_not_block(client, calls, live_dir, monkeypatch, how):
    if how == "ended file":
        put_live(live_dir, LEAD, state="ENDED", terminal={"pid": 4242})
    else:
        put_live(live_dir, LEAD, terminal={"pid": 4242})
        monkeypatch.setattr(works, "pid_is_live_claude", lambda pid: False)
    body = post(client).json()
    assert body["action"] == "launched"
    assert len(calls.launched) == 1 and calls.focused == []


def test_a_new_session_in_the_folder_after_this_keys_launch_is_focused(
    client, calls, live_dir, repo
):
    assert post(client).json()["action"] == "launched"
    put_live(
        live_dir, NEW, cwd=str(repo), started_ago=-2, terminal={"pid": 5000, "tmux_pane": "%9"}
    )
    body = post(client).json()
    assert (body["ok"], body["action"]) == (True, "focused")
    assert [t["tmux_pane"] for t in calls.focused] == ["%9"]
    assert len(calls.launched) == 1


def test_a_second_request_within_five_minutes_is_waiting(client, calls):
    assert post(client).json()["action"] == "launched"
    body = post(client).json()
    assert (body["ok"], body["action"]) == (True, "waiting")
    assert (
        body["detail"]
        == "A terminal was opened a moment ago; the session shows here once it is up."
    )
    assert len(calls.launched) == 1


def test_after_five_minutes_it_launches_again(client, calls, repo):
    assert post(client).json()["action"] == "launched"
    works._launched[KEY] = (str(repo), time.time() - 301)
    assert post(client).json()["action"] == "launched"
    assert len(calls.launched) == 2
    assert time.time() - works._launched[KEY][1] < 5


def test_a_failed_launch_is_not_remembered(client, calls):
    calls.launch_result = {"launched": False, "method": "terminal-window", "detail": "no tab"}
    body = post(client).json()
    assert (body["ok"], body["action"], body["detail"]) == (False, "failed", "no tab")
    assert works._launched == {}
    calls.launch_result = {"launched": True, "method": "terminal-window", "detail": "opened"}
    assert post(client).json()["action"] == "launched"
    assert len(calls.launched) == 2


def test_a_folder_with_a_space_and_a_quote_reaches_the_launcher_whole(client, calls, tmp_path):
    folder = tmp_path / "o'brien repo"
    folder.mkdir()
    cache_works({"lead_cwd": str(folder)})
    assert post(client).json()["action"] == "launched"
    path, key, _ = calls.launched[0]
    assert path == str(folder)
    words = shlex.split(terminal_launch._build_continue_command(path, key))
    assert words == ["cd", str(folder), "&&", "claude", f"continue work for {KEY}"]


def test_two_requests_at_once_launch_once(calls):
    calls.launch_takes = 0.3
    answers: list[str] = []
    guard = threading.Lock()

    def click():
        action = post(make_client()).json()["action"]
        with guard:
            answers.append(action)

    threads = [threading.Thread(target=click) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(calls.launched) == 1
    assert sorted(answers) == ["launched", "waiting"]
