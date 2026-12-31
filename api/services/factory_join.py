"""Joins what the sources said into the factory view; what cannot be shown is "not known"."""

import re
from typing import Optional

from services.factory_live import agent_view
from services.factory_models import (
    Inputs,
    LeadState,
    LeadView,
    Need,
    NextView,
    Pull,
    Row,
    StageView,
)
from services.factory_needs import (
    WorkFacts,
    as_dict,
    as_str,
    host_state,
    wrote_recently,
)
from services.factory_rules import has_entry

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
