#!/usr/bin/env python3
"""
Live session state tracker for Claude Code Karma.

Writes session state to ``~/.claude_karma/live-sessions/{session_id}.json``
based on Claude Code hook events.

Session states:
- STARTING: Session started, waiting for first message
- LIVE: Session actively running (tool execution)
- WAITING: Claude needs user input (AskUserQuestion, permission dialog)
- STOPPED: Agent finished but session still open
- INTERRUPTED: Turn ended on an API error or usage limit (``stop_error`` says why)
- STALE: User has been idle for 60+ seconds
- ENDED: Session terminated

Hook → state mapping:
- SessionStart → STARTING (source=compact keeps the current state; STOPPED if none or ENDED)
- UserPromptSubmit → LIVE
- PostToolUse → LIVE
- Notification(permission_prompt | elicitation_dialog | elicitation_url_dialog) → WAITING
- Notification(idle_prompt) → STALE (unless already WAITING)
- PermissionRequest → the state stays as it is (WAITING comes from the Notification that follows);
  ``pending_call`` records the call the session is stopped on (see below)
- Stop (stop_hook_active=false) → STOPPED; running subagents absent from the payload's
  ``background_tasks`` (when it is a list) → interrupted; ``awaiting_background`` says
  whether any were still running (compact SessionStart and PermissionRequest keep it; others reset)
- Interrupt → STOPPED (unless INTERRUPTED or ENDED; ignored with agent_id)
- StopFailure → INTERRUPTED (with agent_id: that subagent → error instead)
- SubagentStop → subagent completed (no record and no agent_type, e.g. compaction → ignored)
- SessionEnd → ENDED (with end_reason; end_reason is None in every other state)

``pending_call`` is ``{"name": TOOL, "input": SMALL_DICT}``: a PermissionRequest's tool name
and a few safe parts of its input (a shell call's program name, never the command line; a
file's name, never its folder; a description; the first question's text). It is replaced by
every PermissionRequest and cleared by a PostToolUse of that tool, UserPromptSubmit, a Stop
that writes, Interrupt, a main-session StopFailure, SessionEnd, a SessionStart that is not a
compaction and an elicitation Notification. Everything else keeps it.

Files are always keyed by ``session_id``. The legacy slug-based filename
scheme was removed — Claude Code never emits a top-level ``slug`` field
outside SummaryMessage, so every state file on disk had ``slug=null``.
The ``slug`` field on the schema is preserved but never written by this
hook (older files with a populated slug remain readable).
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Collection, Dict, Optional

# Vendored captain-hook subset — self-contained, no /api or /captain-hook deps.
from _captain_hook_lite import parse_hook_event

# Platform-specific file locking
try:
    import fcntl

    HAS_FCNTL = True
except ImportError:
    HAS_FCNTL = False

try:
    import msvcrt
    import time

    HAS_MSVCRT = True
except ImportError:
    HAS_MSVCRT = False

LIVE_SESSIONS_DIR = Path.home() / ".claude_karma" / "live-sessions"
ERROR_LOG = LIVE_SESSIONS_DIR / ".errors.log"

# Notification types meaning "the user must answer something".
_WAITING_NOTIFICATIONS = frozenset(
    {"permission_prompt", "elicitation_dialog", "elicitation_url_dialog"}
)
# The ones that mean the session now waits on something other than a tool call.
_ELICITATION_NOTIFICATIONS = frozenset({"elicitation_dialog", "elicitation_url_dialog"})

# "Leave the stored call as it is": None is a real value, so it cannot be the default.
_KEEP: Any = object()

_MAX_CALL_NAME = 80
_MAX_CALL_TEXT = 120
_MAX_CALL_FILE = 200
_MAX_PROGRAM = 40
_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
_PROGRAM = re.compile(r"[A-Za-z0-9._+-]+")
_PATH_SEP = re.compile(r"[\\/]")


def _log_error(detail: str) -> None:
    """Append to a per-user error log. Best-effort: ignores write failures.

    Mirrors hooks/cron_state_capture.py so a hook failure stays debuggable
    without ever propagating to (and breaking) the Claude Code session.
    """
    try:
        LIVE_SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        with ERROR_LOG.open("a", encoding="utf-8") as fp:
            fp.write(f"{ts}\t{detail}\n")
    except OSError:
        pass


def resolve_git_root(cwd: str) -> Optional[str]:
    """Resolve the real git root from cwd.

    For worktrees, ``--show-toplevel`` returns the worktree root (not the
    main repo). We use ``--git-common-dir`` to find the shared .git
    directory, whose parent is the actual repository root.
    """
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel", "--git-common-dir"],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        if result.returncode != 0:
            return None

        lines = result.stdout.strip().splitlines()
        toplevel = lines[0]
        common_dir = lines[1] if len(lines) > 1 else None

        if common_dir:
            common_path = Path(common_dir)
            if not common_path.is_absolute():
                common_path = (Path(cwd) / common_path).resolve()
            real_root = str(common_path.parent)
            if real_root != toplevel:
                return real_root

        return toplevel
    except (subprocess.TimeoutExpired, OSError):
        pass
    return None


def _tty_of_pid(pid: Optional[int]) -> Optional[str]:
    """Resolve a process's controlling tty via ``ps``, e.g. '/dev/ttys006'."""
    if not pid:
        return None
    try:
        result = subprocess.run(
            ["ps", "-o", "tty=", "-p", str(pid)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        tty = result.stdout.strip()
        if result.returncode == 0 and tty and tty not in ("??", "-"):
            return tty if tty.startswith("/dev/") else f"/dev/{tty}"
    except (subprocess.SubprocessError, OSError):
        pass
    return None


def resolve_terminal() -> Dict[str, Any]:
    """Capture the terminal/pane a session is running in from the environment.

    Claude Code spawns hooks with the terminal's environment inherited, so
    the same env vars the user's shell sees are visible here. We record the
    identifiers the API later uses to raise the right window/pane:

    - ``TMUX`` / ``TMUX_PANE``   → running inside tmux (works on any OS)
    - ``TERM_PROGRAM`` / ``TERM_SESSION_ID`` → macOS terminal apps (osascript)
    - ``ITERM_SESSION_ID``       → iTerm2 tab/session UUID (survives pid death)
    - ``__CFBundleIdentifier``   → exact macOS app that spawned the shell
    - ``WINDOWID``               → Linux X11 window (xdotool/wmctrl)

    ``pid`` is the hook's parent — the live ``claude`` process. ``tty`` is
    that process's controlling terminal, resolved NOW while the process is
    alive; the API prefers it over a click-time pid→tty lookup so tab
    matching survives pid death and recycling. Inside tmux the tty is the
    tmux server's pty (not a GUI tab) — the API detects that via ``tmux``.
    ``captured_at`` stamps the resolution so the API can tell which of two
    state files sharing a pid had the latest SessionStart.
    All fields are best-effort; missing ones stay ``None``.
    """
    env = os.environ
    tmux_pane = env.get("TMUX_PANE") or None
    try:
        pid: Optional[int] = os.getppid()
    except OSError:
        pid = None
    return {
        "tmux": bool(env.get("TMUX")),
        "tmux_pane": tmux_pane,
        "term_program": env.get("TERM_PROGRAM") or None,
        "term_session_id": env.get("TERM_SESSION_ID") or None,
        "iterm_session_id": env.get("ITERM_SESSION_ID") or None,
        "bundle_id": env.get("__CFBundleIdentifier") or None,
        "window_id": env.get("WINDOWID") or None,
        "pid": pid,
        "tty": _tty_of_pid(pid),
        "captured_at": datetime.now(timezone.utc).isoformat(),
    }


def _terminal_for(existing_terminal: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Keep a current-format terminal dict; (re-)resolve legacy or missing ones."""
    if existing_terminal and "tty" in existing_terminal:
        return existing_terminal
    return resolve_terminal()


def write_state_atomic(path: Path, update_fn: Callable[[dict], dict]) -> None:
    """
    Atomically update state file with locking.

    Uses ``fcntl.LOCK_EX`` on Unix, ``msvcrt.locking`` on Windows.
    Falls back to read-modify-write without locking when neither is
    available (race conditions possible).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text("{}")

    if HAS_FCNTL:
        with open(path, "r+", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                try:
                    existing = json.load(f)
                except json.JSONDecodeError:
                    existing = {}

                updated = update_fn(existing)

                f.seek(0)
                json.dump(updated, f, indent=2, default=str)
                f.truncate()
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)
    elif HAS_MSVCRT:
        max_retries = 5
        for attempt in range(max_retries):
            try:
                with open(path, "r+", encoding="utf-8") as f:
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    try:
                        try:
                            existing = json.load(f)
                        except json.JSONDecodeError:
                            existing = {}

                        updated = update_fn(existing)

                        f.seek(0)
                        f.truncate()
                        json.dump(updated, f, indent=2, default=str)
                    finally:
                        f.seek(0)
                        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                break
            except OSError:
                if attempt < max_retries - 1:
                    time.sleep(0.1 * (attempt + 1))
                else:
                    raise
    else:
        try:
            with open(path, "r", encoding="utf-8") as f:
                existing = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            existing = {}
        updated = update_fn(existing)
        path.write_text(json.dumps(updated, indent=2, default=str))


def get_state_path(session_id: str) -> Path:
    """Return the canonical state-file path for a session."""
    return LIVE_SESSIONS_DIR / f"{session_id}.json"


def read_existing_state(session_id: str) -> tuple[Optional[Path], dict]:
    """Read the existing state file for a session, if any."""
    state_file = get_state_path(session_id)
    if state_file.exists():
        try:
            return state_file, json.loads(state_file.read_text())
        except (json.JSONDecodeError, OSError):
            pass
    return None, {}


def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def add_subagent(
    session_id: str,
    agent_id: str,
    agent_type: str,
) -> None:
    """Record a new running subagent on the session state."""
    now = datetime.now(timezone.utc).isoformat()

    existing_path, existing = read_existing_state(session_id)
    if not existing:
        # Session doesn't exist yet, wait for SessionStart.
        return

    target_path = existing_path or get_state_path(session_id)

    def update_fn(state: dict) -> dict:
        subagents = state.get("subagents", {})
        record = subagents.get(agent_id)
        if (
            isinstance(record, dict)
            and record.get("status") != "running"
            and record.get("started_at") is None
        ):
            # Its SubagentStop/StopFailure landed first: keep the finish, add the start.
            record["started_at"] = now
            if record.get("agent_type") in (None, "", "unknown"):
                record["agent_type"] = agent_type
        else:
            subagents[agent_id] = {
                "agent_id": agent_id,
                "agent_type": agent_type,
                "status": "running",
                "transcript_path": None,
                "started_at": now,
                "completed_at": None,
                "duration_ms": None,
            }
        state["subagents"] = subagents
        state["updated_at"] = now
        state["last_hook"] = "SubagentStart"
        return state

    write_state_atomic(target_path, update_fn)


def _stamp_finished(record: dict, status: str, now_dt: datetime) -> None:
    """Set ``status``/``completed_at`` and derive ``duration_ms`` (None without a valid start)."""
    record["status"] = status
    record["completed_at"] = now_dt.isoformat()
    started_dt = _parse_iso(record.get("started_at"))
    if started_dt is not None:
        record["duration_ms"] = int((now_dt - started_dt).total_seconds() * 1000)
    else:
        record["duration_ms"] = None


def _close_subagent(
    session_id: str,
    agent_id: str,
    status: str,
    hook_name: str,
    agent_transcript_path: Optional[str] = None,
    stop_error: Optional[Dict[str, Any]] = None,
    agent_type: Optional[str] = None,
) -> None:
    """Mark a subagent finished (``completed`` or ``error``).

    Fixes the always-0-duration bug: if SubagentStart was never seen for
    this agent (e.g. tracker started mid-flight), record ``started_at=None``
    and ``duration_ms=None`` instead of falling back to ``now`` (which would
    yield duration 0 once the start hook arrived). An ``error`` record stays ``error``.
    An unseen agent without an ``agent_type`` (internal, e.g. compaction) is skipped,
    unless it errored.
    """
    now_dt = datetime.now(timezone.utc)
    now = now_dt.isoformat()
    new_type = agent_type or ("unknown" if status == "error" else None)

    existing_path, existing = read_existing_state(session_id)
    if not existing:
        return
    known = existing.get("subagents")
    if new_type is None and not (isinstance(known, dict) and agent_id in known):
        return

    target_path = existing_path or get_state_path(session_id)

    def update_fn(state: dict) -> dict:
        subagents = state.get("subagents", {})
        record = subagents.get(agent_id)
        if record is None:
            if new_type is None:
                return state
            # SubagentStart was never observed for this agent — record the
            # completion but leave started_at/duration null instead of
            # creating a fake zero-duration entry.
            record = {
                "agent_id": agent_id,
                "agent_type": new_type,
                "status": status,
                "transcript_path": agent_transcript_path,
                "started_at": None,
                "completed_at": now,
                "duration_ms": None,
            }
            subagents[agent_id] = record
        elif record.get("status") != "error":
            _stamp_finished(record, status, now_dt)
            if agent_transcript_path:
                record["transcript_path"] = agent_transcript_path
        elif agent_transcript_path:
            record["transcript_path"] = agent_transcript_path
        if stop_error is not None:
            record["stop_error"] = stop_error
        state["subagents"] = subagents
        state["updated_at"] = now
        state["last_hook"] = hook_name
        return state

    write_state_atomic(target_path, update_fn)


def complete_subagent(
    session_id: str,
    agent_id: str,
    agent_transcript_path: Optional[str],
    agent_type: Optional[str] = None,
) -> None:
    """Mark a subagent as completed (SubagentStop)."""
    _close_subagent(
        session_id,
        agent_id,
        "completed",
        "SubagentStop",
        agent_transcript_path,
        agent_type=agent_type,
    )


def mark_subagent_error(
    session_id: str,
    agent_id: str,
    stop_error: Dict[str, Any],
    agent_type: Optional[str] = None,
) -> None:
    """Mark a subagent as ended by an API error (StopFailure with agent_id)."""
    _close_subagent(
        session_id,
        agent_id,
        "error",
        "StopFailure",
        stop_error=stop_error,
        agent_type=agent_type,
    )


def _running_subagent_ids(background_tasks: Any) -> Optional[set]:
    """Ids of running subagent tasks in a Stop payload; None when the list is absent."""
    if not isinstance(background_tasks, list):
        return None
    return {
        task["id"]
        for task in background_tasks
        if isinstance(task, dict)
        and task.get("type") == "subagent"
        and task.get("status") == "running"
        and isinstance(task.get("id"), str)
    }


def _stop_error(hook: Any) -> Dict[str, Any]:
    """Build the ``stop_error`` record from a StopFailure payload."""
    def text(name: str) -> Optional[str]:
        # Stored as text: the API types these as str and rejects the whole file otherwise.
        value = _get(hook, name)
        return None if value is None else str(value)

    code = text("error") or "unknown"
    return {
        # Kind names match the transcript-side detection (limit / api_error).
        "kind": "limit" if code == "rate_limit" else "api_error",
        "code": code,
        "details": text("error_details"),
        "message": text("last_assistant_message"),
        "at": datetime.now(timezone.utc).isoformat(),
    }


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _left_open(word: str) -> bool:
    """A word that a substitution left open, so the rest of the command line is still its value."""
    return (
        word.count("(") != word.count(")")
        or word.count("{") != word.count("}")
        or word.count("`") % 2 == 1
    )


def _program_name(command: str) -> str:
    """A shell command's program name, or ""; the API's ``_program`` rule (a test compares them)."""
    try:
        words = shlex.split(command, posix=True)
    except ValueError:
        return ""
    while words and (words[0].rsplit("/", 1)[-1] == "env" or _ASSIGNMENT.match(words[0])):
        if _ASSIGNMENT.match(words[0]) and _left_open(words[0]):
            return ""
        words.pop(0)
    if not words:
        return ""
    program = words[0].rsplit("/", 1)[-1]
    if words[0].startswith("-") or program.startswith("-") or len(program) > _MAX_PROGRAM:
        return ""
    return program if _PROGRAM.fullmatch(program) else ""


def _file_name(path: str) -> str:
    """The last part of a path, never a folder; cut to a short length."""
    return _PATH_SEP.split(path)[-1].strip()[:_MAX_CALL_FILE]


def _call_input(tool_input: Any) -> Dict[str, Any]:
    """The few safe parts of a tool's input; any other key or value type is left out."""
    if not isinstance(tool_input, dict):
        return {}
    kept: Dict[str, Any] = {}
    command = tool_input.get("command")
    if isinstance(command, str):
        kept["command"] = _program_name(command)
    description = tool_input.get("description")
    if isinstance(description, str):
        kept["description"] = _one_line(description)[:_MAX_CALL_TEXT]
    for key in ("file_path", "notebook_path"):
        path = tool_input.get(key)
        if isinstance(path, str):
            kept[key] = _file_name(path)
    background = tool_input.get("run_in_background")
    if isinstance(background, bool):
        kept["run_in_background"] = background
    questions = tool_input.get("questions")
    first = questions[0] if isinstance(questions, list) and questions else None
    if isinstance(first, dict) and isinstance(first.get("question"), str):
        kept["questions"] = [{"question": _one_line(first["question"])[:_MAX_CALL_TEXT]}]
    return kept


def _call_name(value: Any) -> Optional[str]:
    """A tool name as stored (cut to 80 characters); None unless it is a non-empty string."""
    return value[:_MAX_CALL_NAME] if isinstance(value, str) and value else None


def _pending_call(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The call a PermissionRequest is about, cut down to what is safe to keep; None if odd."""
    try:
        name = _call_name(data.get("tool_name"))
        if name is None:
            return None
        return {"name": name, "input": _call_input(data.get("tool_input"))}
    except Exception:  # noqa: BLE001 — an odd payload must not stop the record being written
        return None


def write_state(
    session_id: str,
    state: str,
    hook_data: Dict[str, Any],
    end_reason: Optional[str] = None,
    git_root: Optional[str] = None,
    source: Optional[str] = None,
    claude_model: Optional[str] = None,
    agent_type: Optional[str] = None,
    last_notification_message: Optional[str] = None,
    pending_permission_message: Optional[str] = None,
    terminal: Optional[Dict[str, Any]] = None,
    skip_if_current_state: Collection[str] = (),
    stop_error: Optional[Dict[str, Any]] = None,
    keep_current_state: bool = False,
    running_subagent_ids: Optional[Collection[str]] = None,
    pending_call: Any = _KEEP,
    clear_call_named: Optional[str] = None,
) -> None:
    """Write session state to disk under an exclusive lock.

    Files are always keyed by ``session_id``. Preserves ``started_at``,
    ``subagents``, and previously-resolved fields across updates.
    ``skip_if_current_state`` makes the write a no-op when the on-disk state
    is one of those states — checked inside the lock, so racing hooks can't
    interleave between a read and this write.
    ``keep_current_state`` keeps the on-disk state unless it is missing or
    ENDED, where ``state`` is the fallback. ``running_subagent_ids`` marks
    every other running subagent ``interrupted`` and sets ``awaiting_background``.
    ``pending_call`` replaces the stored call (None clears it); left at its default the
    stored call stays, unless ``clear_call_named`` is that call's name.
    """
    now = datetime.now(timezone.utc).isoformat()
    target_path = get_state_path(session_id)

    def update_fn(existing: dict) -> dict:
        if existing.get("state") in skip_if_current_state:
            return existing
        effective = state
        kept = False
        if keep_current_state:
            prior = existing.get("state")
            if prior and prior != "ENDED":
                effective, kept = prior, True
        # The end reason only lives while the session is ENDED.
        kept_end_reason = None
        if effective == "ENDED":
            kept_end_reason = end_reason if end_reason is not None else existing.get("end_reason")
        # NB: keep `slug` writable so legacy callers don't lose it, but we
        # never SET it here — the field stays whatever it was (usually None).
        new_data = {
            "session_id": session_id,
            "slug": existing.get("slug"),
            "state": effective,
            "cwd": hook_data.get("cwd", existing.get("cwd", "")),
            "transcript_path": hook_data.get(
                "transcript_path", existing.get("transcript_path", "")
            ),
            "permission_mode": hook_data.get(
                "permission_mode", existing.get("permission_mode", "default")
            ),
            "last_hook": hook_data.get("hook_event_name", ""),
            "updated_at": now,
            "started_at": existing.get("started_at", now),
            "end_reason": kept_end_reason,
            "git_root": git_root or existing.get("git_root"),
            "source": source or existing.get("source"),
            "claude_model": claude_model or existing.get("claude_model"),
            "agent_type": agent_type or existing.get("agent_type"),
            # Non-SessionStart events backfill legacy/missing captures via _terminal_for.
            "terminal": terminal or _terminal_for(existing.get("terminal")),
        }

        # Pending permission text is sticky until cleared by a non-WAITING transition.
        if pending_permission_message is not None:
            new_data["pending_permission_message"] = pending_permission_message
        elif effective == "WAITING":
            new_data["pending_permission_message"] = existing.get("pending_permission_message")
        else:
            # Leaving WAITING clears the pending message.
            new_data["pending_permission_message"] = None

        if last_notification_message is not None:
            new_data["last_notification_message"] = last_notification_message
        else:
            new_data["last_notification_message"] = existing.get("last_notification_message")

        if pending_call is not _KEEP:
            new_data["pending_call"] = pending_call
        else:
            stored = existing.get("pending_call")
            if not isinstance(stored, dict) or (
                clear_call_named is not None and stored.get("name") == clear_call_named
            ):
                stored = None
            new_data["pending_call"] = stored

        # Why the last turn failed: kept through ENDED, cleared once work resumes.
        if stop_error is not None:
            new_data["stop_error"] = stop_error
        elif effective in ("LIVE", "STOPPED"):
            new_data["stop_error"] = None
        else:
            new_data["stop_error"] = existing.get("stop_error")

        session_ids = existing.get("session_ids", [])
        if session_id not in session_ids:
            session_ids.append(session_id)
        new_data["session_ids"] = session_ids

        # Preserve subagents (parallel SubagentStart/Stop hooks may race with
        # SessionEnd; do not stomp the running list).
        subagents = existing.get("subagents", {})
        if running_subagent_ids is not None and isinstance(subagents, dict):
            now_dt = datetime.now(timezone.utc)
            for key, record in subagents.items():
                if not isinstance(record, dict) or record.get("status") != "running":
                    continue
                record_id = record.get("agent_id")
                if not isinstance(record_id, str):
                    record_id = key
                if record_id not in running_subagent_ids:
                    _stamp_finished(record, "interrupted", now_dt)
        new_data["subagents"] = subagents

        # Only a Stop with a background_tasks list sets this; a write that keeps the state keeps it.
        if running_subagent_ids is not None:
            new_data["awaiting_background"] = bool(running_subagent_ids)
        elif kept:
            new_data["awaiting_background"] = bool(existing.get("awaiting_background"))
        else:
            new_data["awaiting_background"] = False

        return new_data

    write_state_atomic(target_path, update_fn)


def _get(obj: Any, name: str, default: Any = None) -> Any:
    """Read a field from either a pydantic model or raw dict."""
    if obj is None:
        return default
    if hasattr(obj, name):
        val = getattr(obj, name, default)
        if val is not None:
            return val
    if isinstance(obj, dict):
        return obj.get(name, default)
    # Pydantic models with extra="allow" expose extras via model_extra.
    extra = getattr(obj, "model_extra", None)
    if isinstance(extra, dict) and name in extra:
        return extra[name]
    return default


def _text_field(obj: Any, name: str) -> Optional[str]:
    """A non-empty string field, else None (empty or junk values count as absent)."""
    value = _get(obj, name)
    return value if isinstance(value, str) and value else None


def _handle_event(data: Dict[str, Any]) -> None:
    """Dispatch a single parsed hook event to the matching state write."""
    if not isinstance(data, dict):
        return

    hook_name = data.get("hook_event_name")
    session_id = data.get("session_id")
    if not hook_name or not session_id:
        return

    # Prefer parsed/typed view; fall back to the raw dict if parsing fails so
    # a captain-hook schema drift never breaks live tracking.
    try:
        hook = parse_hook_event(data)
    except Exception:
        hook = data  # type: ignore[assignment]

    if hook_name == "SessionStart":
        cwd = _get(hook, "cwd", "") or ""
        git_root = resolve_git_root(cwd) if cwd else None
        source = _get(hook, "source")
        model = _get(hook, "model")
        agent_type = _get(hook, "agent_type")
        compact = source == "compact"
        write_state(
            session_id,
            "STOPPED" if compact else "STARTING",
            data,
            git_root=git_root,
            source=source,
            claude_model=model,
            agent_type=agent_type,
            terminal=resolve_terminal(),
            keep_current_state=compact,
            pending_call=_KEEP if compact else None,
        )

    elif hook_name == "UserPromptSubmit":
        write_state(session_id, "LIVE", data, pending_call=None)

    elif hook_name == "PostToolUse":
        # A straggling tool hook (e.g. a background subagent's) must not undo INTERRUPTED.
        write_state(
            session_id,
            "LIVE",
            data,
            skip_if_current_state=("INTERRUPTED",),
            clear_call_named=_call_name(data.get("tool_name")),
        )

    elif hook_name == "Notification":
        notification_type = _get(hook, "notification_type", "") or ""
        message = _get(hook, "message")
        if notification_type in _WAITING_NOTIFICATIONS:
            write_state(
                session_id,
                "WAITING",
                data,
                pending_permission_message=message,
                last_notification_message=message,
                # An elicitation waits on something other than the stored call.
                pending_call=None if notification_type in _ELICITATION_NOTIFICATIONS else _KEEP,
            )
        elif notification_type == "idle_prompt":
            # WAITING and INTERRUPTED outrank STALE; the check runs inside the write lock.
            write_state(
                session_id,
                "STALE",
                data,
                last_notification_message=message,
                skip_if_current_state=("WAITING", "INTERRUPTED"),
            )

    elif hook_name == "PermissionRequest":
        # Records the call only; WAITING comes from the Notification that follows.
        message = _get(hook, "message")
        write_state(
            session_id,
            "LIVE",
            data,
            pending_permission_message=message,
            last_notification_message=message,
            skip_if_current_state=("ENDED",),
            keep_current_state=True,
            pending_call=_pending_call(data),
        )

    elif hook_name == "Stop":
        # Only mark STOPPED if agent finished naturally (not forced continue).
        # A missing stop_hook_active field means no stop hook is running —
        # that's a natural stop, so the default must be False.
        if not _get(hook, "stop_hook_active", False):
            write_state(
                session_id,
                "STOPPED",
                data,
                running_subagent_ids=_running_subagent_ids(data.get("background_tasks")),
                pending_call=None,
            )

    elif hook_name == "Interrupt":
        # The payload's `source` is who interrupted, not the session source — don't store it.
        if not _get(hook, "agent_id"):
            write_state(
                session_id,
                "STOPPED",
                data,
                skip_if_current_state=("INTERRUPTED", "ENDED"),
                pending_call=None,
            )

    elif hook_name == "StopFailure":
        # Fires instead of Stop when the turn ends on an API error or limit.
        stop_error = _stop_error(hook)
        agent_id = _get(hook, "agent_id")
        if agent_id:
            mark_subagent_error(
                session_id, agent_id, stop_error, _text_field(hook, "agent_type")
            )
        else:
            write_state(session_id, "INTERRUPTED", data, stop_error=stop_error, pending_call=None)

    elif hook_name == "SubagentStart":
        agent_id = _get(hook, "agent_id")
        agent_type = _get(hook, "agent_type", "unknown") or "unknown"
        if agent_id:
            add_subagent(session_id, agent_id, agent_type)

    elif hook_name == "SubagentStop":
        agent_id = _get(hook, "agent_id")
        agent_transcript_path = _get(hook, "agent_transcript_path")
        if agent_id:
            complete_subagent(
                session_id, agent_id, agent_transcript_path, _text_field(hook, "agent_type")
            )

    elif hook_name == "SessionEnd":
        reason = _get(hook, "reason")
        write_state(session_id, "ENDED", data, end_reason=reason, pending_call=None)


def main() -> None:
    """Entry point — read hook JSON from stdin and update state.

    Never propagates an exception: any failure (bad stdin, lock/disk errors
    from write_state/add_subagent/etc.) is swallowed and logged so the hook
    always exits 0 and never surfaces as a Claude Code hook error. Mirrors
    the "hook must never propagate" contract in hooks/cron_state_capture.py.
    """
    try:
        try:
            data = json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace"))
        except json.JSONDecodeError:
            return
        _handle_event(data)
    except Exception:  # noqa: BLE001 — hook must never propagate
        _log_error(f"unexpected:\n{traceback.format_exc()}")
        return


if __name__ == "__main__":
    main()
