"""Tests for ``services.session_reconciler._reconcile_once``.

A captured ``terminal.pid`` is direct evidence of which process hosts a
session, so a sibling JSONL write must not end a pid-bearing session; only a
non-ended session on the same pid whose terminal was captured later (not one
that merely wrote later) supersedes it.
"""

from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from services import live_session_store, session_reconciler

THRESHOLD = 120
NON_ENDED_STATES = ("LIVE", "STOPPED", "STALE", "STARTING", "WAITING", "INTERRUPTED")


def _iso_ago(seconds: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat()


@pytest.fixture
def live_dir(tmp_path: Path, monkeypatch) -> Path:
    path = tmp_path / "live-sessions"
    path.mkdir()
    import models.live_session as live_model

    monkeypatch.setattr(live_model, "get_live_sessions_dir", lambda: path)
    monkeypatch.setattr(live_session_store, "get_live_sessions_dir", lambda: path)
    return path


@pytest.fixture
def project_dir(tmp_path: Path) -> Path:
    path = tmp_path / "projects" / "-tmp-proj"
    path.mkdir(parents=True)
    return path


def _touch_transcript(project_dir: Path, session_id: str, age_sec: int) -> Path:
    path = project_dir / f"{session_id}.jsonl"
    path.write_text("{}\n")
    stamp = time.time() - age_sec
    os.utime(path, (stamp, stamp))
    return path


def _write_state(
    live_dir: Path,
    project_dir: Path,
    session_id: str,
    *,
    state: str = "LIVE",
    idle: int = 300,
    pid: int | None = None,
    captured: int | None = None,
    transcript: bool = True,
    transcript_age: int | None = None,
    **extra,
) -> Path:
    if transcript:
        _touch_transcript(
            project_dir, session_id, idle if transcript_age is None else transcript_age
        )
    data = {
        "session_id": session_id,
        "state": state,
        "cwd": "/tmp/proj",
        "transcript_path": str(project_dir / f"{session_id}.jsonl"),
        "last_hook": "PostToolUse",
        "updated_at": _iso_ago(idle),
        "started_at": _iso_ago(idle + 60),
        **extra,
    }
    if pid is not None:
        data["terminal"] = {"pid": pid}
        if captured is not None:
            data["terminal"]["captured_at"] = _iso_ago(captured)
    path = live_dir / f"{session_id}.json"
    path.write_text(json.dumps(data))
    return path


def _read(live_dir: Path, session_id: str) -> dict:
    return json.loads((live_dir / f"{session_id}.json").read_text())


# ---------------------------------------------------------------------------
# pid-bearing sessions ignore the sibling-JSONL and stuck-starting heuristics
# ---------------------------------------------------------------------------


def test_live_session_with_pid_survives_newer_sibling_jsonl(live_dir, project_dir):
    _write_state(live_dir, project_dir, "mine", pid=111, idle=300)
    _touch_transcript(project_dir, "sibling", age_sec=0)

    assert session_reconciler._reconcile_once(THRESHOLD) == 0
    assert _read(live_dir, "mine")["state"] == "LIVE"


def test_live_session_without_pid_is_ended_by_newer_sibling_jsonl(live_dir, project_dir):
    _write_state(live_dir, project_dir, "legacy", idle=300)
    _touch_transcript(project_dir, "sibling", age_sec=0)

    assert session_reconciler._reconcile_once(THRESHOLD) == 1
    data = _read(live_dir, "legacy")
    assert data["state"] == "ENDED"
    assert data["end_reason"] == "session_handoff"


@pytest.mark.parametrize("state", ["STOPPED", "STALE"])
def test_other_legacy_states_still_ended_by_newer_sibling_jsonl(live_dir, project_dir, state):
    _write_state(live_dir, project_dir, "legacy", state=state, idle=300)
    _touch_transcript(project_dir, "sibling", age_sec=0)

    assert session_reconciler._reconcile_once(THRESHOLD) == 1
    assert _read(live_dir, "legacy")["end_reason"] == "session_handoff"


def test_starting_session_with_pid_and_no_transcript_is_not_ended(live_dir, project_dir):
    _write_state(live_dir, project_dir, "fresh", state="STARTING", pid=111, transcript=False)

    assert session_reconciler._reconcile_once(THRESHOLD) == 0
    assert _read(live_dir, "fresh")["state"] == "STARTING"


def test_starting_session_with_pid_and_empty_transcript_path_is_not_ended(live_dir, project_dir):
    _write_state(live_dir, project_dir, "fresh", state="STARTING", pid=111, transcript=False)
    path = live_dir / "fresh.json"
    data = json.loads(path.read_text())
    data["transcript_path"] = ""
    path.write_text(json.dumps(data))

    assert session_reconciler._reconcile_once(THRESHOLD) == 0
    assert _read(live_dir, "fresh")["state"] == "STARTING"


def test_starting_session_without_pid_and_no_transcript_is_ended(live_dir, project_dir):
    _write_state(live_dir, project_dir, "stuck", state="STARTING", transcript=False)

    assert session_reconciler._reconcile_once(THRESHOLD) == 1
    data = _read(live_dir, "stuck")
    assert data["state"] == "ENDED"
    assert data["end_reason"] == "stuck_starting"


# ---------------------------------------------------------------------------
# same-pid supersession
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("state", NON_ENDED_STATES)
def test_older_session_on_same_pid_is_superseded(live_dir, project_dir, state):
    _write_state(live_dir, project_dir, "older", state=state, pid=111, idle=300, captured=1000)
    _write_state(live_dir, project_dir, "newer", state="LIVE", pid=111, idle=200, captured=500)

    assert session_reconciler._reconcile_once(THRESHOLD) == 1
    older = _read(live_dir, "older")
    assert older["state"] == "ENDED"
    assert older["end_reason"] == "session_handoff"
    assert older["last_hook"] == "Reconciler"
    assert _read(live_dir, "newer")["state"] == "LIVE"


def test_newer_session_on_same_pid_is_untouched(live_dir, project_dir):
    _write_state(live_dir, project_dir, "older", pid=111, idle=300, captured=1000)
    newer = _write_state(live_dir, project_dir, "newer", pid=111, idle=200, captured=500)
    before = newer.read_bytes()

    session_reconciler._reconcile_once(THRESHOLD)
    assert newer.read_bytes() == before


def test_ended_newer_session_does_not_supersede(live_dir, project_dir):
    _write_state(live_dir, project_dir, "older", pid=111, idle=300, captured=1000)
    _write_state(live_dir, project_dir, "newer", state="ENDED", pid=111, idle=200, captured=500)

    assert session_reconciler._reconcile_once(THRESHOLD) == 0
    assert _read(live_dir, "older")["state"] == "LIVE"


def test_same_capture_stamp_does_not_supersede(live_dir, project_dir):
    stamp = _iso_ago(500)
    for name in ("a", "b"):
        path = _write_state(live_dir, project_dir, name, pid=111, idle=300)
        data = json.loads(path.read_text())
        data["terminal"]["captured_at"] = stamp
        path.write_text(json.dumps(data))

    assert session_reconciler._reconcile_once(THRESHOLD) == 0


def test_later_updated_at_does_not_make_a_session_the_survivor(live_dir, project_dir):
    # A was /clear'ed, B took over the pid; a straggling hook then revived A with a fresh updated_at
    _write_state(live_dir, project_dir, "ghost-a", state="LIVE", pid=111, idle=130, captured=1000)
    _write_state(live_dir, project_dir, "real-b", state="STOPPED", pid=111, idle=300, captured=500)

    assert session_reconciler._reconcile_once(THRESHOLD) == 1
    ghost = _read(live_dir, "ghost-a")
    assert ghost["state"] == "ENDED"
    assert ghost["end_reason"] == "session_handoff"
    assert _read(live_dir, "real-b")["state"] == "STOPPED"


def test_started_at_is_the_stamp_when_captured_at_is_absent(live_dir, project_dir):
    older = _write_state(live_dir, project_dir, "older", pid=111, idle=300)
    newer = _write_state(live_dir, project_dir, "newer", pid=111, idle=300)
    for path, started in ((older, 1000), (newer, 500)):
        data = json.loads(path.read_text())
        data["started_at"] = _iso_ago(started)
        path.write_text(json.dumps(data))

    assert session_reconciler._reconcile_once(THRESHOLD) == 1
    assert _read(live_dir, "older")["state"] == "ENDED"
    assert _read(live_dir, "newer")["state"] == "LIVE"


def test_unparseable_captured_at_falls_back_to_started_at(live_dir, project_dir):
    older = _write_state(live_dir, project_dir, "older", pid=111, idle=300)
    _write_state(live_dir, project_dir, "newer", pid=111, idle=300, captured=100)
    data = json.loads(older.read_text())
    data["terminal"]["captured_at"] = "not-a-date"
    data["started_at"] = _iso_ago(1000)
    older.write_text(json.dumps(data))

    assert session_reconciler._reconcile_once(THRESHOLD) == 1
    assert _read(live_dir, "older")["state"] == "ENDED"


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({"terminal": {"pid": 1, "captured_at": "2026-01-01T00:00:00+00:00"}}, True),
        ({"terminal": {"pid": 1}, "started_at": "2026-01-01T00:00:00+00:00"}, True),
        ({"terminal": {"pid": 1, "captured_at": "junk"}}, False),
        ({"terminal": "oops"}, False),
        ({}, False),
    ],
)
def test_capture_stamp(data, expected):
    assert (session_reconciler._capture_stamp(data) is not None) is expected


