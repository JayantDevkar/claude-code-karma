"""GET /works/{key}/activity: what each session of a Work is doing or waiting on, in words."""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import models.live_session as live_model
from models.live_session import LiveSessionState
from routers import works
from services import live_transcript, works_activity
from services.live_transcript import subagent_transcript_path

KEY = "ENG-101"
LEAD = "0a0a0a0a-0a0a-4a0a-8a0a-0a0a0a0a0a0a"
PEER = "1b1b1b1b-1b1b-4b1b-8b1b-1b1b1b1b1b1b"
OTHER = "2c2c2c2c-2c2c-4c2c-8c2c-2c2c2c2c2c2c"


def cache_work(lead: str = LEAD, peers: tuple[str, ...] = (PEER,)) -> None:
    work = works.Work(
        key=KEY,
        lead_session=lead,
        peers=[works.WorkPeer(repo="api", session_id=p) for p in peers],
    )
    answer = works.WorksResponse(works=[work], source="records", fetched_at="")
    works._cache[False] = (time.time(), answer)


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    works._cache.clear()
    live_transcript._pending_cache.clear()
    monkeypatch.setattr(works, "local_agent_bin", lambda: "/usr/bin/local-agent")
    folder = tmp_path / "live-sessions"
    folder.mkdir()
    monkeypatch.setattr(live_model, "get_live_sessions_dir", lambda: folder)
    cache_work()
    yield
    works._cache.clear()
    live_transcript._pending_cache.clear()


@pytest.fixture
def live_dir(tmp_path) -> Path:
    return tmp_path / "live-sessions"


def activity(key: str = KEY):
    app = FastAPI()
    app.include_router(works.router)
    return TestClient(app).get(f"/works/{key}/activity")


def iso_ago(seconds: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat()


def put_live(folder: Path, session_id: str, state: str = "LIVE", idle: int = 5, **extra) -> Path:
    data = {
        "session_id": session_id,
        "state": state,
        "cwd": "/Users/sam/billing",
        "transcript_path": str(folder.parent / "projects" / f"{session_id}.jsonl"),
        "last_hook": "Stop",
        "updated_at": iso_ago(idle),
        "started_at": iso_ago(idle + 600),
        "session_ids": [session_id],
        **extra,
    }
    path = folder / f"{session_id}.json"
    path.write_text(json.dumps(data))
    return path


def agent_record(agent_id: str, status: str = "running", ended_ago: float | None = None) -> dict:
    record = {
        "agent_id": agent_id,
        "agent_type": "Explore",
        "status": status,
        "started_at": iso_ago(1800),
    }
    if ended_ago is not None:
        record["completed_at"] = iso_ago(ended_ago)
    return record


def use_line(tool_id: str, name: str, tool_input) -> dict:
    block = {"type": "tool_use", "id": tool_id, "name": name, "input": tool_input}
    return {"type": "assistant", "message": {"content": [block]}}


def write_lines(path: Path, *lines: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(line) for line in lines) + "\n")


def transcript_of(live_dir: Path, session_id: str) -> Path:
    return live_dir.parent / "projects" / f"{session_id}.jsonl"


def ask(text: str = "Tea or coffee?", tool_id: str = "q1") -> dict:
    return use_line(tool_id, "AskUserQuestion", {"questions": [{"question": text}]})


def bash(tool_id: str = "b1", description: str = "Run the tests", command: str = "pytest -q"):
    return use_line(tool_id, "Bash", {"command": command, "description": description})


def only_session(response) -> dict:
    assert response.status_code == 200, response.text
    sessions = response.json()["sessions"]
    assert len(sessions) == 1, sessions
    return sessions[0]


def test_only_the_works_sessions_are_answered(live_dir):
    put_live(live_dir, OTHER)
    put_live(live_dir, PEER)
    put_live(live_dir, LEAD)
    cache_work(peers=(PEER, "3d3d3d3d-3d3d-4d3d-8d3d-3d3d3d3d3d3d"))

    body = activity().json()

    assert body["key"] == KEY
    assert [s["session_id"] for s in body["sessions"]] == [LEAD, PEER]


def test_a_session_with_two_live_files_is_answered_once_and_a_live_one_wins(live_dir):
    put_live(live_dir, LEAD, state="ENDED", idle=1).rename(live_dir / "old-slug.json")
    put_live(live_dir, LEAD, state="LIVE", idle=50)

    sessions = activity().json()["sessions"]

    assert [(s["session_id"], s["status"]) for s in sessions] == [(LEAD, "idle")]


