"""
Reads one Work as `local-agent work --json` prints it and puts it in karma's shape.

`normalize` is the only code that knows local-agent's field names. It maps them
onto karma's own names and a closed vocabulary, and it never raises on a dict:
an entry it cannot read is left out, and a line in the problems list says so.
"""

from __future__ import annotations

import re
from typing import Any, Callable

STEP_KINDS = frozenset({"action", "decision", "approval", "merge", "message", "handoff", "check"})
STEP_STATES = frozenset({"proposed", "approved", "claimed", "done", "proven"})
ASSUMPTION_STATES = frozenset({"not checked", "checked", "corrected", "dropped"})
OWNER_KINDS = frozenset({"peer", "lead", "user"})
DECISION_KINDS = frozenset({"choice", "approval", "dev_action", "rule", "agreement", "design_call"})
COMMITS_SHOWN = 10
STAGES = ("branch", "pr", "dev", "main")
CREDIT_WAYS = frozenset({"output", "moment", "timing", "none"})
FOUND_STATES = frozenset({"here", "gone", "rewritten"})
JOIN_WORDS = frozenset({"lead", "agent", "named", "took_lead", "commit"})
WORK_KEY_RE = re.compile(r"[A-Z][A-Z0-9]{0,9}-[0-9]{1,7}")
# Record keys left out of the Work: read separately, or set by Karma and never taken from a record
_NOT_COPIED = frozenset(
    {"next", "problems", "decided", "reports", "lead_cwd", "can_continue", "continue_why"}
)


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


def _pr(value: Any) -> str:
    """A kept branch's PR in the words a live branch gives it: "PR #17 merged"."""
    if value is None:
        return ""
    pr = _entry(value, {"number": _number, "state": _text})
    return f"PR #{pr['number']} {pr['state']}".strip() if pr["number"] else ""


def _credit(value: Any) -> dict[str, str]:
    """A commit's credit; a missing or unreadable one credits nobody."""
    if value is None:
        return {"session": "", "way": "none"}
    return _entry(value, _of_text("session way"))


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
    "claim": _raw,
}
_DEV_LOG = _of_text("at repo text step tool")
_ROUTINE = {**_of_text("name state at on since"), "count": _number}
_BRANCH = {**_of_text("name repo where pr"), "linked": _flag}
_LINK = _of_text("repo branch")
# A ticket's branches and links, and a peer's routine, are read per entry by _ticket and _peer
_TICKET = {**_of_text("key repo title status"), "branches": _raw, "links": _raw}
# Today's chain fields, read apart from a ticket, a branch and a task so a bad one never drops them
_REACHED = _of_text("stage at")
_ACTIVITY = _of_text("repo at sha branch subject ticket picked_from session")
_DELIVERED = _of_text("names sha branch session at")
# The kept chain, under the record's `kept`
_STAGE = _of_text("stage at at_is left_at")
_AT_IS = frozenset({"reached", "first_seen"})
# The flags that decide a mark or a claim are read raw, so a missing one is never taken as False
_KEPT_BRANCH = {
    **_of_text("repo name ticket gone_at"),
    "counts": _raw,
    "in_repo": _raw,
    "pr": _pr,
    "stages": _raw,
}
_KEPT_COMMIT = {
    **_of_text("repo sha at subject ticket picked_from found"),
    "branches": _texts,
    "credit": _credit,
}
_SESSION = {**_of_text("id name repo how replaced_at"), "decisions_read": _raw, "leads": _flag}
_DROPPED = _of_text("key repo title")
# The lead's questions, its handover, the assumptions, the flags and a check's claim
_NEEDS_YOU = {**_of_text("at session"), "wrapped": _flag, "lines": _raw}
_ASK_LINE = _of_text("sort text to draft pick pick_why first_at")
_HANDOVER = {
    **_of_text("at session who went_on"),
    "present": _flag,
    "wrapped": _flag,
    "next": _texts,
    "newer": _raw,
    "rules": _raw,
}
_NEWER = {**_of_text("at who"), "next": _texts}
_RULE = _of_text("id who at text")
_ASSUMPTION = _of_text("key handle author text was state how at")
_FLAGS = {"lines": _raw, "not_read": _texts}
_FLAG_LINE = _of_text("kind text")
_CLAIM = _of_text("how by at")
# The record's words where karma's differ
_HOW_WORDS = {"made_commit": "commit"}
_FOUND_WORDS = {"in_repo": "here"}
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