def test_different_pids_do_not_supersede(live_dir, project_dir):
    _write_state(live_dir, project_dir, "a", pid=111, idle=300, captured=1000)
    _write_state(live_dir, project_dir, "b", pid=222, idle=200, captured=500)

    assert session_reconciler._reconcile_once(THRESHOLD) == 0


def test_superseded_session_below_idle_threshold_is_not_ended_yet(live_dir, project_dir):
    _write_state(live_dir, project_dir, "older", pid=111, idle=60, captured=1000)
    _write_state(live_dir, project_dir, "newer", pid=111, idle=10, captured=500)

    assert session_reconciler._reconcile_once(THRESHOLD) == 0
    assert _read(live_dir, "older")["state"] == "LIVE"


def test_unparseable_files_are_skipped_when_mapping_pids(live_dir, project_dir):
    (live_dir / "garbage.json").write_text("{not json")
    _write_state(live_dir, project_dir, "bad-ts", pid=111, idle=300, started_at="not-a-date")
    _write_state(live_dir, project_dir, "older", pid=111, idle=300, captured=1000)
    _write_state(live_dir, project_dir, "newer", pid=111, idle=200, captured=500)

    assert session_reconciler._reconcile_once(THRESHOLD) == 1
    assert _read(live_dir, "older")["state"] == "ENDED"
    assert _read(live_dir, "newer")["state"] == "LIVE"


