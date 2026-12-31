"""Joins what the sources said into the factory view; what cannot be shown is "not known"."""

import re
from datetime import datetime, timedelta
from typing import Iterable, Optional

from services.factory_live import (
    BOARD_MAX_AGE,
    _from_future,
    agent_view,
    manager_view,
    parse_at,
)
from services.factory_models import (
    FactoryView,
    Inputs,
    LeadState,
    LeadView,
    Need,
    NextView,
    NotRead,
    Pull,
    Resting,
    Row,
    Sourced,
    StageView,
    Unchecked,
)
from services.factory_needs import (
    WorkFacts,
    as_dict,
    as_str,
    board_age,
    host_state,
    needs_for,
    open_unstored_lines,
    waiting_merge_pull,
    work_facts,
    wrote_recently,
)
from services.factory_rules import has_entry

MAX_ROWS = 9
NAME_MAX = 40
# The factory's own allowance for a lead writing after its needs block
NEEDS_LAG = timedelta(seconds=300)

_STEPS = (
    "handed over",
    "scoped",
    "card approved",
    "building",
    "draft pull request",
    "ready for review",
    "merged",
)
_LEAD_ORDER = ("working", "waits_for_you", "idle", "not_known", "ended")
_UUID_RE = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")


def short_name(title: str) -> str:
    text = " ".join(title.split())
    if len(text) <= NAME_MAX:
        return text
    space = text.rfind(" ", 0, NAME_MAX + 1)
    return text[: space if space > 0 else NAME_MAX] + "…"


def _reached(pull: Pull, inp: Inputs) -> tuple[int, str]:
    """The step one pull request supports, and why it could be no higher."""
    if pull.stage == "main":
        return 6, ""
    state, shown = host_state((pull.repo, pull.number), inp)
    # A merge is final, so an old answer still says it
    if state == "MERGED":
        return 6, ""
    if state == "CLOSED":
        return 4, "closed"
    if shown == "not_read":
        return 4, "not_read"
    return (5 if shown == "open" else 4), ""


def stage_for(f: WorkFacts, inp: Inputs) -> StageView:
    entry = has_entry(f.reading.items)
    reached = [_reached(pull, inp) for pull in f.pulls.found]
    whys = {why for _, why in reached}

    step = 0
    if entry:
        if reached:
            step = min(at for at, _ in reached)
        elif f.pulls.main_without_pull:
            step = 6
        else:
            step = 3 if f.card.state == "approved" else 1
    # An unreadable report could be the one that is not merged
    if f.pulls.bad:
        step = min(step, 4)

    if f.reading.state == "not_read" or f.pulls.bad or "not_read" in whys:
        note = "not_read"
    elif "closed" in whys:
        note = "closed"
    elif f.card.state in ("held", "choice_open"):
        note = f.card.state
    elif f.card.state == "approved" and f.card.in_advance and not entry:
        note = "in_advance"
    elif step == 3 and f.lead == "ended":
        note = "stopped"
    else:
        note = "none"
    return StageView(
        step=step,
        known=entry,
        note=note,
        prs=len(f.pulls.found),
        entry_newer=f.card.entry_newer,
    )


def _next(lead: LeadState, stage: StageView, need: Optional[Need]) -> NextView:
    if need:
        return NextView(text=need.handle, need_id=need.id, inferred=False)
    if lead == "ended":
        return NextView(text="needs a lead", need_id=None, inferred=False)
    stands = stage.known and stage.note not in ("closed", "not_read")
    if stands and stage.step + 1 < len(_STEPS):
        return NextView(text=_STEPS[stage.step + 1], need_id=None, inferred=True)
    return NextView(text="not known", need_id=None, inferred=False)


def _row(f: WorkFacts, stage: StageView, need: Optional[Need], inp: Inputs) -> Row:
    lead = as_dict(f.work.get("lead"))
    raw = as_str(lead.get("state"))
    session = as_str(lead.get("session"))
    repos = f.work.get("repos")
    first_repo = repos[0] if isinstance(repos, list) and repos else ""
    title = as_str(f.work.get("title"))
    title = title if title.strip() else f.key
    wrote = wrote_recently(inp.diaries.get(f.key), inp.now)
    return Row(
        work_key=f.key,
        name=short_name(title),
        title=title,
        repo=as_str(lead.get("repo")) or as_str(first_repo),
        record=f.reading.state,
        lead=LeadView(
            state=f.lead,
            raw_state=raw,
            session=session if _UUID_RE.fullmatch(session) else None,
            stale=raw == "not running" and wrote,
            at_prompt=f.lead == "waits_for_you",
        ),
        stage=stage,
        agent=agent_view(inp.diaries.get(f.key), inp.now),
        next=_next(f.lead, stage, need),
        later=[step.what for step in f.steps if step.state == "open" and step.when == "after"],
        yes_given=sum(q.state == "yes_given" for q in f.questions),
    )


