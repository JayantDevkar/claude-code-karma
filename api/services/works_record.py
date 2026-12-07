"""
Reads one Work as `local-agent work --json` prints it and puts it in karma's shape.

`normalize` is the only code that knows local-agent's field names. It maps them
onto karma's own names and a closed vocabulary, and it never raises on a dict:
an entry it cannot read is left out, and a line in the problems list says so.
"""

from __future__ import annotations

from typing import Any, Callable

STEP_KINDS = frozenset({"action", "decision", "approval", "merge", "message", "handoff", "check"})
STEP_STATES = frozenset({"proposed", "approved", "done", "proven"})
OWNER_KINDS = frozenset({"peer", "lead", "user"})
DECISION_KINDS = frozenset({"choice", "approval", "dev_action", "rule", "agreement", "design_call"})


class _Unreadable(Exception):
    """A value that is not the type its field needs."""


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    raise _Unreadable


def _number(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise _Unreadable


def _flag(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    raise _Unreadable


def _texts(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return list(value)
    raise _Unreadable


def _entry(raw: Any, schema: dict[str, Callable[[Any], Any]]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise _Unreadable
    return {name: coerce(raw.get(name)) for name, coerce in schema.items()}


def _entries(schema: dict[str, Callable[[Any], Any]]) -> Callable[[Any], list[dict[str, Any]]]:
    def coerce(value: Any) -> list[dict[str, Any]]:
        if value is None:
            return []
        if not isinstance(value, list):
            raise _Unreadable
        return [_entry(item, schema) for item in value]

    return coerce


def _of_text(names: str) -> dict[str, Callable[[Any], Any]]:
    return dict.fromkeys(names.split(), _text)


_BRIEF = _of_text("before after at")
_PART = {**_of_text("repo part"), "feeds": _entries(_of_text("repo label"))}
_TASK = {
    **_of_text(
        "id repo ticket asked_by asked_at replied_at title goal need outcome changed tests "
        "committed not_verified ready_for_you request reply"
    ),
    "cut": _flag,
}
_DECISION = {
    **_of_text("id kind who at repo ticket task question text replaces"),
    "files": _texts,
    "derived": _flag,
}
_STEP = {
    **_of_text(
        "id kind repo ticket to_repo owner state text evidence at added_at recipient draft "
        "approve_command"
    ),
    "after": _texts,
}
_DEV_LOG = _of_text("at repo text step tool")
_ROUTINE = {**_of_text("name state at on since"), "count": _number}


def _word(value: str, vocabulary: frozenset[str]) -> tuple[str, str]:
    """(word, ""), or ("other", the original) when the word is not in the vocabulary."""
    return (value, "") if value in vocabulary else ("other", value)


def _owner(value: str) -> tuple[str, str, str]:
    """(owner_kind, owner_name, raw_owner)."""
    if value in OWNER_KINDS:
        return value, "", ""
    if value.startswith("person:"):
        return "person", value[len("person:") :].strip() or "someone", ""
    return "other", "", value


def _task(entry: dict[str, Any]) -> dict[str, Any]:
    entry["answered_at"] = entry.pop("replied_at")
    entry["has_text"] = bool(entry["request"] or entry["reply"])
    return entry


def _decision(entry: dict[str, Any]) -> dict[str, Any]:
    entry["kind"], entry["raw_kind"] = _word(entry["kind"], DECISION_KINDS)
    return entry


def _step(entry: dict[str, Any]) -> dict[str, Any]:
    entry["kind"], entry["raw_kind"] = _word(entry["kind"], STEP_KINDS)
    entry["state"], entry["raw_state"] = _word(entry["state"], STEP_STATES)
    entry["owner_kind"], entry["owner_name"], entry["raw_owner"] = _owner(entry.pop("owner"))
    entry["command"] = entry.pop("approve_command")
    return entry


def _plural(count: int, noun: tuple[str, str]) -> str:
    return f"{count} {noun[0] if count == 1 else noun[1]}"


def _read_list(
    value: Any,
    label: str,
    noun: tuple[str, str],
    schema: dict[str, Callable[[Any], Any]],
    problems: list[str],
    shape: Callable[[dict[str, Any]], dict[str, Any]] = lambda entry: entry,
    keyed: bool = False,
) -> list[dict[str, Any]]:
    """The readable entries of a list; `keyed` entries need an id, and a repeated id is dropped."""
    if value is None:
        return []
    if not isinstance(value, list):
        problems.append(f"{label} in the record could not be read")
        return []
    kept: list[dict[str, Any]] = []
    seen: set[str] = set()
    unreadable = repeats = 0
    for item in value:
        try:
            entry = _entry(item, schema)
            if keyed and not entry["id"]:
                raise _Unreadable
        except _Unreadable:
            unreadable += 1
            continue
        if keyed:
            if entry["id"] in seen:
                repeats += 1
                continue
            seen.add(entry["id"])
        kept.append(shape(entry))
    if unreadable:
        problems.append(f"{_plural(unreadable, noun)} in the record could not be read")
    if repeats:
        verb = "repeats" if repeats == 1 else "repeat"
        problems.append(f"{_plural(repeats, noun)} in the record {verb} an id")
    return kept


def _brief(value: Any, problems: list[str]) -> dict[str, str] | None:
    if not value:
        return None
    try:
        return _entry(value, _BRIEF)
    except _Unreadable:
        problems.append("the brief in the record could not be read")
        return None


def _peer(peer: dict[str, Any], problems: list[str]) -> dict[str, Any]:
    """A peer with its routine read from `routine`, else from the older `steps`."""
    routine = peer.get("routine")
    if routine is None:
        routine = peer.get("steps")
    repo = peer.get("repo")
    name = repo if isinstance(repo, str) and repo else "a peer"
    noun = (f"routine step of {name}", f"routine steps of {name}")
    shaped = {key: item for key, item in peer.items() if key != "steps"}
    shaped["routine"] = _read_list(routine, f"the routine of {name}", noun, _ROUTINE, problems)
    return shaped


def normalize(raw: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """The Work in karma's shape, and a line for each part of the record that could not be read."""
    problems: list[str] = []
    work = {key: value for key, value in raw.items() if key != "next"}
    for key in ("title", "lead", "lead_session", "opened", "closed"):
        if key in work and work[key] is None:
            work[key] = ""
    url = work.get("url")
    work["url"] = url if isinstance(url, str) and url.startswith(("http://", "https://")) else ""

    work["brief"] = _brief(raw.get("brief"), problems)
    work["parts"] = _read_list(raw.get("parts"), "parts", ("part", "parts"), _PART, problems)
    work["tasks"] = _read_list(
        raw.get("tasks"), "tasks", ("task", "tasks"), _TASK, problems, _task, keyed=True
    )
    work["decisions"] = _read_list(
        raw.get("decisions"),
        "decisions",
        ("decision", "decisions"),
        _DECISION,
        problems,
        _decision,
        keyed=True,
    )
    steps = _read_list(
        raw.get("steps"), "steps", ("step", "steps"), _STEP, problems, _step, keyed=True
    )
    work["dev_log"] = _read_list(
        raw.get("dev_log"), "the dev log", ("dev log entry", "dev log entries"), _DEV_LOG, problems
    )
    if isinstance(work.get("peers"), list):
        work["peers"] = [
            _peer(peer, problems) if isinstance(peer, dict) else peer for peer in work["peers"]
        ]

    ahead = raw.get("next")
    known = isinstance(ahead, list)
    ready = {item for item in ahead if isinstance(item, str)} if known else set()
    for entry in steps:
        entry["ready"] = entry["id"] in ready
    if steps and not known:
        problems.append("local-agent did not say which steps are next")
    work["steps"] = steps
    work["next_known"] = known
    return work, problems
