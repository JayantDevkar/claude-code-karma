"""A pending tool call as a short phrase; never a command line, a folder or other input."""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from typing import Any

MAX_PHRASE = 120
MAX_PROGRAM = 40
BYPASS_MODE = "bypassPermissions"

_SEP = " · "
_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
_PROGRAM = re.compile(r"[A-Za-z0-9._+-]+")
_PATH_SEP = re.compile(r"[\\/]")

_FILE_TOOLS = {
    "Read": ("file_path", "Reading"),
    "Edit": ("file_path", "Editing"),
    "Write": ("file_path", "Writing"),
    "NotebookEdit": ("notebook_path", "Editing"),
}


@dataclass(frozen=True)
class PendingCall:
    name: str
    kind: str  # "question" | "plan" | "agent" | "shell_bg" | "tool"
    phrase: str


def _cut(text: str, limit: int = MAX_PHRASE) -> str:
    return text[: max(limit, 0)]


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _using(name: str) -> str:
    return f"Using {_one_line(name) or 'a tool'}"


def call_kind(name: str, tool_input: Any) -> str:
    """What sort of call this is; any input that is not a dict is a plain tool call."""
    if not isinstance(name, str) or not isinstance(tool_input, dict):
        return "tool"
    if name == "AskUserQuestion":
        return "question"
    if name == "ExitPlanMode":
        return "plan"
    if name in ("Agent", "Task"):
        return "agent"
    if name == "Bash" and tool_input.get("run_in_background") is True:
        return "shell_bg"
    return "tool"


def _text(value: Any) -> str:
    return _one_line(value) if isinstance(value, str) else ""


def _file_name(value: Any) -> str:
    return _PATH_SEP.split(value)[-1].strip() if isinstance(value, str) else ""


def _left_open(word: str) -> bool:
    """A word that a substitution left open, so the rest of the command line is still its value."""
    return (
        word.count("(") != word.count(")")
        or word.count("{") != word.count("}")
        or word.count("`") % 2 == 1
    )


def _program(command: str) -> str:
    try:
        words = shlex.split(command, posix=True)
    except ValueError:
        return "a command"
    while words and (words[0].rsplit("/", 1)[-1] == "env" or _ASSIGNMENT.match(words[0])):
        if _ASSIGNMENT.match(words[0]) and _left_open(words[0]):
            return "a command"
        words.pop(0)
    if not words:
        return "a command"
    program = words[0].rsplit("/", 1)[-1]
    if words[0].startswith("-") or program.startswith("-") or len(program) > MAX_PROGRAM:
        return "a command"
    return program if _PROGRAM.fullmatch(program) else "a command"


def _bash_phrase(tool_input: dict) -> str:
    command = tool_input.get("command")
    if not isinstance(command, str):
        return ""
    program = _program(command)
    description = _cut(_text(tool_input.get("description")), MAX_PHRASE - len(_SEP) - len(program))
    return f"{description.rstrip()}{_SEP}{program}" if description.strip() else f"Running {program}"


def _phrase(name: str, tool_input: Any) -> str:
    if not isinstance(tool_input, dict):
        return ""
    if name == "AskUserQuestion":
        questions = tool_input.get("questions")
        first = questions[0] if isinstance(questions, list) and questions else None
        return _text(first.get("question")) if isinstance(first, dict) else ""
    if name == "ExitPlanMode":
        return "a plan for you to approve"
    if name == "Bash":
        return _bash_phrase(tool_input)
    if name in _FILE_TOOLS:
        key, verb = _FILE_TOOLS[name]
        file_name = _file_name(tool_input.get(key))
        return f"{verb} {file_name}" if file_name else ""
    return ""


def phrase_for(name: str, tool_input: Any) -> str:
    """The words for one call, at most 120 characters; never raises."""
    tool = name if isinstance(name, str) else ""
    try:
        text = _phrase(tool, tool_input)
    except Exception:  # an odd shape must never take the live feed down
        text = ""
    return _cut(_one_line(text) or _using(tool))


def stored_call_wait(raw_state: Any, pending_call: Any) -> tuple[str, str] | None:
    """The (kind, words) of the call the hook recorded for a WAITING record; None to read the transcript."""
    if raw_state != "WAITING" or not isinstance(pending_call, dict):
        return None
    name = pending_call.get("name")
    if not isinstance(name, str) or not name:
        return None
    tool_input = pending_call.get("input")
    kind = call_kind(name, tool_input)
    return (kind if kind in ("question", "plan") else "permission"), phrase_for(name, tool_input)


def waiting_kind(calls: list[PendingCall], permission_mode: Any = None) -> str:
    """Why a session is stopped: a question, a plan, or a permission; in bypass mode only a dialog stops it."""
    kinds = {call.kind for call in calls}
    if "question" in kinds:
        return "question"
    if "plan" in kinds:
        return "plan"
    return "question" if permission_mode == BYPASS_MODE else "permission"