def rows_for(facts: list[WorkFacts], needs: list[Need], inp: Inputs) -> tuple[list[Row], int]:
    """The rows shown and how many more there are; no row with a need or a stopped build is folded."""
    first: dict[str, tuple[int, Need]] = {}
    for index, need in enumerate(needs):
        first.setdefault(need.work_key, (index, need))

    def order(pair: tuple[WorkFacts, StageView]) -> tuple[int, int, str]:
        f, stage = pair
        if f.key in first:
            return 0, first[f.key][0], f.key
        if stage.note == "stopped":
            return 1, 0, f.key
        return 2, _LEAD_ORDER.index(f.lead), f.key

    staged = [(f, stage_for(f, inp)) for f in facts]
    listed = sorted(
        (
            (f, stage)
            for f, stage in staged
            if f.lead != "ended" or f.key in first or stage.note == "stopped"
        ),
        key=order,
    )
    kept = sum(f.key in first or stage.note == "stopped" for f, stage in listed)
    shown = listed[: max(MAX_ROWS, kept)]
    rows = [_row(f, stage, first.get(f.key, (0, None))[1], inp) for f, stage in shown]
    return rows, len(listed) - len(shown)


def _open_works(inp: Inputs) -> tuple[list[dict], bool]:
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
    elif _from_future(age):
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
    if _open_works(inp)[1]:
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


def _work_entries(f: WorkFacts) -> list[NotRead]:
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


def _ordered(entries: list[NotRead]) -> list[NotRead]:
    once = {(one.source, one.work_key, one.why): one for one in entries}
    return sorted(
        once.values(),
        key=lambda one: (one.source != "board", one.work_key or "", one.source, one.why),
    )


def not_read_for(facts: list[WorkFacts], inp: Inputs) -> list[NotRead]:
    """Everything that could not be read or is too old to trust."""
    found = _board_entries(inp) + _host_entries(facts, inp)
    for f in facts:
        found += _work_entries(f)
    manager = manager_view(inp.manager_find, inp.manager_notes, inp.now)
    if manager.state == "not_known":
        why = inp.manager_find.why or "state not known"
        found.append(NotRead(source="manager", work_key=None, why=why))
    return _ordered(found)


def _works_not_read(entries: list[NotRead]) -> int:
    return len({one.work_key for one in entries if one.source in ("record", "needs")})


def resting_for(
    facts: list[WorkFacts], rows: list[Row], inp: Inputs, more_rows: int = 0
) -> Resting:
    """The open Works with no row, and the asks of dead or unknown leads that nobody checked."""
    unchecked = []
    for f in sorted(facts, key=lambda one: one.key):
        count = len(open_unstored_lines(f)) if f.lead in ("ended", "not_known") else 0
        if count:
            name = as_str(f.work.get("title")) or f.key
            unchecked.append(Unchecked(work_key=f.key, work_name=name, count=count))
    return Resting(
        works=len(_open_works(inp)[0]) - len(rows) - more_rows,
        unchecked=unchecked,
        works_not_read=_works_not_read(not_read_for(facts, inp)),
    )


def _newest(sources: Iterable[Optional[Sourced]]) -> Optional[datetime]:
    times = [
        one.good_at
        for one in sources
        if one and one.good_at and one.good_at.utcoffset() is not None
    ]
    return max(times, default=None)


def _sources(facts: list[WorkFacts], inp: Inputs) -> dict[str, datetime]:
    pulls = {(pull.repo, pull.number) for f in facts for pull in f.pulls.found}
    pulls |= {(q.pull[0].lower(), q.pull[1]) for f in facts for q in f.questions if q.pull}
    newest = {
        "board": _newest([inp.board]),
        "manager": _newest([inp.manager_find]),
        "agents": _newest(inp.diaries.get(f.key) for f in facts),
        "code host": _newest(inp.hosts.get(key) for key in pulls),
    }
    return {name: at for name, at in newest.items() if at}


def _failed(key: str, error: Exception) -> NotRead:
    why = f"could not be joined: {type(error).__name__}"
    return NotRead(source="record", work_key=key, why=why)


def build_view(inp: Inputs) -> FactoryView:
    """Joins every source into the answer; a Work that throws is listed and spares the rest."""
    common = {
        "read_at": inp.now,
        "installed": inp.installed,
        "reading": inp.reading,
        "manager": manager_view(inp.manager_find, inp.manager_notes, inp.now),
    }
    empty = {"works": None, "needs": [], "rows": [], "more_rows": 0}
    if not inp.installed:
        resting = Resting(works=0, unchecked=[], works_not_read=0)
        return FactoryView(**common, **empty, not_read=[], sources={}, resting=resting)
    if not isinstance(inp.board.value, dict):
        not_read = not_read_for([], inp)
        resting = Resting(works=0, unchecked=[], works_not_read=0)
        sources = _sources([], inp)
        return FactoryView(**common, **empty, not_read=not_read, sources=sources, resting=resting)

    works = _open_works(inp)[0]
    joined: list[WorkFacts] = []
    drawn: list[WorkFacts] = []
    failed: list[NotRead] = []
    # Each Work is tried alone first, so one that throws cannot take the others with it
    for work in works:
        try:
            f = work_facts(work, inp)
            needs = needs_for([f], inp)
            open_unstored_lines(f)
            _work_entries(f)
            joined.append(f)
            rows_for([f], needs, inp)
            drawn.append(f)
        except Exception as error:
            failed.append(_failed(work["key"], error))

    needs = needs_for(joined, inp)
    rows, more_rows = rows_for(drawn, needs, inp)
    not_read = _ordered(not_read_for(joined, inp) + failed)
    resting = resting_for(joined, rows, inp, more_rows)
    return FactoryView(
        **common,
        works=len(works),
        not_read=not_read,
        sources=_sources(joined, inp),
        needs=needs,
        rows=rows,
        more_rows=more_rows,
        resting=resting.model_copy(update={"works_not_read": _works_not_read(not_read)}),
    )
