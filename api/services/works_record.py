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


def _fields(raw: Any, schema: dict[str, Callable[[Any], Any]]) -> tuple[dict[str, Any], int]:
    """Each field read on its own: a wrong-typed one gets its default and is counted."""
    if not isinstance(raw, dict):
        raise _Unreadable
    entry: dict[str, Any] = {}
    bad = 0
    for name, coerce in schema.items():
        try:
            entry[name] = coerce(raw.get(name))
        except _Unreadable:
            entry[name] = coerce(None)
            bad += 1
    return entry, bad


def _entries(schema: dict[str, Callable[[Any], Any]]) -> Callable[[Any], list[dict[str, Any]]]:
    def coerce(value: Any) -> list[dict[str, Any]]:
        if value is None:
            return []
        if not isinstance(value, list):
            raise _Unreadable
        return [_entry(item, schema) for item in value]

    return coerce


def _raw(value: Any) -> Any:
    return value


def _kept_entries(schema: dict[str, Callable[[Any], Any]]) -> Callable[[Any], list[dict[str, Any]]]:
    """The readable entries of a list inside a task; a bad entry, or a value that is no list, is dropped."""

    def coerce(value: Any) -> list[dict[str, Any]]:
        kept: list[dict[str, Any]] = []
        for item in value if isinstance(value, list) else []:
            try:
                kept.append(_entry(item, schema))
            except _Unreadable:
                continue
        return kept

    return coerce


def _kept_texts(value: Any) -> list[str]:
    """The text lines of a list inside a task; anything else in it is dropped."""
    return [line for line in value if isinstance(line, str)] if isinstance(value, list) else []


def _of_text(names: str) -> dict[str, Callable[[Any], Any]]:
    return dict.fromkeys(names.split(), _text)


_BRIEF = _of_text("before after at")
_PART = {**_of_text("repo part"), "feeds": _entries(_of_text("repo label"))}
_TASK = {
    **_of_text(
        "id repo ticket asked_by asked_at replied_at title goal need outcome changed tests "
        "committed not_verified ready_for_you request reply tag grounding session"
    ),
    "cut": _flag,
    "extra": _kept_entries(_of_text("label text")),
    "open": _kept_texts,
}
_DECISION = {
    **_of_text("id kind who at repo ticket task question text replaces session"),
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
_BRANCH = {**_of_text("name repo where pr"), "linked": _flag}
_LINK = _of_text("repo branch")
# A ticket's branches and links, and a peer's routine, are read per entry by _ticket and _peer
_TICKET = {**_of_text("key repo title status"), "branches": _raw, "links": _raw}
_PEER = {
    **_of_text(
        "repo name bg_id session_id state needs asked asked_by asked_at replied replied_at doing since"
    ),
    "tasks": _number,
    "answered": _number,
    "routine": _raw,
    "steps": _raw,
}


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
    id_field: str = "",
    read: Callable[[Any, dict[str, Callable[[Any], Any]]], dict[str, Any]] = _entry,
) -> list[dict[str, Any]]:
    """The readable entries of a list; with `id_field` they need it, and a repeated one is dropped."""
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
            entry = read(item, schema)
            if id_field and not entry[id_field]:
                raise _Unreadable
        except _Unreadable:
            unreadable += 1
            continue
        if id_field:
            if entry[id_field] in seen:
                repeats += 1
                continue
            seen.add(entry[id_field])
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


def _ticket(entry: dict[str, Any], problems: list[str]) -> dict[str, Any]:
    """A ticket with its branches and links read entry by entry."""
    key = entry["key"]
    branches = (f"branch of {key}", f"branches of {key}")
    links = (f"link of {key}", f"links of {key}")
    entry["branches"] = _read_list(
        entry["branches"], f"the branches of {key}", branches, _BRANCH, problems
    )
    entry["links"] = _read_list(entry["links"], f"the links of {key}", links, _LINK, problems)
    return entry


def _peer_fields(
    raw: Any, schema: dict[str, Callable[[Any], Any]], problems: list[str]
) -> dict[str, Any]:
    """A peer is kept when one of its fields is wrong; the field gets its default and a line."""
    entry, bad = _fields(raw, schema)
    if bad:
        who = f"the agent for {entry['repo']}" if entry["repo"] else "an agent with no repo"
        problems.append(f"{_plural(bad, ('field', 'fields'))} of {who} could not be read")
    return entry


def _peer(entry: dict[str, Any], problems: list[str]) -> dict[str, Any]:
    """A peer with its routine read from `routine`, else from the older `steps`."""
    routine = entry.pop("routine")
    older = entry.pop("steps")
    name = entry["repo"] or "a peer"
    noun = (f"routine step of {name}", f"routine steps of {name}")
    entry["routine"] = _read_list(
        older if routine is None else routine, f"the routine of {name}", noun, _ROUTINE, problems
    )
    return entry


def normalize(raw: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """The Work in karma's shape, and a line for each part of the record that could not be read."""
    try:
        problems = _texts(raw.get("problems"))
    except _Unreadable:
        problems = []
    work = {key: value for key, value in raw.items() if key not in ("next", "problems", "decided")}
    for key in ("title", "lead", "lead_session", "opened", "closed"):
        if key in work and work[key] is None:
            work[key] = ""
    url = work.get("url")
    work["url"] = url if isinstance(url, str) and url.startswith(("http://", "https://")) else ""

    work["tickets"] = _read_list(
        raw.get("tickets"),
        "tickets",
        ("ticket", "tickets"),
        _TICKET,
        problems,
        lambda entry: _ticket(entry, problems),
        id_field="key",
    )
    work["peers"] = _read_list(
        raw.get("peers"),
        "peers",
        ("peer", "peers"),
        _PEER,
        problems,
        lambda entry: _peer(entry, problems),
        read=lambda item, schema: _peer_fields(item, schema, problems),
    )
    work["brief"] = _brief(raw.get("brief"), problems)
    work["parts"] = _read_list(raw.get("parts"), "parts", ("part", "parts"), _PART, problems)
    work["tasks"] = _read_list(
        raw.get("tasks"), "tasks", ("task", "tasks"), _TASK, problems, _task, id_field="id"
    )
    # A record file keeps the decisions written by hand under `decided`; the joined view moves them
    work["decisions"] = _read_list(
        raw.get("decisions") if "decisions" in raw else raw.get("decided"),
        "decisions",
        ("decision", "decisions"),
        _DECISION,
        problems,
        _decision,
        id_field="id",
    )
    steps = _read_list(
        raw.get("steps"), "steps", ("step", "steps"), _STEP, problems, _step, id_field="id"
    )
    work["dev_log"] = _read_list(
        raw.get("dev_log"), "the dev log", ("dev log entry", "dev log entries"), _DEV_LOG, problems
    )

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
