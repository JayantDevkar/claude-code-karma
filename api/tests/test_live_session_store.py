"""Tests for ``services.live_session_store``.

Cover the write/mark_ended/delete/purge primitives that the hook script,
reconciler, and router cleanup endpoints now all funnel through.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from services import live_session_store


@pytest.fixture
def tmp_live_dir(tmp_path: Path, monkeypatch):
    """Redirect the live-sessions directory to a tmp path."""
    live_dir = tmp_path / "live-sessions"
    live_dir.mkdir()
    monkeypatch.setattr(live_session_store, "get_live_sessions_dir", lambda: live_dir)
    return live_dir


def test_write_state_creates_file(tmp_live_dir: Path):
    result = live_session_store.write_state(
        "sess-1",
        state="LIVE",
        cwd="/tmp",
    )
    path = tmp_live_dir / "sess-1.json"
    assert path.exists()
    written = json.loads(path.read_text())
    assert written["session_id"] == "sess-1"
    assert written["state"] == "LIVE"
    assert "updated_at" in written
    assert result == written


def test_write_state_merges_into_existing(tmp_live_dir: Path):
    live_session_store.write_state("sess-2", state="STARTING", cwd="/tmp", started_at="x")
    live_session_store.write_state("sess-2", state="LIVE")
    data = json.loads((tmp_live_dir / "sess-2.json").read_text())
    assert data["state"] == "LIVE"
    assert data["cwd"] == "/tmp"  # preserved
    assert data["started_at"] == "x"  # preserved


def test_mark_ended_sets_terminal_fields(tmp_live_dir: Path):
    live_session_store.write_state("sess-3", state="LIVE", cwd="/tmp")
    live_session_store.mark_ended("sess-3", end_reason="session_handoff", last_hook="Reconciler")
    data = json.loads((tmp_live_dir / "sess-3.json").read_text())
    assert data["state"] == "ENDED"
    assert data["end_reason"] == "session_handoff"
    assert data["last_hook"] == "Reconciler"


def test_delete_state_returns_true_on_success(tmp_live_dir: Path):
    live_session_store.write_state("sess-4", state="LIVE")
    assert live_session_store.delete_state("sess-4") is True
    assert not (tmp_live_dir / "sess-4.json").exists()


def test_delete_state_returns_false_when_missing(tmp_live_dir: Path):
    assert live_session_store.delete_state("nope") is False


def test_delete_by_identifier_finds_via_slug(tmp_live_dir: Path):
    # Legacy file named by slug
    legacy = tmp_live_dir / "happy-slug.json"
    legacy.write_text(
        json.dumps(
            {
                "session_id": "uuid-xyz",
                "slug": "happy-slug",
                "state": "LIVE",
            }
        )
    )
    # Lookup by session_id should still find it
    assert live_session_store.delete_by_identifier("uuid-xyz") is True
    assert not legacy.exists()


def test_purge_old_files_deletes_old_ended(tmp_live_dir: Path):
    old_ts = (datetime.now(timezone.utc) - timedelta(seconds=1200)).isoformat()
    fresh_ts = datetime.now(timezone.utc).isoformat()

    (tmp_live_dir / "old.json").write_text(
        json.dumps({"session_id": "old", "state": "ENDED", "updated_at": old_ts})
    )
    (tmp_live_dir / "fresh.json").write_text(
        json.dumps({"session_id": "fresh", "state": "ENDED", "updated_at": fresh_ts})
    )
    (tmp_live_dir / "live.json").write_text(
        json.dumps({"session_id": "live", "state": "LIVE", "updated_at": old_ts})
    )

    deleted = live_session_store.purge_old_files(ended_max_age_sec=600)
    assert deleted == 1
    assert not (tmp_live_dir / "old.json").exists()
    assert (tmp_live_dir / "fresh.json").exists()
    assert (tmp_live_dir / "live.json").exists()  # LIVE never purged


def test_purge_old_files_deletes_stuck_starting(tmp_live_dir: Path):
    old_ts = (datetime.now(timezone.utc) - timedelta(seconds=1200)).isoformat()
    (tmp_live_dir / "stuck.json").write_text(
        json.dumps({"session_id": "stuck", "state": "STARTING", "updated_at": old_ts})
    )
    assert live_session_store.purge_old_files(starting_max_age_sec=600) == 1
    assert not (tmp_live_dir / "stuck.json").exists()


def test_purge_old_files_no_dir_returns_zero(tmp_path: Path, monkeypatch):
    missing = tmp_path / "does-not-exist"
    monkeypatch.setattr(live_session_store, "get_live_sessions_dir", lambda: missing)
    assert live_session_store.purge_old_files() == 0


def test_write_state_requires_session_id(tmp_live_dir: Path):
    with pytest.raises(ValueError):
        live_session_store.write_state("", state="LIVE")


def test_reconciler_mark_uses_store(tmp_live_dir: Path):
    """`session_reconciler._mark_session_ended` should route through the store."""
    live_session_store.write_state("sess-r", state="LIVE", cwd="/tmp")

    from services.session_reconciler import _mark_session_ended

    # _mark_session_ended derives the session_id from state_data (or the
    # filename stem) and calls live_session_store.mark_ended.
    state_file = tmp_live_dir / "sess-r.json"
    with patch("services.session_reconciler.live_session_store.mark_ended") as mock_ended:
        _mark_session_ended(state_file, {"session_id": "sess-r"}, end_reason="x")
        mock_ended.assert_called_once_with("sess-r", end_reason="x", last_hook="Reconciler")


# ---------------------------------------------------------------------------
# reap_dead_sessions
# ---------------------------------------------------------------------------


def _iso_ago(seconds: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat()


def _write_raw(live_dir: Path, name: str, **fields) -> Path:
    path = live_dir / f"{name}.json"
    path.write_text(json.dumps(fields))
    return path


def _mock_liveness(monkeypatch, alive: bool, started_at: datetime | None = None):
    """The reaper defers its import, so patch the source module attributes."""
    from services import terminal_focus

    monkeypatch.setattr(terminal_focus, "pid_is_live_claude", lambda pid: alive)
    monkeypatch.setattr(terminal_focus, "pid_started_at", lambda pid: started_at)


def test_reap_ends_nonterminal_sessions_with_dead_pid(tmp_live_dir: Path, monkeypatch):
    _mock_liveness(monkeypatch, alive=False)
    for state in ("LIVE", "WAITING", "STOPPED", "STALE", "STARTING", "INTERRUPTED"):
        _write_raw(
            tmp_live_dir,
            f"dead-{state.lower()}",
            session_id=f"dead-{state.lower()}",
            state=state,
            updated_at=_iso_ago(300),
            terminal={"pid": 4242},
        )

    assert live_session_store.reap_dead_sessions() == 6
    for state in ("LIVE", "WAITING", "STOPPED", "STALE", "STARTING", "INTERRUPTED"):
        data = json.loads((tmp_live_dir / f"dead-{state.lower()}.json").read_text())
        assert data["state"] == "ENDED"
        assert data["end_reason"] == "process_died"
        assert data["last_hook"] == "Reaper"


def test_reap_spares_live_pid_and_ended_files(tmp_live_dir: Path, monkeypatch):
    _mock_liveness(monkeypatch, alive=True)
    _write_raw(
        tmp_live_dir,
        "alive",
        session_id="alive",
        state="LIVE",
        updated_at=_iso_ago(300),
        terminal={"pid": 4242},
    )
    _write_raw(
        tmp_live_dir,
        "done",
        session_id="done",
        state="ENDED",
        updated_at=_iso_ago(9999),
        terminal={"pid": 4242},
    )
    assert live_session_store.reap_dead_sessions() == 0
    assert json.loads((tmp_live_dir / "alive.json").read_text())["state"] == "LIVE"
    assert json.loads((tmp_live_dir / "done.json").read_text())["state"] == "ENDED"


def test_reap_spares_freshly_written_files(tmp_live_dir: Path, monkeypatch):
    # A file younger than the min age is never reaped, even with a dead pid —
    # protects a just-started session from racing its own hook events.
    _mock_liveness(monkeypatch, alive=False)
    _write_raw(
        tmp_live_dir,
        "fresh",
        session_id="fresh",
        state="LIVE",
        updated_at=_iso_ago(5),
        terminal={"pid": 4242},
    )
    assert live_session_store.reap_dead_sessions() == 0


def test_reap_pidless_files_use_age_fallback(tmp_live_dir: Path, monkeypatch):
    def boom(pid):
        raise AssertionError("no pid probe for pid-less files")

    from services import terminal_focus

    monkeypatch.setattr(terminal_focus, "pid_is_live_claude", boom)
    _write_raw(
        tmp_live_dir,
        "ancient",
        session_id="ancient",
        state="STOPPED",
        updated_at=_iso_ago(25 * 3600),
    )
    _write_raw(
        tmp_live_dir,
        "recent",
        session_id="recent",
        state="STOPPED",
        updated_at=_iso_ago(3600),
    )
    assert live_session_store.reap_dead_sessions() == 1
    assert json.loads((tmp_live_dir / "ancient.json").read_text())["end_reason"] == "reaped_stale"
    assert json.loads((tmp_live_dir / "recent.json").read_text())["state"] == "STOPPED"


def test_reap_updates_legacy_slug_named_file_in_place(tmp_live_dir: Path, monkeypatch):
    # Legacy files are named by slug, not session_id; the reaper must update
    # that exact file rather than minting a session_id-named sibling.
    _mock_liveness(monkeypatch, alive=False)
    _write_raw(
        tmp_live_dir,
        "my-slug",
        session_id="uuid-123",
        state="STALE",
        updated_at=_iso_ago(300),
        terminal={"pid": 4242},
    )
    assert live_session_store.reap_dead_sessions() == 1
    assert json.loads((tmp_live_dir / "my-slug.json").read_text())["state"] == "ENDED"
    assert not (tmp_live_dir / "uuid-123.json").exists()


def test_reap_skips_malformed_files(tmp_live_dir: Path, monkeypatch):
    _mock_liveness(monkeypatch, alive=False)
    (tmp_live_dir / "garbage.json").write_text("{not json")
    _write_raw(tmp_live_dir, "no-ts", session_id="no-ts", state="LIVE")
    assert live_session_store.reap_dead_sessions() == 0


# ---------------------------------------------------------------------------
# purge_old_files — STARTING sessions with a live process
# ---------------------------------------------------------------------------


def test_purge_keeps_old_starting_with_live_pid(tmp_live_dir: Path, monkeypatch):
    _mock_liveness(monkeypatch, alive=True)
    _write_raw(
        tmp_live_dir,
        "waiting-at-prompt",
        session_id="waiting-at-prompt",
        state="STARTING",
        updated_at=_iso_ago(1200),
        terminal={"pid": 4242},
    )
    assert live_session_store.purge_old_files(starting_max_age_sec=600) == 0
    assert (tmp_live_dir / "waiting-at-prompt.json").exists()


def test_purge_deletes_old_starting_with_dead_pid(tmp_live_dir: Path, monkeypatch):
    _mock_liveness(monkeypatch, alive=False)
    _write_raw(
        tmp_live_dir,
        "gone",
        session_id="gone",
        state="STARTING",
        updated_at=_iso_ago(1200),
        terminal={"pid": 4242},
    )
    assert live_session_store.purge_old_files(starting_max_age_sec=600) == 1
    assert not (tmp_live_dir / "gone.json").exists()


def test_purge_deletes_old_starting_without_pid_and_never_probes(tmp_live_dir: Path, monkeypatch):
    def boom(pid):
        raise AssertionError("no pid probe for pid-less files")

    from services import terminal_focus

    monkeypatch.setattr(terminal_focus, "pid_is_live_claude", boom)
    _write_raw(
        tmp_live_dir,
        "legacy",
        session_id="legacy",
        state="STARTING",
        updated_at=_iso_ago(1200),
    )
    assert live_session_store.purge_old_files(starting_max_age_sec=600) == 1
    assert not (tmp_live_dir / "legacy.json").exists()


def test_purge_ended_with_live_pid_is_still_deleted(tmp_live_dir: Path, monkeypatch):
    _mock_liveness(monkeypatch, alive=True)
    _write_raw(
        tmp_live_dir,
        "done",
        session_id="done",
        state="ENDED",
        updated_at=_iso_ago(1200),
        terminal={"pid": 4242},
    )
    assert live_session_store.purge_old_files(ended_max_age_sec=600) == 1


# ---------------------------------------------------------------------------
# reap_dead_sessions — a live pid that was recycled onto another process
# ---------------------------------------------------------------------------


def _ago(seconds: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(seconds=seconds)


def _write_pid_session(live_dir: Path, *, captured_at: datetime | None, updated_ago: int = 300):
    terminal = {"pid": 4242}
    if captured_at is not None:
        terminal["captured_at"] = captured_at.isoformat()
    return _write_raw(
        live_dir,
        "sess",
        session_id="sess",
        state="LIVE",
        updated_at=_iso_ago(updated_ago),
        terminal=terminal,
    )


def test_reap_spares_live_pid_started_before_capture(tmp_live_dir: Path, monkeypatch):
    captured = _ago(3000)
    _mock_liveness(monkeypatch, alive=True, started_at=captured - timedelta(hours=1))
    _write_pid_session(tmp_live_dir, captured_at=captured)

    assert live_session_store.reap_dead_sessions() == 0
    assert json.loads((tmp_live_dir / "sess.json").read_text())["state"] == "LIVE"


def test_reap_ends_live_pid_started_after_capture_as_recycled(tmp_live_dir: Path, monkeypatch):
    captured = _ago(7200)
    _mock_liveness(monkeypatch, alive=True, started_at=captured + timedelta(hours=1))
    _write_pid_session(tmp_live_dir, captured_at=captured)

    assert live_session_store.reap_dead_sessions() == 1
    data = json.loads((tmp_live_dir / "sess.json").read_text())
    assert data["state"] == "ENDED"
    assert data["end_reason"] == "process_died"
    assert data["last_hook"] == "Reaper"


def test_reap_tolerates_clock_resolution_between_start_and_capture(tmp_live_dir: Path, monkeypatch):
    captured = _ago(3000)
    _mock_liveness(monkeypatch, alive=True, started_at=captured + timedelta(seconds=3))
    _write_pid_session(tmp_live_dir, captured_at=captured)

    assert live_session_store.reap_dead_sessions() == 0


def test_reap_uses_updated_at_when_captured_at_is_absent(tmp_live_dir: Path, monkeypatch):
    _mock_liveness(monkeypatch, alive=True, started_at=_ago(100))
    _write_pid_session(tmp_live_dir, captured_at=None, updated_ago=300)

    assert live_session_store.reap_dead_sessions() == 1
    assert json.loads((tmp_live_dir / "sess.json").read_text())["end_reason"] == "process_died"


def test_reap_spares_when_process_started_before_updated_at_and_no_captured_at(
    tmp_live_dir: Path, monkeypatch
):
    _mock_liveness(monkeypatch, alive=True, started_at=_ago(5000))
    _write_pid_session(tmp_live_dir, captured_at=None, updated_ago=300)

    assert live_session_store.reap_dead_sessions() == 0


def test_reap_spares_live_pid_when_start_time_is_unknown(tmp_live_dir: Path, monkeypatch):
    _mock_liveness(monkeypatch, alive=True, started_at=None)
    _write_pid_session(tmp_live_dir, captured_at=_ago(7200))

    assert live_session_store.reap_dead_sessions() == 0


def test_reap_ignores_unparseable_captured_at(tmp_live_dir: Path, monkeypatch):
    _mock_liveness(monkeypatch, alive=True, started_at=_ago(5000))
    path = _write_pid_session(tmp_live_dir, captured_at=None)
    data = json.loads(path.read_text())
    data["terminal"]["captured_at"] = "not-a-date"
    path.write_text(json.dumps(data))

    assert live_session_store.reap_dead_sessions() == 0


# ---------------------------------------------------------------------------
# an ended record holds no pending call
# ---------------------------------------------------------------------------

_STORED_CALL = {"name": "Bash", "input": {"command": "curl", "description": "Fetch the page"}}


def test_marking_a_record_ended_clears_the_pending_call(tmp_live_dir: Path, monkeypatch):
    live_session_store.write_state("sess-call", state="WAITING", pending_call=_STORED_CALL)
    live_session_store.mark_ended("sess-call", end_reason="session_handoff", last_hook="Reconciler")
    ended = json.loads((tmp_live_dir / "sess-call.json").read_text())
    assert ended["state"] == "ENDED"
    assert ended["pending_call"] is None
    assert "curl" not in json.dumps(ended)

    _mock_liveness(monkeypatch, alive=False)
    _write_raw(
        tmp_live_dir,
        "reaped",
        session_id="reaped",
        state="WAITING",
        updated_at=_iso_ago(300),
        terminal={"pid": 4242},
        pending_call=_STORED_CALL,
    )
    assert live_session_store.reap_dead_sessions() == 1
    reaped = json.loads((tmp_live_dir / "reaped.json").read_text())
    assert reaped["state"] == "ENDED"
    assert reaped["pending_call"] is None
    assert "curl" not in json.dumps(reaped)
