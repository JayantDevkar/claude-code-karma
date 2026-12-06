"""
Live session reconciler — detects and resolves stuck live sessions.

When Claude Code hands off to a new session, the parent session no longer fires
a SessionEnd hook. This leaves the parent's live session state stuck at LIVE.

This background task periodically checks for stuck sessions. A session with a
captured claude pid is only ended when another non-ended session on the same
pid had its terminal captured later; legacy pid-less sessions fall back to
looking for newer JSONL files in the same project directory.
"""

import asyncio
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from models.live_session import LiveSessionState, list_live_session_files
from services import live_session_store

logger = logging.getLogger(__name__)

_LEGACY_STATES = ("LIVE", "STOPPED", "STALE", "STARTING")
_PID_STATES = ("LIVE", "WAITING", "STOPPED", "STALE", "STARTING", "INTERRUPTED")


def _get_session_mtime(transcript_path: str) -> Optional[float]:
    """Get mtime of a session's JSONL file. Returns None if file doesn't exist."""
    try:
        return Path(transcript_path).expanduser().stat().st_mtime
    except (OSError, ValueError):
        return None


def _has_newer_jsonl(project_dir: Path, session_mtime: float, own_stem: str) -> bool:
    """Check if any non-subagent JSONL in project_dir has a newer mtime."""
    try:
        for f in project_dir.glob("*.jsonl"):
            # Skip subagent files and our own file
            if f.name.startswith("agent-") or f.stem == own_stem:
                continue
            try:
                if f.stat().st_mtime > session_mtime:
                    return True
            except OSError:
                continue
    except OSError:
        pass
    return False


def _mark_session_ended(
    state_file: Path, state_data: dict, end_reason: str = "session_handoff"
) -> None:
    """Update a state file to mark the session as ENDED via reconciler.

    Routes through ``live_session_store`` so the write contends for the
    fcntl lock with every other writer (hook scripts, router cleanup).
    """
    session_id = state_data.get("session_id") or state_file.stem
    live_session_store.mark_ended(
        session_id,
        end_reason=end_reason,
        last_hook="Reconciler",
    )


def _capture_stamp(data: dict) -> Optional[datetime]:
    """When the session's terminal was captured; ``started_at`` for files without ``captured_at``."""
    return live_session_store._terminal_captured_at(data) or live_session_store._parse_timestamp(
        data.get("started_at")
    )


def _latest_capture_by_pid(state_files: list[Path]) -> dict:
    """Map each claude pid to the latest capture stamp among its non-ENDED state files."""
    latest: dict = {}
    for state_file in state_files:
        try:
            with open(state_file, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict) or data.get("state") == "ENDED":
            continue
        pid = live_session_store._terminal_pid(data)
        ts = _capture_stamp(data)
        if pid and ts is not None and (pid not in latest or ts > latest[pid]):
            latest[pid] = ts
    return latest


