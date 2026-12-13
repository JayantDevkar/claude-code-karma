"""Tests for the folder a Work's last lead worked in (services/session_folder.py, routers/works.py)."""

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

import models.live_session as live_model
from config import settings
from routers import works
from services import session_folder, session_roots

LEAD = "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"
OTHER = "11111111-2222-3333-4444-555555555555"
ENCODED = "-Users-sam-exporter"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """The projects folder, the live-sessions folder and the remote roots are temp folders."""
    claude = tmp_path / "claude"
    (claude / "projects").mkdir(parents=True)
    live = tmp_path / "live-sessions"
    live.mkdir()
    monkeypatch.setattr(settings, "claude_base", claude)
    monkeypatch.setattr(settings, "extra_roots", [])
    monkeypatch.setattr(live_model, "get_live_sessions_dir", lambda: live)
    monkeypatch.setattr(works, "local_agent_bin", lambda: "/usr/bin/local-agent")
    session_roots.clear_cache()
    session_folder.forget_folders()
    works._cache.clear()
    yield tmp_path
    works._cache.clear()
    session_folder.forget_folders()
    session_roots.clear_cache()


@pytest.fixture
def darwin(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")


def projects() -> Path:
    return settings.projects_dir


def live_dir() -> Path:
    return live_model.get_live_sessions_dir()


def write_transcript(root: Path, session_id: str, cwd: str, project: str = ENCODED) -> Path:
    folder = root / project
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{session_id}.jsonl"
    path.write_text(json.dumps({"type": "user", "cwd": cwd}) + "\n")
    return path


def write_live(session_id: str, cwd: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    record = {
        "session_id": session_id,
        "slug": None,
        "state": "ENDED",
        "cwd": cwd,
        "transcript_path": f"{cwd}/{session_id}.jsonl",
        "last_hook": "SessionEnd",
        "updated_at": now,
        "started_at": now,
        "session_ids": [session_id],
    }
    (live_dir() / f"{session_id}.json").write_text(json.dumps(record))


def count_calls(monkeypatch, module, name: str) -> list:
    """Wraps module.name so every call is recorded and still runs."""
    calls: list = []
    real = getattr(module, name)

    def wrapper(*args, **kwargs):
        calls.append(args)
        return real(*args, **kwargs)

    monkeypatch.setattr(module, name, wrapper)
    return calls


def record(**changes) -> dict:
    raw = {
        "key": "ENG-101",
        "title": "Billing export",
        "lead": "export-lead",
        "lead_session": LEAD,
        "lead_state": "not running",
        "opened": "2026-12-06",
        "closed": "",
    }
    raw.update(changes)
    return raw


def built(**changes) -> works.Work:
    return works.build_works([record(**changes)])[0]


def test_the_transcripts_own_folder_wins(tmp_path):
    worktree = tmp_path / "exporter-worktree"
    write_transcript(projects(), LEAD, str(worktree))
    write_live(LEAD, str(tmp_path / "somewhere-else"))
    assert session_folder.lead_folder(LEAD) == str(worktree)


def test_the_live_record_is_the_fallback(tmp_path):
    write_live(LEAD, str(tmp_path / "exporter"))
    assert session_folder.lead_folder(LEAD) == str(tmp_path / "exporter")


def test_a_relative_folder_is_never_served(tmp_path, monkeypatch, darwin):
    (tmp_path / "relative" / "dir").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    write_live(LEAD, "relative/dir")
    assert session_folder.lead_folder(LEAD) == ""
    work = built()
    assert (work.lead_cwd, work.can_continue) == ("", False)
    assert work.continue_why == "the lead's folder is not known"


@pytest.mark.parametrize(
    "bad",
    ["../x*", LEAD + "\n", LEAD[:-1] + "*", None],
)
def test_an_id_that_is_not_a_full_uuid_is_never_looked_up(bad, monkeypatch):
    found = count_calls(monkeypatch, session_folder, "find_session_files")
    live = count_calls(monkeypatch, live_model, "load_live_session")
    assert session_folder.lead_folder(bad) == ""
    assert found == [] and live == []


def test_a_folder_lookup_that_raises_still_serves_the_works(monkeypatch):
    from fastapi.testclient import TestClient

    from main import app

    def boom(prefix):
        raise PermissionError(prefix)

    monkeypatch.setattr(session_folder, "find_session_files", boom)
    raw = [record()]
    monkeypatch.setattr(
        works,
        "_run",
        lambda cmd: subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(raw), stderr=""),
    )
    response = TestClient(app).get("/works")
    assert response.status_code == 200
    (served,) = response.json()["works"]
    assert (served["key"], served["lead_cwd"], served["can_continue"]) == ("ENG-101", "", False)


def test_a_synced_session_gives_empty(tmp_path, monkeypatch):
    remote = tmp_path / "sync" / "laptop" / ".claude"
    write_transcript(remote / "projects", LEAD, "/home/sam/exporter", project="-home-sam-solo")
    write_live(LEAD, str(tmp_path / "exporter"))
    monkeypatch.setattr(settings, "extra_roots", [{"name": "laptop", "path": str(remote)}])
    session_roots.clear_cache()
    assert session_folder.find_session_files(LEAD)
    assert session_folder.lead_folder(LEAD) == ""


def test_a_folder_that_is_gone_is_not_served(tmp_path, darwin):
    write_transcript(projects(), LEAD, str(tmp_path / "removed"))
    work = built()
    assert (work.lead_cwd, work.can_continue) == ("", False)
    assert work.continue_why == "the lead's folder is not known"


def test_an_existing_folder_is_served(tmp_path, darwin):
    folder = tmp_path / "exporter-worktree"
    folder.mkdir()
    write_transcript(projects(), LEAD, str(folder))
    work = built()
    assert (work.lead_cwd, work.can_continue, work.continue_why) == (str(folder), True, "")


def test_can_continue_and_its_reasons(tmp_path, monkeypatch):
    folder = tmp_path / "exporter"
    folder.mkdir()
    write_transcript(projects(), LEAD, str(folder))

    # Each case breaks one more rule than the one before; the first rule broken is the reason
    monkeypatch.setattr(sys, "platform", "linux")
    work = built(key="eng-101")
    assert (work.can_continue, work.continue_why) == (False, "Continue works on macOS only")
    assert work.lead_cwd == str(folder)

    monkeypatch.setattr(sys, "platform", "darwin")
    for key in ("eng-101", "ENG-101\n", "ENG-1 01", "ENG-12345678", "ENGINEERING-1"):
        work = built(key=key)
        assert (work.can_continue, work.continue_why) == (False, "its key cannot be typed safely")

    work = built(lead_session=OTHER)
    assert (work.lead_cwd, work.can_continue) == ("", False)
    assert work.continue_why == "the lead's folder is not known"

    work = built()
    assert (work.can_continue, work.continue_why) == (True, "")


def test_a_running_or_closed_works_folder_is_never_looked_up(tmp_path, darwin, monkeypatch):
    folder = tmp_path / "exporter"
    folder.mkdir()
    write_transcript(projects(), LEAD, str(folder))
    asked: list[str] = []
    monkeypatch.setattr(works, "lead_folder", lambda session_id: asked.append(session_id) or "x")

    for state, why in (
        ("idle", "the lead is not stopped"),
        ("busy", "the lead is not stopped"),
        (None, "the lead's state is not known"),
        ("", "the lead's state is not known"),
        ("state unknown", "the lead's state is not known"),
        ("paused", "the lead's state is not known"),
    ):
        work = built(lead_state=state)
        assert (work.lead_cwd, work.can_continue) == ("", False)
        assert work.continue_why == why
    work = built(closed="2026-12-07")
    assert (work.lead_cwd, work.can_continue, work.continue_why) == ("", False, "")
    assert asked == []

    built()
    assert asked == [LEAD]
