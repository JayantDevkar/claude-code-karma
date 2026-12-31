"""What could not be read or is too old to trust; a missing entry here is how the page would lie."""

from datetime import datetime, timedelta
from typing import Optional

from services.factory_live import BOARD_MAX_AGE, _trusted, from_future, manager_view, parse_at
from services.factory_models import Inputs, NotRead
from services.factory_needs import (
    WorkFacts,
    as_dict,
    as_str,
    board_age,
    board_is_old,
    host_state,
    merged_by_report,
    waiting_merge_pull,
)

BOARD_VERSION = 1


def board_value(inp: Inputs) -> Optional[dict]:
    """The board, or None when there is none or its format is not the one read here."""
    value = inp.board.value
    if not isinstance(value, dict):
        return None
    version = value.get("v")
    return value if type(version) is int and version == BOARD_VERSION else None


def open_works(inp: Inputs) -> tuple[list[dict], bool, list[str]]:
    """The board's Works, the first of each key; whether any entry was no Work; the keys shared."""
    listed = as_dict(board_value(inp)).get("works")
    # By the upper-case key: two spellings of one key are one record
    found: dict[str, dict] = {}
    broken = False
    shared: set[str] = set()
    for one in listed if isinstance(listed, list) else []:
        key = as_str(as_dict(one).get("key"))
        if not key:
            broken = True
        elif key.upper() in found:
            shared.add(as_str(found[key.upper()]["key"]))
        else:
            found[key.upper()] = one
    return list(found.values()), broken, sorted(shared)


def _board_entries(inp: Inputs) -> list[NotRead]:
    def entry(why: str) -> NotRead:
        return NotRead(source="board", work_key=None, why=why)

    if not isinstance(inp.board.value, dict):
        return [entry(inp.board.why or "never read")]
    value = board_value(inp)
    if value is None:
        return [entry("the board's format is not one this page knows")]
    whys = []
    age = board_age(inp)
    if age is None:
        whys.append("never read")
    elif from_future(age):
        whys.append("its time is in the future")
    elif age > BOARD_MAX_AGE:
        whys.append(f"last read {int(age)} s ago")
    problems = value.get("problems")
    lines = problems if isinstance(problems, list) else [None]
    whys += [line for line in lines if isinstance(line, str)]
    if not all(isinstance(line, str) for line in lines):
        whys.append("a board problem could not be read")
    if not isinstance(value.get("works"), list):
        whys.append("its list of Works could not be read")
    _, broken, shared = open_works(inp)
    if broken:
        whys.append("a Work on the board could not be read")
    twice = "two Works on the board share this key"
    found = [NotRead(source="board", work_key=key, why=twice) for key in shared]
    return [entry(why) for why in whys] + found


def _reported(needs_you: dict) -> bool:
    """Whether the block names a time for its report, readable or not."""
    return needs_you.get("at") not in (None, "")


def _needs_unread(work: dict) -> str:
    """Why a Work's needs block cannot be relied on, or nothing."""
    needs_you = work.get("needs_you")
    if not isinstance(needs_you, dict):
        return "no needs block"
    # Which came first can be told even of two times this clock does not trust
    at, wrote = parse_at(needs_you.get("at")), parse_at(needs_you.get("session_wrote_at"))
    if at and wrote and wrote - at > NEEDS_LAG:
        return "its lead wrote after the needs block"
    return ""


def _asks_unread(work: dict) -> bool:
    needs_you = as_dict(work.get("needs_you"))
    # With no report yet there are no asks to miss
    lines = needs_you.get("lines", None if _reported(needs_you) else [])
    return not isinstance(lines, list) or not all(isinstance(one, dict) for one in lines)


def _age_unknown(f: WorkFacts, now: datetime) -> bool:
    """A live lead's report whose age cannot be told; with no report yet there is nothing to age."""
    if f.lead not in ("working", "idle", "waits_for_you"):
        return False
    needs_you = as_dict(f.work.get("needs_you"))
    times = (needs_you.get("at"), needs_you.get("session_wrote_at"))
    return _reported(needs_you) and any(_trusted(one, now) is None for one in times)


def _lead_why(f: WorkFacts, inp: Inputs) -> str:
    if board_is_old(inp):
        return "the board is too old to tell"
    raw = as_str(as_dict(f.work.get("lead")).get("state"))
    return f"state not known ({raw})" if raw else "state not known"


def work_entries(f: WorkFacts, inp: Inputs) -> list[NotRead]:
    found = []
    why = _needs_unread(f.work)
    if why:
        found.append(NotRead(source="needs", work_key=f.key, why=why))
    if _age_unknown(f, inp.now):
        why = "the age of its asks is not known"
        found.append(NotRead(source="needs", work_key=f.key, why=why))
    if _asks_unread(f.work):
        found.append(NotRead(source="needs", work_key=f.key, why="its asks could not be read"))
    if f.reading.state == "not_read":
        found.append(NotRead(source="record", work_key=f.key, why=f.reading.why or "not read"))
    found += [NotRead(source="record", work_key=f.key, why=bad) for bad in f.pulls.bad]
    if f.lead == "not_known":
        found.append(NotRead(source="lead", work_key=f.key, why=_lead_why(f, inp)))
    return found


def _host_entries(facts: list[WorkFacts], inp: Inputs) -> list[NotRead]:
    """One entry for each pull request the view asked about and got no reliable answer on."""
    merged = merged_by_report(facts)
    found: dict[tuple[str, int], NotRead] = {}
    for f in sorted(facts, key=lambda one: one.key):
        asked = [(p.repo, p.number) for p in f.pulls.found if p.stage == "pull request"]
        asked += filter(None, map(waiting_merge_pull, f.questions))
        for key in asked:
            if key in merged or key in found:
                continue
            source = inp.hosts.get(key)
            failed = source.why if source else ""
            state, shown = host_state(key, inp)
            # A merged or closed answer is read, though it is neither draft nor open
            if failed or (shown == "not_read" and state not in ("MERGED", "CLOSED")):
                why = f"{key[0]}#{key[1]}: {failed or 'state not read'}"
                found[key] = NotRead(source="code host", work_key=f.key, why=why)
    return list(found.values())


def ordered(entries: list[NotRead]) -> list[NotRead]:
    once = {(one.source, one.work_key, one.why): one for one in entries}
    return sorted(
        once.values(),
        key=lambda one: (one.source != "board", one.work_key or "", one.source, one.why),
    )


def not_read_for(facts: list[WorkFacts], inp: Inputs) -> list[NotRead]:
    """Everything that could not be read or is too old to trust."""
    found = _board_entries(inp) + _host_entries(facts, inp)
    for f in facts:
        found += work_entries(f, inp)
    manager = manager_view(inp.manager_find, inp.manager_notes, inp.now)
    if manager.state == "not_known":
        why = inp.manager_find.why or "state not known"
        found.append(NotRead(source="manager", work_key=None, why=why))
    return ordered(found)


def works_not_read(entries: list[NotRead]) -> int:
    return len({one.work_key for one in entries if one.source in ("record", "needs")})


def join_failed(key: str, error: Exception) -> NotRead:
    why = f"could not be joined: {type(error).__name__}"
    return NotRead(source="record", work_key=key, why=why)


# The factory's own allowance for a lead writing after its needs block
NEEDS_LAG = timedelta(seconds=300)
