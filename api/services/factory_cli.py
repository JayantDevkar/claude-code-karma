"""The one place a child process is started for the factory view: fixed shapes, always with a limit."""

from __future__ import annotations

import atexit
import logging
import os
import re
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable, NamedTuple, Optional

from services.works_record import WORK_KEY_RE

logger = logging.getLogger(__name__)

REPO_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*/[A-Za-z0-9._-]+")
GH_FIELDS = "isDraft,state,reviewDecision,mergedAt"

_NUMBER_RE = re.compile(r"[0-9]+")
_SESSION_VARS = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_PID")
_BINARIES = ("factory", "gh", "claude")
_REAP_SECONDS = 2

_running: set[subprocess.Popen] = set()
_running_lock = threading.Lock()


class Ran(NamedTuple):
    ok: bool
    code: int
    out: str
    why: str
    took: float


Runner = Callable[[list[str], float], Ran]


def find_bin(name: str) -> Optional[str]:
    """PATH first, then the install dirs a bare launchd PATH leaves out."""
    found = shutil.which(name)
    if found:
        return found
    home = Path.home()
    for directory in (
        home / ".local" / "bin",
        home / ".claude" / "local",
        Path("/opt/homebrew/bin"),
        Path("/usr/local/bin"),
    ):
        candidate = directory / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def child_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in _SESSION_VARS}
    env["GH_PROMPT_DISABLED"] = "1"
    folders = [str(Path(found).parent) for found in map(find_bin, _BINARIES) if found]
    path = env.get("PATH", os.defpath).split(os.pathsep)
    env["PATH"] = os.pathsep.join(dict.fromkeys(folders + path))
    return env


def allowed(cmd: list[str]) -> bool:
    """True only when the binary's name and the whole argument list match one known shape."""
    if not cmd:
        return False
    name, args = Path(cmd[0]).name, cmd[1:]
    if name == "factory":
        if args in (["board", "--json"], ["manager", "--find"]):
            return True
        return args[:-1] == ["diary", "--json", "--"] and bool(WORK_KEY_RE.fullmatch(args[-1]))
    if name == "gh" and len(args) == 7:
        number, repo = args[2], args[4]
        return (
            args == ["pr", "view", number, "-R", repo, "--json", GH_FIELDS]
            and bool(_NUMBER_RE.fullmatch(number))
            and bool(REPO_RE.fullmatch(repo))
        )
    return False


def _kill_group(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        pass


def kill_children() -> None:
    """Kill the group of every child still running."""
    with _running_lock:
        for proc in _running:
            if proc.returncode is None:
                _kill_group(proc)


atexit.register(kill_children)


def run(cmd: list[str], limit: float) -> Ran:
    """Run one allowed command; raises only ValueError, for a command that is not allowed."""
    if not allowed(cmd):
        raise ValueError(f"command not allowed: {cmd!r}")
    started = time.monotonic()

    def ran(code: int, out: str, why: str) -> Ran:
        return Ran(not why, code, out, why, time.monotonic() - started)

    proc: Optional[subprocess.Popen] = None
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=Path.home(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            start_new_session=True,
            env=child_env(),
        )
        with _running_lock:
            _running.add(proc)
        try:
            out, _ = proc.communicate(timeout=limit)
        except subprocess.TimeoutExpired:
            _kill_group(proc)
            try:
                out, _ = proc.communicate(timeout=_REAP_SECONDS)
            except subprocess.TimeoutExpired:
                out = ""  # a child that left the group still holds the pipes
            code = proc.wait(timeout=_REAP_SECONDS)
            return ran(code, out, f"took over {limit:g} s")
        code = proc.returncode
        return ran(code, out, f"exited {code}" if code else "")
    except FileNotFoundError:
        return ran(-1, "", "not installed")
    except Exception as e:
        logger.warning("Could not run %s (%s)", Path(cmd[0]).name, e)
        return ran(-1, "", "could not run")
    finally:
        if proc is not None:
            if proc.returncode is None:
                _kill_group(proc)
            for pipe in (proc.stdout, proc.stderr):
                if pipe:
                    pipe.close()
            proc.poll()
            with _running_lock:
                _running.discard(proc)