def _step(entry: dict[str, Any], problems: list[str]) -> dict[str, Any]:
    entry["kind"], entry["raw_kind"] = _word(entry["kind"], STEP_KINDS)
    entry["state"], entry["raw_state"] = _word(entry["state"], STEP_STATES)
    entry["owner_kind"], entry["owner_name"], entry["raw_owner"] = _owner(entry.pop("owner"))
    entry["command"] = entry.pop("approve_command")
    entry.update(_claim(entry.pop("claim"), problems, entry["id"]))
    return entry


def _assumption(entry: dict[str, Any]) -> dict[str, Any]:
    entry["state"], entry["raw_state"] = _word(entry["state"], ASSUMPTION_STATES)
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


def _part(
    value: Any, schema: dict[str, Callable[[Any], Any]], what: str, problems: list[str]
) -> dict[str, Any] | None:
    """An object read field by field: a wrong field gets its default and a line; None when absent or no object."""
    if value is None:
        return None
    try:
        entry, bad = _fields(value, schema)
    except _Unreadable:
        problems.append(f"{what} in the record could not be read")
        return None
    if bad:
        problems.append(
            f"{_plural(bad, ('field', 'fields'))} of {what} in the record could not be read"
        )
    return entry


def _asks(reports: Any, problems: list[str]) -> dict[str, Any] | None:
    """The lead's questions; None when the record has no block, and every line keeps its number."""
    found = reports.get("needs_you") if isinstance(reports, dict) else None
    block = _part(found, _NEEDS_YOU, "the lead's questions", problems)
    if block is None or not block["at"]:
        return None
    raw_lines = block["lines"]
    if raw_lines is not None and not isinstance(raw_lines, list):
        problems.append("the lines of the lead's questions in the record could not be read")
        raw_lines = None
    lines: list[dict[str, Any]] = []
    unreadable = 0
    for n, item in enumerate(raw_lines or [], 1):
        try:
            lines.append({"n": n, **_entry(item, _ASK_LINE), "read": True})
        except _Unreadable:
            lines.append({"n": n, **dict.fromkeys(_ASK_LINE, ""), "read": False})
            unreadable += 1
    if unreadable:
        noun = _plural(unreadable, ("line", "lines"))
        problems.append(f"{noun} of the lead's questions in the record could not be read")
    return {
        "at": block["at"],
        "session": block["session"],
        "wrapped": block["wrapped"],
        "lines": lines,
    }


def _handover(value: Any, problems: list[str]) -> dict[str, Any] | None:
    """What the last session left: its next steps, a newer plan and the rules; None when absent."""
    block = _part(value, _HANDOVER, "the handover", problems)
    if block is None:
        return None
    block["newer"] = _part(block["newer"], _NEWER, "the newer plan of the handover", problems)
    noun = ("rule of the handover", "rules of the handover")
    block["rules"] = _chain_entries(block["rules"], noun, _RULE, problems)
    return block


def _assumptions(reports: Any, problems: list[str]) -> list[dict[str, Any]]:
    found = reports.get("assumptions") if isinstance(reports, dict) else None
    return _read_list(
        found, "assumptions", ("assumption", "assumptions"), _ASSUMPTION, problems, _assumption
    )


def _flags(value: Any, problems: list[str]) -> dict[str, Any] | None:
    """The flags a Work carries: readable lines and the names of what was not read; None when absent."""
    block = _part(value, _FLAGS, "the flags", problems)
    if block is None:
        return None
    lines = _read_list(block["lines"], "the flag lines", ("flag", "flags"), _FLAG_LINE, problems)
    return {"lines": lines, "not_read": block["not_read"]}


def _claim(value: Any, problems: list[str], step: str = "") -> dict[str, str]:
    """A step's claim as claim_how, claim_by and claim_at; one that cannot be read gives empty fields."""
    whose = f"the claim of step {step}" if step else "a step's claim"
    claim = _part(value, _CLAIM, whose, problems) or {}
    return {f"claim_{name}": claim.get(name, "") for name in _CLAIM}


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


