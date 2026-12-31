"""What could not be read or is too old to trust; a missing entry here is how the page would lie."""

from datetime import timedelta

from services.factory_live import BOARD_MAX_AGE, from_future, manager_view, parse_at
from services.factory_models import Inputs, NotRead
from services.factory_needs import (
    WorkFacts,
    as_dict,
    as_str,
    board_age,
    host_state,
    waiting_merge_pull,
)


def open_works(inp: Inputs) -> tuple[list[dict], bool]:
    """The board's Works by key, the first of each, and whether any entry was no Work."""
    listed = as_dict(inp.board.value).get("works")
    found: dict[str, dict] = {}
    broken = False
    for one in listed if isinstance(listed, list) else []:
        key = as_str(as_dict(one).get("key"))
        if key:
            found.setdefault(key, one)
        else:
            broken = True
    return list(found.values()), broken


def _board_entries(inp: Inputs) -> list[NotRead]:
    def entry(why: str) -> NotRead:
        return NotRead(source="board", work_key=None, why=why)

    value = inp.board.value
    if not isinstance(value, dict):
        return [entry(inp.board.why or "never read")]
    whys = []
    age = board_age(inp)
    if age is None:
        whys.append("never read")
    elif from_future(age):
        whys.append("its time is in the future")
    elif age > BOARD_MAX_AGE:
        whys.append(f"last read {int(age)} s ago")
    problems = value.get("problems", [])
    lines = problems if isinstance(problems, list) else [None]
    whys += [line for line in lines if isinstance(line, str)]
    if not all(isinstance(line, str) for line in lines):
        whys.append("a board problem could not be read")
    if not isinstance(value.get("works"), list):
        whys.append("its list of Works could not be read")
    if open_works(inp)[1]:
        whys.append("a Work on the board could not be read")
    return [entry(why) for why in whys]


def _needs_unread(work: dict) -> str:
    """Why a Work's needs block cannot be relied on, or nothing."""
    needs_you = work.get("needs_you")
    if not isinstance(needs_you, dict):
        return "no needs block"
    at, wrote = parse_at(needs_you.get("at")), parse_at(needs_you.get("session_wrote_at"))
    if at and wrote and wrote - at > NEEDS_LAG:
        return "its lead wrote after the needs block"
    return ""


def _asks_unread(work: dict) -> bool:
    needs_you = as_dict(work.get("needs_you"))
    lines = needs_you.get("lines", [])
    return not isinstance(lines, list) or not all(isinstance(one, dict) for one in lines)


def work_entries(f: WorkFacts) -> list[NotRead]:
    found = []
    why = _needs_unread(f.work)
    if why:
        found.append(NotRead(source="needs", work_key=f.key, why=why))
    if _asks_unread(f.work):
        found.append(NotRead(source="needs", work_key=f.key, why="its asks could not be read"))
    if f.reading.state == "not_read":
        found.append(NotRead(source="record", work_key=f.key, why=f.reading.why or "not read"))
    found += [NotRead(source="record", work_key=f.key, why=bad) for bad in f.pulls.bad]
    if f.lead == "not_known":
        raw = as_str(as_dict(f.work.get("lead")).get("state"))
        found.append(NotRead(source="lead", work_key=f.key, why=raw or "state not known"))
    return found


def _host_entries(facts: list[WorkFacts], inp: Inputs) -> list[NotRead]:
    """One entry for each pull request the view asked about and got no reliable answer on."""
    merged = {(p.repo, p.number) for f in facts for p in f.pulls.found if p.stage == "main"}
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
        found += work_entries(f)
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