def test_a_question_gives_its_words(live_dir):
    put_live(live_dir, LEAD, state="WAITING")
    write_lines(transcript_of(live_dir, LEAD), ask("Tea or coffee?"))

    session = only_session(activity())

    assert session["status"] == "waiting"
    assert session["waiting"] == {"kind": "question", "text": "Tea or coffee?"}


def test_a_pending_agent_call_is_not_the_match(live_dir):
    put_live(live_dir, LEAD, state="WAITING")
    write_lines(
        transcript_of(live_dir, LEAD),
        use_line("t1", "Task", {"description": "Look around", "prompt": "go"}),
        use_line("t2", "Bash", {"command": "sleep 99", "run_in_background": True}),
    )

    session = only_session(activity())

    assert session["waiting"] == {"kind": "permission", "text": ""}
    assert session["doing"] == ""


def test_a_tool_call_is_a_permission_with_its_phrase(live_dir):
    put_live(live_dir, LEAD, state="WAITING")
    write_lines(transcript_of(live_dir, LEAD), bash(description="Run the tests"))

    session = only_session(activity())

    assert session["waiting"] == {"kind": "permission", "text": "Run the tests · pytest"}


def test_a_bypass_session_waiting_never_shows_a_running_tools_phrase_as_what_it_waits_on(live_dir):
    own = transcript_of(live_dir, LEAD)
    agents = {"a1": agent_record("a1")}
    put_live(live_dir, LEAD, state="WAITING", permission_mode="bypassPermissions", subagents=agents)
    write_lines(own, bash(description="Run the tests"))
    write_lines(subagent_transcript_path(str(own), "a1"), bash("b2", "Build the docs", "make docs"))

    session = only_session(activity())

    assert session["waiting"] == {"kind": "question", "text": ""}
    assert session["doing"] == "Run the tests · pytest"
    assert session["agents"][0]["doing"] == "Build the docs · make"


def test_a_dialog_in_an_agents_transcript_is_found(live_dir):
    own = transcript_of(live_dir, LEAD)
    put_live(live_dir, LEAD, state="WAITING", subagents={"a1": agent_record("a1")})
    write_lines(own, use_line("t1", "Task", {"prompt": "go"}))
    write_lines(subagent_transcript_path(str(own), "a1"), ask("Which folder?"))

    session = only_session(activity())

    assert session["waiting"] == {"kind": "question", "text": "Which folder?"}


def test_a_finished_agents_dialog_is_not_the_match(live_dir):
    own = transcript_of(live_dir, LEAD)
    done = agent_record("a1", "completed", ended_ago=60)
    put_live(live_dir, LEAD, state="WAITING", subagents={"a1": done})
    write_lines(own, bash())
    write_lines(subagent_transcript_path(str(own), "a1"), ask("Old question?"))

    assert only_session(activity())["waiting"]["kind"] == "permission"


def test_a_secret_is_nowhere_in_the_answer(live_dir):
    put_live(live_dir, LEAD, state="WAITING")
    write_lines(
        transcript_of(live_dir, LEAD),
        use_line("b1", "Bash", {"command": "API_KEY=sk-made-up curl https://example.test/x"}),
        use_line("m1", "mcp__vault__read", {"token": "tok-made-up", "path": "/Users/sam/secret"}),
        use_line(
            "e1", "Edit", {"file_path": "/Users/sam/secret/notes.txt", "new_string": "pw-made-up"}
        ),
    )

    response = activity()

    assert response.status_code == 200
    for leaked in ("sk-made-up", "tok-made-up", "/Users/sam", "example.test", "pw-made-up"):
        assert leaked not in response.text


def test_what_a_session_is_doing_is_its_last_call_that_is_not_an_agent(live_dir):
    put_live(live_dir, LEAD, state="LIVE", idle=5)
    write_lines(
        transcript_of(live_dir, LEAD),
        bash("b1", "Run the tests"),
        use_line("e1", "Edit", {"file_path": "/Users/sam/billing/export.py"}),
        use_line("t1", "Task", {"prompt": "go"}),
    )

    assert only_session(activity())["doing"] == "Editing export.py"


