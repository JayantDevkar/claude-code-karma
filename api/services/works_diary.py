"""What a Work's sessions did and left behind, read from `local-agent diary` and never raising."""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import threading
import time
from typing import Any, Callable, Optional

from pydantic import BaseModel, ConfigDict

from services.works_record import WORK_KEY_RE

logger = logging.getLogger(__name__)

COMMAND_TIMEOUT = 10
CACHE_SECONDS = 60
MAX_TEXT = 160
MAX_DONE = 200
# Fact kinds served in `done`; every other kind can hold typed text or a full command line
DONE_KINDS = frozenset({"commit", "push", "pr_open", "pr_merge", "dev", "test"})
LAST_KINDS = frozenset({"commit", "push", "pr_open", "pr_merge"})

_PATH_SEP = re.compile(r"[\\/]")


class DiaryLeft(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: str = ""
    what: str = ""
    remedy: str = ""


class DiaryFact(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: str = ""
    at: str = ""
    text: str = ""
    ok: Optional[bool] = None
    # An http(s) link or ""
    url: str = ""


class WorkDiary(BaseModel):
    model_config = ConfigDict(frozen=True)

    # False when the diary could not be read; `reason` says why
    read: bool = False
    reason: str = ""
    flags: list[str] = []
    left: list[DiaryLeft] = []
    # Newest first
    done: list[DiaryFact] = []
    last: Optional[DiaryFact] = None


DiaryRunner = Callable[[list[str]], subprocess.CompletedProcess]


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=COMMAND_TIMEOUT,
        stdin=subprocess.DEVNULL,
        env=os.environ.copy(),
    )


def _cut(text: str) -> str:
    return text[:MAX_TEXT]


def _written(value: Any) -> str:
    """A text as the record wrote it, cut; "" for anything that is not text."""
    return _cut(value) if isinstance(value, str) else ""


def _word(value: Any) -> str:
    """A short piece of a sentence: one line, or "" for anything that is not text."""
    return " ".join(value.split()) if isinstance(value, str) else ""


def _folder_name(cwd: Any) -> str:
    return _PATH_SEP.split(_word(cwd).rstrip("\\/"))[-1]


def _link(value: Any) -> str:
    """A link only when it is http(s), has no space or control character and is not cut."""
    if not isinstance(value, str) or not value.startswith(("http://", "https://")):
        return ""
    if len(value) > MAX_TEXT or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value):
        return ""
    return value


def _sentence(kind: str, detail: dict[str, Any]) -> str:
    if kind == "commit":
        folder = _folder_name(detail.get("cwd"))
        return f"Committed in {folder}" if folder else "Committed"
    if kind == "push":
        branch = _word(detail.get("branch"))
        return f"Pushed {branch}" if branch else "Pushed"
    if kind == "pr_open":
        return "Opened a pull request"
    if kind == "pr_merge":
        number = detail.get("number")
        if isinstance(number, int) and not isinstance(number, bool):
            return f"Merged pull request {number}"
        return "Merged a pull request"
    if kind == "dev":
        step, env = _word(detail.get("step")), _word(detail.get("env"))
        if step and env:
            return f"{step} on {env}"
        return step or (f"Dev step on {env}" if env else "Dev step")
    tool = _word(detail.get("tool"))
    return f"Ran the tests ({tool})" if tool else "Ran the tests"


def _fact(raw: Any) -> Optional[DiaryFact]:
    if not isinstance(raw, dict) or raw.get("kind") not in DONE_KINDS:
        return None
    detail = raw.get("detail")
    if not isinstance(detail, dict):
        return None
    kind = raw["kind"]
    ok = raw.get("ok")
    return DiaryFact(
        kind=kind,
        at=_written(raw.get("at")),
        text=_cut(_sentence(kind, detail)),
        ok=ok if isinstance(ok, bool) else None,
        url=_link(detail.get("url")) if kind == "pr_open" else "",
    )


def _flag(raw: Any) -> Optional[str]:
    text = raw.get("text") if isinstance(raw, dict) else None
    return _written(text) if isinstance(text, str) and text.strip() else None