def _chain_entries(
    value: Any,
    noun: tuple[str, str],
    schema: dict[str, Callable[[Any], Any]],
    problems: list[str],
    keep: Callable[[dict[str, Any]], bool] = lambda entry: True,
) -> list[dict[str, Any]]:
    """The entries of a list, each field read alone; one `keep` refuses is left out and said."""
    if value is None:
        return []
    if not isinstance(value, list):
        problems.append(f"the {noun[1]} in the record could not be read")
        return []
    kept: list[dict[str, Any]] = []
    left_out = wrong = 0
    for item in value:
        try:
            entry, bad = _fields(item, schema)
        except _Unreadable:
            left_out += 1
            continue
        if not keep(entry):
            left_out += 1
            continue
        wrong += bad
        kept.append(entry)
    if left_out:
        problems.append(f"{_plural(left_out, noun)} in the record could not be read")
    if wrong:
        problems.append(
            f"{_plural(wrong, ('field', 'fields'))} of the {noun[1]} in the record could not be read"
        )
    return kept


def _readable(value: Any, schema: dict[str, Callable[[Any], Any]]) -> list[Any]:
    """The items of a list that `_entry` can read, in order: the ones `_read_list` keeps."""
    kept = []
    for item in value if isinstance(value, list) else []:
        try:
            _entry(item, schema)
        except _Unreadable:
            continue
        kept.append(item)
    return kept


def _first_by(
    value: Any, schema: dict[str, Callable[[Any], Any]], id_field: str
) -> dict[str, dict[str, Any]]:
    """The raw entry `_read_list` keeps for each id."""
    found: dict[str, dict[str, Any]] = {}
    for item in _readable(value, schema):
        found.setdefault(item.get(id_field) or "", item)
    return found


def _stages(reached: Any, noun: tuple[str, str], problems: list[str]) -> list[dict[str, Any]]:
    """The one stop today's `reached` names, as the list the model holds."""
    stops = _chain_entries(
        None if reached is None else [reached],
        noun,
        _REACHED,
        problems,
        lambda entry: entry["stage"] in STAGES,
    )
    return [
        {"stage": stop["stage"], "at": stop["at"], "at_kind": "latest_commit", "lost": False}
        for stop in stops
    ]


def _who(work: dict[str, Any], session: str) -> str:
    """The name of a session today's record can name: the lead or a peer."""
    if not session:
        return ""
    if session == work.get("lead_session"):
        return work.get("lead") or ""
    return next((p["name"] for p in work["peers"] if p["session_id"] == session), "")


def _older_ticket(raw: dict[str, Any], ticket: dict[str, Any], problems: list[str]) -> None:
    key = ticket["key"]
    ticket["stages"] = _stages(
        raw.get("reached"), (f"stage of {key}", f"stages of {key}"), problems
    )
    ticket["reached"] = ticket["stages"][0]["stage"] if ticket["stages"] else ""
    ticket["unread"] = not ticket["stages"] and bool(ticket["branches"])
    for branch, found in zip(ticket["branches"], _readable(raw.get("branches"), _BRANCH)):
        where = f"the branch {branch['name']}" if branch["name"] else f"a branch of {key}"
        branch["stages"] = _stages(
            found.get("reached"), (f"stage of {where}", f"stages of {where}"), problems
        )