def test_a_live_file_that_is_not_an_object_is_skipped_by_every_loader(live_dir, project_dir):
    import asyncio

    import models.live_session as live_model

    (live_dir / "nothing.json").write_text("null")
    (live_dir / "listed.json").write_text("[1, 2]")
    _write_state(live_dir, project_dir, "kept")

    assert [s.session_id for s in live_model.load_all_live_sessions()] == ["kept"]
    loaded = asyncio.run(live_model.load_all_live_sessions_async())
    assert [s.session_id for s in loaded] == ["kept"]
    assert live_model.load_live_session("nothing") is None
    assert live_model.load_live_session_by_slug("listed") is None
    assert live_model.load_live_session("kept").session_id == "kept"
    assert live_model.load_live_session("not-a-file") is None


def test_async_loader_reads_more_live_files_than_the_open_file_limit(live_dir, project_dir):
    import asyncio

    import models.live_session as live_model

    resource = pytest.importorskip("resource")
    expected = {f"session-{i:03d}" for i in range(300)}
    for session_id in expected:
        _write_state(live_dir, project_dir, session_id)

    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    resource.setrlimit(resource.RLIMIT_NOFILE, (256, hard))
    try:
        loaded = asyncio.run(live_model.load_all_live_sessions_async())
    finally:
        resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))

    assert {s.session_id for s in loaded} == expected


def test_async_loader_skips_a_live_file_deleted_after_listing(live_dir, project_dir, monkeypatch):
    import asyncio

    import models.live_session as live_model

    _write_state(live_dir, project_dir, "kept")
    listed = [live_dir / "deleted.json", live_dir / "kept.json"]
    monkeypatch.setattr(live_model, "list_live_session_files", lambda: listed)

    loaded = asyncio.run(live_model.load_all_live_sessions_async())
    assert [s.session_id for s in loaded] == ["kept"]


def test_terminal_that_is_not_a_dict_is_treated_as_pidless(live_dir, project_dir):
    _write_state(live_dir, project_dir, "odd", idle=300, terminal="oops")

    assert session_reconciler._reconcile_once(THRESHOLD) == 0
    assert _read(live_dir, "odd")["state"] == "LIVE"


# ---------------------------------------------------------------------------
# log lines
# ---------------------------------------------------------------------------


def test_log_names_session_id_when_slug_is_null(live_dir, project_dir, caplog):
    _write_state(live_dir, project_dir, "legacy-id", idle=300, slug=None)
    _touch_transcript(project_dir, "sibling", age_sec=0)

    with caplog.at_level(logging.INFO, logger="services.session_reconciler"):
        session_reconciler._reconcile_once(THRESHOLD)

    messages = [r.getMessage() for r in caplog.records]
    assert any("legacy-id" in m for m in messages)
    assert not any("session None" in m for m in messages)