def test_the_agents_listed_are_every_running_one_and_the_three_newest_finished(live_dir):
    agents = {f"r{i}": agent_record(f"r{i}") for i in (1, 2)}
    for name, minutes in (("f9", 9), ("f1", 1), ("f20", 20), ("f5", 5), ("f3", 3)):
        agents[name] = agent_record(name, "completed", ended_ago=minutes * 60)
    put_live(live_dir, LEAD, state="LIVE", idle=5, subagents=agents)

    listed = only_session(activity())["agents"]

    assert [a["agent_id"] for a in listed] == ["r1", "r2", "f1", "f3", "f5"]
    assert [a["status"] for a in listed] == ["running"] * 2 + ["completed"] * 3


def test_an_agents_description_comes_from_its_meta_file(live_dir):
    own = transcript_of(live_dir, LEAD)
    agents = {"a1": agent_record("a1"), "a2": agent_record("a2"), "a3": agent_record("a3")}
    put_live(live_dir, LEAD, state="LIVE", idle=5, subagents=agents)
    for agent_id, meta in (
        ("a1", {"name": "scout", "description": "Map the export code"}),
        ("a2", {"name": "n" * 300, "description": "d" * 300}),
    ):
        beside = subagent_transcript_path(str(own), agent_id).with_suffix(".meta.json")
        beside.parent.mkdir(parents=True, exist_ok=True)
        beside.write_text(json.dumps(meta))

    by_id = {a["agent_id"]: a for a in only_session(activity())["agents"]}

    assert (by_id["a1"]["name"], by_id["a1"]["description"]) == ("scout", "Map the export code")
    assert by_id["a1"]["type"] == "Explore"
    assert by_id["a2"]["description"] == "d" * 120
    assert by_id["a2"]["name"] == "n" * 120
    assert (by_id["a3"]["name"], by_id["a3"]["description"]) == ("", "")


def test_an_agents_description_is_one_line_of_plain_text(live_dir):
    own = transcript_of(live_dir, LEAD)
    put_live(live_dir, LEAD, state="LIVE", idle=5, subagents={"a1": agent_record("a1")})
    beside = subagent_transcript_path(str(own), "a1").with_suffix(".meta.json")
    beside.parent.mkdir(parents=True, exist_ok=True)
    beside.write_text(json.dumps({"description": "<b>Map</b>\n\n**the**   code"}))

    agent = only_session(activity())["agents"][0]

    assert agent["description"] == "<b>Map</b> **the** code"


def test_times_are_strings_and_empty_when_unknown(live_dir):
    unstarted = {**agent_record("a1", "completed", ended_ago=30), "started_at": None}
    put_live(live_dir, LEAD, state="LIVE", idle=5, subagents={"a1": unstarted})

    session = only_session(activity())
    agent = session["agents"][0]

    assert datetime.fromisoformat(session["updated_at"]).tzinfo is not None
    assert datetime.fromisoformat(activity().json()["at"]).tzinfo is not None
    assert agent["started_at"] == ""
    assert datetime.fromisoformat(agent["completed_at"]).tzinfo is not None
    assert agent["doing"] == ""


def test_a_missing_transcript_gives_no_words_and_200(live_dir):
    put_live(live_dir, LEAD, state="WAITING", subagents={"a1": agent_record("a1")})
    put_live(live_dir, PEER, state="LIVE", idle=5, transcript_path="")

    response = activity()

    assert response.status_code == 200, response.text
    lead, peer = response.json()["sessions"]
    assert lead["waiting"] == {"kind": "permission", "text": ""}
    assert (lead["doing"], lead["agents"][0]["doing"]) == ("", "")
    assert (peer["waiting"], peer["doing"]) == (None, "")


def test_a_transcript_entry_of_a_bad_shape_gives_no_words_and_200(live_dir):
    put_live(live_dir, LEAD, state="WAITING")
    write_lines(
        transcript_of(live_dir, LEAD),
        {"type": "assistant", "message": {"content": "text"}},
        {"type": "assistant", "message": None},
        {"type": "user", "message": {"content": [None, 3, {"type": "tool_result"}]}},
        {"type": "assistant", "message": {"content": [None, {"type": "tool_use", "id": 7}]}},
    )
    put_live(live_dir, PEER, state="WAITING")
    write_lines(transcript_of(live_dir, PEER), ask("Still here?"))
    put_live(live_dir, OTHER, state="WAITING")
    write_lines(
        transcript_of(live_dir, OTHER),
        use_line("t1", "Bash", None),
        use_line("t2", "AskUserQuestion", ["not", "a", "dict"]),
    )
    cache_work(peers=(PEER, OTHER))

    response = activity()

    assert response.status_code == 200, response.text
    by_id = {s["session_id"]: s for s in response.json()["sessions"]}
    assert by_id[LEAD]["waiting"] == {"kind": "permission", "text": ""}
    assert by_id[LEAD]["doing"] == ""
    assert by_id[PEER]["waiting"] == {"kind": "question", "text": "Still here?"}
    assert by_id[OTHER]["waiting"] == {"kind": "permission", "text": "Using Bash"}