def _older_commit(work: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    session = entry["session"]
    return {
        "repo": entry["repo"],
        "sha": entry["sha"],
        "at": entry["at"],
        "subject": entry["subject"],
        "ticket": entry["ticket"],
        "branches": [entry["branch"]] if entry["branch"] else [],
        "copied_from": entry["picked_from"],
        "found": "here",
        "raw_found": "",
        "way": "timing" if session else "none",
        "raw_way": "",
        "session": session,
        "who": _who(work, session),
    }


def _proofs(
    raw: dict[str, Any],
    task_id: str,
    problems: list[str],
    credit: Callable[[dict[str, Any]], dict[str, str]],
) -> list[dict[str, Any]]:
    """A task's delivered commits; `credit` gives each one's session, who, way and raw_way."""
    noun = (f"delivered commit of {task_id}", f"delivered commits of {task_id}")
    found = _chain_entries(
        raw.get("ready_done"), noun, _DELIVERED, problems, lambda entry: bool(entry["sha"])
    )
    return [
        {"names": entry["names"], "branch": entry["branch"], "at": entry["at"], **credit(entry)}
        for entry in found
    ]


def _older_proofs(
    raw: dict[str, Any], task_id: str, work: dict[str, Any], problems: list[str]
) -> list[dict[str, Any]]:
    return _proofs(
        raw,
        task_id,
        problems,
        lambda entry: {
            "session": entry["session"],
            "who": _who(work, entry["session"]),
            "way": "timing" if entry["session"] else "none",
            "raw_way": "",
        },
    )


def _older(raw: dict[str, Any], work: dict[str, Any], problems: list[str]) -> None:
    """The chain fields from today's record: `activity`, `reached` and `ready_done`."""
    work["read"] = "older"
    tickets = _first_by(raw.get("tickets"), _TICKET, "key")
    for ticket in work["tickets"]:
        _older_ticket(tickets.get(ticket["key"], {}), ticket, problems)
    found = _chain_entries(raw["activity"], ("commit", "commits"), _ACTIVITY, problems)
    _cut_and_count(work, [_older_commit(work, entry) for entry in found], problems)
    tasks = _first_by(raw.get("tasks"), _TASK, "id")
    for task in work["tasks"]:
        task["proofs"] = _older_proofs(tasks.get(task["id"], {}), task["id"], work, problems)


def _kept_stages(value: Any, where: str, problems: list[str]) -> list[dict[str, Any]]:
    """The stages the record keeps for a ticket or a branch, in its order."""
    stops = _chain_entries(
        value,
        (f"stage of {where}", f"stages of {where}"),
        _STAGE,
        problems,
        lambda entry: entry["stage"] in STAGES and entry["at_is"] in _AT_IS,
    )
    return [
        {"stage": s["stage"], "at": s["at"], "at_kind": s["at_is"], "lost": bool(s["left_at"])}
        for s in stops
    ]


def _kept_reached(value: Any, key: str, problems: list[str]) -> str:
    """The furthest stage the record gives a ticket, "" when it gives none."""
    try:
        stage = _entry({} if value is None else value, {"stage": _text})["stage"]
    except _Unreadable:
        stage = None
    if stage is None or (stage and stage not in STAGES):
        problems.append(f"the furthest stage of {key} in the record could not be read")
        return ""
    return stage


def _mark(entry: dict[str, Any]) -> str:
    if not entry["counts"]:
        return "history"
    return "origin" if entry["in_repo"] else "gone"


def _kept_ticket(
    raw: dict[str, Any],
    ticket: dict[str, Any],
    by_place: dict[tuple[str, str], dict[str, Any]],
    mine: list[dict[str, Any]],
    problems: list[str],
) -> None:
    """A ticket's stages and its branches' stages; its kept branches are the ones not live."""
    key = ticket["key"]

    def where(name: str) -> str:
        return f"the branch {name}" if name else f"a branch of {key}"

    def place(branch: dict[str, Any]) -> tuple[str, str]:
        return branch["repo"] or ticket["repo"], branch["name"]

    ticket["unread"] = False
    ticket["stages"] = _kept_stages(raw.get("stages"), key, problems)
    ticket["reached"] = _kept_reached(raw.get("reached"), key, problems)
    for branch in ticket["branches"]:
        found = by_place.get(place(branch))
        branch["stages"] = (
            _kept_stages(found["stages"], where(branch["name"]), problems) if found else []
        )
    live = {place(branch) for branch in ticket["branches"]}
    ticket["kept_branches"] = []
    for entry in mine:
        if (entry["repo"], entry["name"]) in live:
            continue
        if not (isinstance(entry["counts"], bool) and isinstance(entry["in_repo"], bool)):
            problems.append(f"{where(entry['name'])} in the record could not be read")
            continue
        ticket["kept_branches"].append(
            {
                "name": entry["name"],
                "repo": entry["repo"],
                "pr": entry["pr"],
                "mark": _mark(entry),
                "gone_at": entry["gone_at"],
                "stages": _kept_stages(entry["stages"], where(entry["name"]), problems),
            }
        )


def _kept_sessions(value: Any, problems: list[str]) -> tuple[list[dict[str, Any]], set[str]]:
    """Sessions in record order, and the ids whose `decisions_read` is given; a bad id is left out and said."""
    noun = ("session", "sessions")
    sessions: list[dict[str, Any]] = []
    said: set[str] = set()
    seen: set[str] = set()
    repeats = 0
    for entry in _chain_entries(value, noun, _SESSION, problems, lambda entry: bool(entry["id"])):
        if entry["id"] in seen:
            repeats += 1
            continue
        seen.add(entry["id"])
        how, raw_how = _word(_HOW_WORDS.get(entry["how"], entry["how"]), JOIN_WORDS)
        reads = entry["decisions_read"]
        if isinstance(reads, bool):
            said.add(entry["id"])
        sessions.append(
            {
                "id": entry["id"],
                "name": entry["name"],
                "how": how,
                "raw_how": raw_how,
                "repo": entry["repo"],
                "replaced_at": entry["replaced_at"],
                "reads_decisions": reads if isinstance(reads, bool) else False,
                "leads": entry["leads"],
                "commits": 0,
                "timing": 0,
            }
        )
    if repeats:
        verb = "repeats" if repeats == 1 else "repeat"
        problems.append(f"{_plural(repeats, noun)} in the record {verb} an id")
    return sessions, said


def _kept_commit(entry: dict[str, Any], names: dict[str, str]) -> dict[str, Any]:
    credit = entry["credit"]
    found, raw_found = _word(_FOUND_WORDS.get(entry["found"], entry["found"]), FOUND_STATES)
    way, raw_way = _word(credit["way"], CREDIT_WAYS)
    return {
        "repo": entry["repo"],
        "sha": entry["sha"],
        "at": entry["at"],
        "subject": entry["subject"],
        "ticket": entry["ticket"],
        "branches": entry["branches"],
        "copied_from": entry["picked_from"],
        "found": found,
        "raw_found": raw_found,
        "way": way,
        "raw_way": raw_way,
        "session": credit["session"],
        "who": names.get(credit["session"], ""),
    }


def _kept(raw: dict[str, Any], work: dict[str, Any], problems: list[str]) -> None:
    """The chain the record keeps under `kept`: stages, branches, commits, sessions and dropped tickets."""
    chain = raw["kept"]
    work["read"] = "kept"
    work["sessions"], said = _kept_sessions(chain.get("sessions"), problems)
    leading = next((session for session in work["sessions"] if session["leads"]), None)
    work["lead_reads_decisions"] = None
    if leading and leading["id"] in said:
        work["lead_reads_decisions"] = leading["reads_decisions"]
    elif leading:
        problems.append("the record does not say whether the lead's decisions are read")

    dropped = _chain_entries(
        chain.get("dropped_tickets"), ("dropped ticket", "dropped tickets"), _DROPPED, problems
    )
    work["dropped"] = [{**entry, "reached": ""} for entry in dropped]

    noun = ("kept branch", "kept branches")
    branches = _chain_entries(chain.get("branches"), noun, _KEPT_BRANCH, problems)
    keys = {ticket["key"] for ticket in work["tickets"]}
    # A dropped ticket's branches stay in the record; they are left out without a line
    gone = {entry["key"] for entry in dropped if entry["key"]}
    strays = sum(1 for entry in branches if entry["ticket"] not in keys | gone)
    if strays:
        verb = "names" if strays == 1 else "name"
        problems.append(
            f"{_plural(strays, noun)} in the record {verb} a ticket that is not in this Work"
        )
    by_place: dict[tuple[str, str], dict[str, Any]] = {}
    for entry in branches:
        by_place.setdefault((entry["repo"], entry["name"]), entry)
    tickets = _first_by(raw.get("tickets"), _TICKET, "key")
    for ticket in work["tickets"]:
        mine = [entry for entry in branches if entry["ticket"] == ticket["key"]]
        _kept_ticket(tickets.get(ticket["key"], {}), ticket, by_place, mine, problems)

    names = {session["id"]: session["name"] for session in work["sessions"]}
    found = _chain_entries(chain.get("commits"), ("commit", "commits"), _KEPT_COMMIT, problems)
    commits = [_kept_commit(entry, names) for entry in found]
    _cut_and_count(work, commits, problems)

    by_sha: dict[str, dict[str, Any]] = {}
    for commit in commits:
        by_sha.setdefault(commit["sha"], commit)

    def credit(entry: dict[str, Any]) -> dict[str, str]:
        commit = by_sha.get(entry["sha"], {"session": "", "who": "", "way": "none", "raw_way": ""})
        return {name: commit[name] for name in ("session", "who", "way", "raw_way")}

    tasks = _first_by(raw.get("tasks"), _TASK, "id")
    for task in work["tasks"]:
        task["proofs"] = _proofs(tasks.get(task["id"], {}), task["id"], problems, credit)


def _cut_and_count(
    work: dict[str, Any], commits: list[dict[str, Any]], problems: list[str]
) -> None:
    """Fills commit lists, last commits and credit counts; counts take each (repo, sha) once."""
    kept = [dict(commit) for commit in commits if commit["sha"]]
    if len(kept) < len(commits):
        missing = len(commits) - len(kept)
        verb = "has" if missing == 1 else "have"
        problems.append(f"{_plural(missing, ('commit', 'commits'))} in the record {verb} no sha")
    kept.sort(key=lambda commit: commit["at"], reverse=True)
    seen: dict[str, int] = {}
    for commit in kept:
        base = f"{commit['repo']}:{commit['sha']}:{commit['ticket']}"
        seen[base] = seen.get(base, 0) + 1
        commit["id"] = base if seen[base] == 1 else f"{base}#{seen[base]}"

    for ticket in work["tickets"]:
        mine = [commit for commit in kept if commit["ticket"] == ticket["key"]]
        ticket["commits"] = mine[:COMMITS_SHOWN]
        ticket["commit_count"] = len({(commit["repo"], commit["sha"]) for commit in mine})

    last: dict[str, dict[str, Any]] = {}
    for commit in kept:
        last.setdefault(commit["repo"], commit)
    work["repo_last"] = list(last.values())

    sessions = {session["id"]: session for session in work["sessions"]}
    for session in sessions.values():
        session["commits"] = session["timing"] = 0
    credits: dict[tuple[str, str], dict[str, Any]] = {}
    unknown = 0
    counted: set[tuple[str, str]] = set()
    for commit in kept:
        # The newest entry of a commit listed on two tickets, or listed twice, stands for it
        if (commit["repo"], commit["sha"]) in counted:
            continue
        counted.add((commit["repo"], commit["sha"]))
        if commit["copied_from"]:
            continue
        if not commit["session"]:
            unknown += 1
            continue
        timing = int(commit["way"] == "timing")
        row = credits.setdefault(
            (commit["repo"], commit["session"]),
            {
                "repo": commit["repo"],
                "session": commit["session"],
                "who": commit["who"],
                "commits": 0,
                "timing": 0,
                "last_at": commit["at"],
            },
        )
        row["commits"] += 1
        row["timing"] += timing
        if commit["session"] in sessions:
            sessions[commit["session"]]["commits"] += 1
            sessions[commit["session"]]["timing"] += timing
    work["repo_credits"] = list(credits.values())
    work["unknown_commits"] = unknown


def normalize(raw: dict[str, Any], read_chain: bool = True) -> tuple[dict[str, Any], list[str]]:
    """The Work in karma's shape, and a line for each part of the record that could not be read."""
    try:
        problems = _texts(raw.get("problems"))
    except _Unreadable:
        problems = []
    work = {key: value for key, value in raw.items() if key not in _NOT_COPIED}
    # The record's own `sessions` is a list of ids; the model's is a list of entries
    work["sessions"] = []
    work["read"] = "none"
    work["lead_busy"] = work.get("lead_state") == "busy"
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
        raw.get("steps"),
        "steps",
        ("step", "steps"),
        _STEP,
        problems,
        lambda entry: _step(entry, problems),
        id_field="id",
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
    work["asks"], work["handover"], work["assumptions"], work["flags"] = None, None, [], None
    # Without it no stage, commit, session or proof is read, so read stays "none"
    if not read_chain:
        return work, problems
    reports = raw.get("reports")
    if reports is not None and not isinstance(reports, dict):
        problems.append("the reports in the record could not be read")
    work["asks"] = _asks(reports, problems)
    work["handover"] = _handover(raw.get("handover"), problems)
    work["assumptions"] = _assumptions(reports, problems)
    work["flags"] = _flags(raw.get("flags"), problems)
    chain = raw.get("kept")
    if isinstance(chain, dict) and chain.get("present") is True:
        _kept(raw, work, problems)
        return work, problems
    if chain is not None and not isinstance(chain, dict):
        problems.append("the kept chain in the record could not be read")
    if isinstance(raw.get("activity"), list):
        _older(raw, work, problems)
    return work, problems
