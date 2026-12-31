"""Joins what the sources said into the factory view; what cannot be shown is "not known"."""

import re
from datetime import datetime
from typing import Iterable, Optional

from services.factory_live import agent_view, manager_view
from services.factory_models import (
    FactoryView,
    Inputs,
    LeadState,
    LeadView,
    ManagerView,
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
    host_state,
    merged_by_report,
    needs_for,
    open_unstored_lines,
    question_pull,
    work_facts,
    wrote_recently,
)
from services.factory_rules import has_entry
from services.factory_unread import (
    board_value,
    join_failed,
    not_read_for,
    open_works,
    ordered,
    work_entries,
    works_not_read,
)

MAX_ROWS = 9
NAME_MAX = 40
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


def resting_for(
    facts: list[WorkFacts],
    rows: list[Row],
    inp: Inputs,
    not_read: list[NotRead],
    more_rows: int = 0,
) -> Resting:
    """The open Works with no row, and the asks of dead or unknown leads that nobody checked."""
    unchecked = []
    merged = merged_by_report(facts)
    for f in sorted(facts, key=lambda one: one.key):
        resting = f.lead in ("ended", "not_known")
        count = len(open_unstored_lines(f, merged, inp)) if resting else 0
        if count:
            name = as_str(f.work.get("title")) or f.key
            unchecked.append(Unchecked(work_key=f.key, work_name=name, count=count))
    return Resting(
        works=len(open_works(inp)[0]) - len(rows) - more_rows,
        unchecked=unchecked,
        works_not_read=works_not_read(not_read),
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
    pulls |= set(filter(None, (question_pull(q) for f in facts for q in f.questions)))
    newest = {
        "board": _newest([inp.board]),
        "manager": _newest([inp.manager_find]),
        "agents": _newest(inp.diaries.get(f.key) for f in facts),
        "code host": _newest(inp.hosts.get(key) for key in pulls),
    }
    return {name: at for name, at in newest.items() if at}


def _unbuilt(inp: Inputs, error: Exception) -> FactoryView:
    why = f"the view could not be built: {type(error).__name__}"
    return FactoryView(
        read_at=inp.now,
        installed=inp.installed,
        reading=inp.reading,
        manager=ManagerView(state="not_known"),
        works=None,
        not_read=[NotRead(source="board", work_key=None, why=why)],
        sources={},
        needs=[],
        rows=[],
        more_rows=0,
        resting=Resting(works=0, unchecked=[], works_not_read=0),
    )


def build_view(inp: Inputs) -> FactoryView:
    """Joins every source into the answer, and never raises."""
    try:
        return _joined_view(inp)
    except Exception as error:
        return _unbuilt(inp, error)


def _joined_view(inp: Inputs) -> FactoryView:
    """A Work that throws is listed and spares the rest."""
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
    if board_value(inp) is None:
        not_read = not_read_for([], inp)
        resting = Resting(works=0, unchecked=[], works_not_read=0)
        sources = _sources([], inp)
        return FactoryView(**common, **empty, not_read=not_read, sources=sources, resting=resting)

    works = open_works(inp)[0]
    joined: list[WorkFacts] = []
    drawn: list[WorkFacts] = []
    failed: list[NotRead] = []
    # Each Work is tried alone first, so one that throws cannot take the others with it
    for work in works:
        try:
            f = work_facts(work, inp)
            needs = needs_for([f], inp)
            open_unstored_lines(f, merged_by_report([f]), inp)
            work_entries(f, inp)
            joined.append(f)
            rows_for([f], needs, inp)
            drawn.append(f)
        except Exception as error:
            failed.append(join_failed(work["key"], error))

    needs = needs_for(joined, inp)
    rows, more_rows = rows_for(drawn, needs, inp)
    not_read = ordered(not_read_for(joined, inp) + failed)
    resting = resting_for(joined, rows, inp, not_read, more_rows)
    return FactoryView(
        **common,
        works=len(works),
        not_read=not_read,
        sources=_sources(joined, inp),
        needs=needs,
        rows=rows,
        more_rows=more_rows,
        resting=resting,
    )
