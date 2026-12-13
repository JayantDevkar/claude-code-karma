"""Where a session worked: the folder its transcript or live record names.

Shared by the resume endpoint (routers/sessions.py) and the Works view, which
shows the last lead's folder before offering to continue its Work.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Optional

from config import settings

logger = logging.getLogger(__name__)

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

_CACHE_SIZE = 512
_remembered: OrderedDict[str, str] = OrderedDict()
_remembered_lock = threading.Lock()


def find_session_files(uuid_prefix: str) -> list[tuple[Path, str]]:
    """All session JSONLs whose uuid starts with ``uuid_prefix``.

    Returns (jsonl_path, project_encoded_name) pairs. The prefix is validated
    by the caller, so it is safe to embed in a glob pattern.
    """
    from services.session_roots import get_remote_dirs
    from utils import is_encoded_project_dir

    projects_dir = settings.projects_dir
    matches: list[tuple[Path, str]] = []
    for encoded_dir in projects_dir.iterdir() if projects_dir.exists() else ():
        if not encoded_dir.is_dir() or not is_encoded_project_dir(encoded_dir.name):
            continue
        exact = encoded_dir / f"{uuid_prefix}.jsonl"
        if exact.exists():
            return [(exact, encoded_dir.name)]
        for jsonl in encoded_dir.glob(f"{uuid_prefix}*.jsonl"):
            if not jsonl.name.startswith("agent-"):
                matches.append((jsonl, encoded_dir.name))
    # Synced copies from other machines, attributed to their canonical project
    seen = {(name, p.stem) for p, name in matches}
    for rd in get_remote_dirs():
        exact = rd.path / f"{uuid_prefix}.jsonl"
        if exact.exists():
            # Same rule as the local loop: an exact id is unambiguous, prefix hits are moot
            return [(exact, rd.canonical)]
        for jsonl in rd.path.glob(f"{uuid_prefix}*.jsonl"):
            if not jsonl.name.startswith("agent-") and (rd.canonical, jsonl.stem) not in seen:
                seen.add((rd.canonical, jsonl.stem))
                matches.append((jsonl, rd.canonical))
    return matches


def session_cwd(jsonl_path: Path) -> Optional[str]:
    """The session's working directory, from the JSONL's own cwd field.

    Per-session cwd beats the project-level decoded path: worktree sessions
    live under the main project's encoded dir but ran elsewhere.
    """
    try:
        with open(jsonl_path, "r", encoding="utf-8") as f:
            for i, line in enumerate(f):
                if i > 50:
                    break
                try:
                    cwd = json.loads(line).get("cwd")
                except (json.JSONDecodeError, AttributeError):
                    continue
                if isinstance(cwd, str) and Path(cwd).is_absolute():
                    return cwd
    except (OSError, UnicodeDecodeError):
        pass
    return None


def _remember(session_id: str, folder: str) -> None:
    with _remembered_lock:
        _remembered[session_id] = folder
        _remembered.move_to_end(session_id)
        while len(_remembered) > _CACHE_SIZE:
            _remembered.popitem(last=False)


def forget_folders() -> None:
    """Empty the per-session memory (tests)."""
    with _remembered_lock:
        _remembered.clear()


def _folder_of(session_id: str) -> str:
    session_id = session_id.lower()
    if not UUID_RE.fullmatch(session_id):
        return ""
    with _remembered_lock:
        known = _remembered.get(session_id)
    if known:
        return known

    from models.live_session import load_live_session
    from services.session_roots import machine_for_path

    matches = find_session_files(session_id)
    if matches:
        jsonl_path = matches[0][0]
        if machine_for_path(jsonl_path):
            return ""
        folder = session_cwd(jsonl_path)
        if folder:
            _remember(session_id, folder)
            return folder
    state = load_live_session(session_id)
    return state.cwd if state and isinstance(state.cwd, str) else ""


def lead_folder(session_id: str) -> str:
    """The folder a session worked in, or "" when it is not known; never raises.

    The transcript's own folder first (a worktree session opens in its worktree),
    then the live record. The project-path fallback resume has is left out: it
    reads session files. Only a transcript hit is remembered. Never a relative path.
    """
    try:
        folder = _folder_of(session_id)
        return folder if os.path.isabs(folder) else ""
    except Exception as e:
        logger.debug("Session folder lookup failed: %s", e)
        return ""