def _reconcile_once(idle_threshold: int) -> int:
    """
    Run one reconciliation pass. Returns count of sessions reconciled.

    This is a synchronous function meant to be called via asyncio.to_thread().
    """
    reconciled = 0
    state_files = list_live_session_files()
    latest_by_pid = _latest_capture_by_pid(state_files)

    for state_file in state_files:
        try:
            # Load raw JSON (we need to write it back, so keep as dict)
            with open(state_file, "r", encoding="utf-8") as f:
                state_data = json.load(f)

            state = state_data.get("state", "")
            pid = live_session_store._terminal_pid(state_data)
            if state not in (_PID_STATES if pid else _LEGACY_STATES):
                continue

            # Check idle time
            session = LiveSessionState.from_file(state_file)
            if session.idle_seconds < idle_threshold:
                continue

            # A pid is direct evidence: only a later-captured non-ended session on it ends this one
            if pid:
                own_ts = _capture_stamp(state_data)
                latest = latest_by_pid.get(pid)
                if own_ts is not None and latest is not None and latest > own_ts:
                    logger.info(
                        "Reconciler: ended session %s (idle %ds, superseded on pid %s)",
                        state_data.get("slug") or state_data.get("session_id", "unknown"),
                        int(session.idle_seconds),
                        pid,
                    )
                    _mark_session_ended(state_file, state_data)
                    reconciled += 1
                continue

            # Get transcript path and derive project dir
            transcript_path = state_data.get("transcript_path", "")

            # STARTING sessions may have empty/missing transcript_path —
            # if stuck past threshold, end them directly before transcript checks
            if not transcript_path:
                if state == "STARTING":
                    slug = state_data.get("slug") or state_data.get("session_id", "unknown")
                    logger.info(
                        "Reconciler: ended stuck starting session %s (idle %ds, no transcript path)",
                        slug,
                        int(session.idle_seconds),
                    )
                    _mark_session_ended(state_file, state_data, end_reason="stuck_starting")
                    reconciled += 1
                continue

            transcript = Path(transcript_path).expanduser()
            project_dir = transcript.parent

            if not project_dir.is_dir():
                continue

            # Get session's own mtime
            session_mtime = _get_session_mtime(transcript_path)
            if session_mtime is None:
                # STARTING sessions may not have a transcript yet —
                # if stuck past threshold, end them directly
                # (idle_seconds >= idle_threshold is guaranteed by the early-continue above)
                if state == "STARTING":
                    slug = state_data.get("slug") or state_data.get("session_id", "unknown")
                    logger.info(
                        "Reconciler: ended stuck starting session %s (idle %ds, no transcript)",
                        slug,
                        int(session.idle_seconds),
                    )
                    _mark_session_ended(state_file, state_data, end_reason="stuck_starting")
                    reconciled += 1
                continue

            # Check for newer JSONL in same project directory
            if _has_newer_jsonl(project_dir, session_mtime, transcript.stem):
                slug = state_data.get("slug") or state_data.get("session_id", "unknown")
                idle_secs = int(session.idle_seconds)
                logger.info(
                    "Reconciler: ended session %s (idle %ds, replaced by newer JSONL)",
                    slug,
                    idle_secs,
                )
                _mark_session_ended(state_file, state_data)
                reconciled += 1

        except (json.JSONDecodeError, ValueError, KeyError, OSError) as e:
            logger.warning("Reconciler: error processing %s: %s", state_file.name, e)
            continue

    return reconciled


async def run_session_reconciler(check_interval: int = 60, idle_threshold: int = 120) -> None:
    """
    Background task that periodically reconciles stuck live sessions.

    Args:
        check_interval: Seconds between reconciliation checks.
        idle_threshold: Seconds of idle before considering a session for reconciliation.
    """
    logger.info(
        "Session reconciler running (interval=%ds, threshold=%ds)",
        check_interval,
        idle_threshold,
    )

    purge_every_n = max(1, 300 // max(1, check_interval))  # ~every 5 minutes
    tick = 0
    while True:
        try:
            await asyncio.sleep(check_interval)
            count = await asyncio.to_thread(_reconcile_once, idle_threshold)
            if count > 0:
                logger.info("Reconciler: ended %d stuck session(s)", count)

            try:
                reaped = await asyncio.to_thread(live_session_store.reap_dead_sessions)
                if reaped:
                    logger.info("Reconciler: reaped %d dead session(s)", reaped)
            except Exception as e:  # noqa: BLE001 - best-effort reap
                logger.warning("Reconciler: reap_dead_sessions error: %s", e)

            tick += 1
            if tick % purge_every_n == 0:
                try:
                    purged = await asyncio.to_thread(live_session_store.purge_old_files)
                    if purged:
                        logger.info("Reconciler: purged %d stale state file(s)", purged)
                except Exception as e:  # noqa: BLE001 - best-effort purge
                    logger.warning("Reconciler: purge_old_files error: %s", e)
        except asyncio.CancelledError:
            logger.info("Session reconciler stopped")
            return
        except Exception as e:
            logger.error("Reconciler error: %s", e)
            # Continue running despite errors