def test_one_session_that_cannot_be_read_does_not_hide_the_others(live_dir):
    put_live(live_dir, LEAD, state="LIVE", idle=5)
    put_live(live_dir, PEER, state="LIVE", idle=5)
    states = [LiveSessionState.from_file(p) for p in sorted(live_dir.glob("*.json"))]

    def status_of(state):
        if state.session_id == LEAD:
            raise RuntimeError("unexpected")
        return "active"

    answered = works_activity.session_activity([LEAD, PEER], states, status_of)

    assert [s.session_id for s in answered] == [PEER]


def test_a_work_held_by_either_cache_is_answered_and_a_key_in_neither_is_404(live_dir):
    put_live(live_dir, LEAD)
    open_answer = works._cache.pop(False)
    assert activity().status_code == 404

    works._cache[True] = open_answer
    assert only_session(activity())["session_id"] == LEAD
    assert activity("ENG-999").status_code == 404

    works._cache.clear()
    assert activity().status_code == 404


def test_the_route_never_runs_local_agent(live_dir, monkeypatch):
    def refuse(cmd):
        raise AssertionError("the route ran local-agent")

    monkeypatch.setattr(works, "_run", refuse)
    put_live(live_dir, LEAD)
    asked_at, answer = works._cache[False]
    works._cache[False] = (asked_at - works.CACHE_SECONDS - 1, answer)
    # Control: asking for the Works again does reach the command, so the refusal can fire
    with pytest.raises(AssertionError, match="ran local-agent"):
        works.load_works(False, refresh=True)

    assert only_session(activity())["session_id"] == LEAD


def test_the_service_does_not_import_a_router():
    source = Path(works_activity.__file__).read_text()

    assert "routers" not in source


# ---------------------------------------------------------------------------
# the call the hook recorded: the words come from it, not from the transcript
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "call",
    [
        {"name": "AskUserQuestion", "input": {"questions": "Which way?"}},
        {"name": "Bash", "input": None},
        {"name": "Bash", "input": {"command": ["a"], "description": {"b": 1}}},
        {"name": 7, "input": {}},
        {"name": "x" * 500, "input": {"description": "d" * 500, "command": "c" * 500}},
        "Bash",
        None,
    ],
)
def test_a_pending_call_of_an_odd_shape_never_raises(live_dir, call):
    put_live(live_dir, LEAD, state="WAITING", pending_call=call)
    write_lines(transcript_of(live_dir, LEAD), ask("Still here?"))

    session = only_session(activity())

    assert session["waiting"]["kind"] in ("question", "plan", "permission")
    assert len(session["waiting"]["text"]) <= 120


def test_the_activity_answer_serves_nothing_stored_raw(live_dir):
    hostile = {
        "name": "Bash",
        "input": {
            "command": "API_KEY=zqmark-key curl -H 'x: zqmark-header' https://zqmark.example/zqmark-path",
            "description": "Fetch the page",
            "file_path": "/Users/zqmark-sam/zqmark-folder/export.py",
            "content": "zqmark-content",
            "plan": "zqmark-plan",
            "old_string": "zqmark-old",
            "options": [{"label": "zqmark-option"}],
            "timeout": 5,
        },
        "extra": "zqmark-extra",
        "output": "zqmark-output",
    }
    put_live(live_dir, LEAD, state="WAITING", pending_call=hostile)
    put_live(live_dir, PEER, state="WAITING", pending_call={**hostile, "name": "Edit"})

    response = activity()

    assert response.status_code == 200, response.text
    assert "zqmark" not in response.text
    assert "pending_call" not in response.text
    lead, peer = response.json()["sessions"]
    assert lead["waiting"] == {"kind": "permission", "text": "Fetch the page · curl"}
    assert peer["waiting"] == {"kind": "permission", "text": "Editing export.py"}