def _left(raw: Any) -> Optional[DiaryLeft]:
    if not isinstance(raw, dict):
        return None
    what = raw.get("what")
    if not isinstance(what, str) or not what.strip():
        return None
    return DiaryLeft(
        kind=_written(raw.get("kind")), what=_cut(what), remedy=_written(raw.get("remedy"))
    )


def _guarded(read_one: Callable[[Any], Any], raw: Any) -> Any:
    try:
        return read_one(raw)
    except Exception as e:
        logger.warning("Diary: skipped an entry that could not be read: %s", e)
        return None


def _entries(raw: Any) -> list[Any]:
    return raw if isinstance(raw, list) else []


def _parse(data: dict[str, Any]) -> WorkDiary:
    done: list[DiaryFact] = []
    last: Optional[DiaryFact] = None
    # The record lists facts oldest first
    for raw in reversed(_entries(data.get("facts"))):
        if len(done) >= MAX_DONE and last is not None:
            break
        fact = _guarded(_fact, raw)
        if fact is None:
            continue
        if last is None and fact.kind in LAST_KINDS:
            last = fact
        if len(done) < MAX_DONE:
            done.append(fact)
    flags = [t for t in (_guarded(_flag, r) for r in _entries(data.get("flags"))) if t is not None]
    left = [e for e in (_guarded(_left, r) for r in _entries(data.get("left"))) if e is not None]
    return WorkDiary(read=True, flags=flags, left=left, done=done, last=last)


def _unread(reason: str) -> WorkDiary:
    return WorkDiary(read=False, reason=reason)


def _fetch(key: str, binary: Optional[str], run: Optional[DiaryRunner]) -> WorkDiary:
    if not binary:
        return _unread("local-agent is not installed, so the diary is not shown.")
    cmd = [binary, "diary", "--json", "--left", "--", key]
    try:
        proc = (run or _run)(cmd)
    except subprocess.TimeoutExpired:
        return _unread(f"local-agent diary took over {COMMAND_TIMEOUT} s.")
    except Exception as e:
        logger.warning("Diary: could not run local-agent for %s: %s", key, e)
        return _unread("local-agent diary could not be run.")
    if proc.returncode != 0:
        stderr = proc.stderr if isinstance(proc.stderr, str) else ""
        logger.debug("Diary: local-agent exited %s for %s: %s", proc.returncode, key, stderr[:200])
        if "invalid choice" in stderr:
            return _unread("This local-agent cannot print a diary yet. Update it to see one.")
        return _unread(f"local-agent diary exited with code {proc.returncode}.")
    try:
        data = json.loads(proc.stdout or "")
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        return _unread("local-agent diary did not print a JSON object.")
    try:
        return _parse(data)
    except Exception as e:
        logger.warning("Diary: could not read the answer for %s: %s", key, e)
        return _unread("local-agent diary printed something that could not be read.")


# The monotonic time each answer was asked for, with the answer; failures are kept too
_cache: dict[str, tuple[float, WorkDiary]] = {}
_locks: dict[str, threading.Lock] = {}


def _fresh(cached: tuple[float, WorkDiary]) -> bool:
    return time.monotonic() - cached[0] < CACHE_SECONDS


def read_diary(
    key: str, binary: Optional[str], refresh: bool = False, run: Optional[DiaryRunner] = None
) -> WorkDiary:
    """The diary of one Work; raises ValueError only for a key that is not a Work key."""
    if not isinstance(key, str) or not WORK_KEY_RE.fullmatch(key):
        raise ValueError("not a Work key")
    arrived = time.monotonic()
    cached = _cache.get(key)
    if cached and not refresh and _fresh(cached):
        return cached[1]
    # One caller per key runs the command; the others wait and take its answer
    with _locks.setdefault(key, threading.Lock()):
        cached = _cache.get(key)
        # A refresh takes only an answer whose run started after it arrived
        if cached and (cached[0] >= arrived if refresh else _fresh(cached)):
            return cached[1]
        asked_at = time.monotonic()
        diary = _fetch(key, binary, run)
        _cache[key] = (asked_at, diary)
        return diary
