"""Joins what the sources said into the factory view; what cannot be shown is "not known"."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any, Optional

from services.factory_cli import Ran
from services.factory_models import (
    AgentView,
    Inputs,
    LeadState,
    LeadView,
    ManagerView,
    Need,
    NextView,
    Pull,
    Row,
    Sourced,
    StageView,
)
from services.factory_rules import has_entry

if TYPE_CHECKING:
    from services.factory_needs import WorkFacts

BOARD_MAX_AGE = 30
FIND_MAX_AGE = 30
DIARY_MAX_AGE = 60
AGENT_WRITE_MAX_AGE = 180
CHECK_MAX_AGE = 3600
CLOCK_SLACK = 5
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

_LAST_CHECK_RE = re.compile(r"last check:[ \t]*([^\n]*)")
_CLOCK_RE = re.compile(
    r"(?:(\d{4})-)?(\d\d)-(\d\d)(?:[ \t]|(?<=\d{4}-\d\d-\d\d)T)(\d\d):(\d\d)(?!\d)"
    r"(?::(\d\d)(?:\.\d+)?)?(Z|[+-]\d\d(?::?\d\d)?)?"
)


def _age(then: datetime, now: datetime) -> float:
    return (now - then).total_seconds()


def _from_future(age: float) -> bool:
    return age < -CLOCK_SLACK


def _stale(then: Optional[datetime], now: datetime, max_age: float) -> bool:
    """True when a source's time is missing, naive, too old or from the future."""
    if then is None or then.utcoffset() is None:
        return True
    age = _age(then, now)
    return age > max_age or _from_future(age)


def parse_at(text: Any) -> Optional[datetime]:
    """An aware UTC time from ISO text that names its zone, else None."""
    if not isinstance(text, str):
        return None
    try:
        at = datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith("Z") else text)
        return at.astimezone(timezone.utc) if at.tzinfo else None
    except (ValueError, OverflowError):
        return None


def _trusted(text: Any, now: datetime) -> Optional[datetime]:
    """A stored time that can be read and is not from the future."""
    at = parse_at(text)
    return None if at is None or _from_future(_age(at, now)) else at


def lead_state(
    raw: str, note: str, board_age: Optional[float], agent_wrote_recently: bool
) -> LeadState:
    if not isinstance(raw, str) or not isinstance(note, str):
        return "not_known"
    if raw == "waiting" or raw.startswith("blocked"):
        return "waits_for_you"
    if board_age is None or board_age > BOARD_MAX_AGE or _from_future(board_age) or note:
        return "not_known"
    if raw in ("busy", "running"):
        return "working"
    if raw == "idle":
        return "idle"
    if raw == "not running" and not agent_wrote_recently:
        return "ended"
    return "not_known"


def _role(kind: Any) -> str:
    if not isinstance(kind, str):
        return ""
    name = kind.removeprefix("factory:").replace("-", " ")
    return name[:1].upper() + name[1:]


def agent_view(diary: Optional[Sourced], now: datetime) -> AgentView:
    unknown = AgentView(state="not_known")
    if diary is None or _stale(diary.good_at, now, DIARY_MAX_AGE):
        return unknown
    value = diary.value
    if not isinstance(value, dict) or value.get("problems") != []:
        return unknown
    agents = value.get("agents")
    if not isinstance(agents, list):
        return unknown

    working: list[tuple[datetime, dict]] = []
    unended: list[Optional[datetime]] = []
    for agent in agents:
        if not isinstance(agent, dict):
            unended.append(None)
            continue
        wrote = _trusted(agent.get("last_at"), now)
        ended = _trusted(agent.get("ended"), now)
        bad_write = wrote is None and agent.get("last_at") not in (None, "")
        open_or_woken = ended is None or (wrote is not None and wrote > ended)
        recent = wrote is not None and _age(wrote, now) < AGENT_WRITE_MAX_AGE
        if recent and open_or_woken:
            working.append((wrote, agent))
        elif open_or_woken or bad_write:
            unended.append(wrote)

    if working:
        wrote, newest = max(working, key=lambda pair: pair[0])
        return AgentView(
            state="working",
            role=_role(newest.get("subagent_type")),
            since=parse_at(newest.get("started")),
            more=len(working) - 1,
        )
    if unended:
        return AgentView(state="not_known", last_wrote=max(filter(None, unended), default=None))
    return AgentView(state="none")


def parse_clock(notes: Optional[str], now: datetime) -> Optional[datetime]:
    """The manager's "last check:" time, local unless it names an offset."""
    line = _LAST_CHECK_RE.search(notes or "")
    found = _CLOCK_RE.match(line.group(1)) if line else None
    if not found:
        return None
    year, month, day, hour, minute, second, zone = found.groups()

    def at(in_year: int) -> Optional[datetime]:
        try:
            when = datetime(in_year, int(month), int(day), int(hour), int(minute), int(second or 0))
            if zone:
                digits = zone[1:].replace(":", "").ljust(4, "0")  # 3.10 needs HH:MM
                offset = zone if zone == "Z" else f"{zone[0]}{digits[:2]}:{digits[2:]}"
                return parse_at(when.isoformat() + offset)
            return when.astimezone(timezone.utc)
        except (ValueError, OverflowError, OSError):
            return None

    if year:
        return at(int(year))
    this_year = now.astimezone().year
    when = at(this_year)
    if when is None or when - now > timedelta(days=1):
        return at(this_year - 1)
    return when


def manager_view(find: Sourced, notes: Optional[str], now: datetime) -> ManagerView:
    ran = find.value
    if not isinstance(ran, Ran):
        return ManagerView(state="not_known")
    name = next(iter(ran.out.splitlines()), "")
    if _stale(find.good_at, now, FIND_MAX_AGE):
        return ManagerView(state="not_known", name=name)
    if ran.code == 7:
        return ManagerView(state="stopped", name=name)
    if ran.code not in (0, 3):
        return ManagerView(state="not_known", name=name)
    checked = parse_clock(notes, now)
    if checked is not None and checked > now:
        state = "not_known"
    elif checked is not None and _age(checked, now) < CHECK_MAX_AGE:
        state = "watching"
    else:
        state = "quiet"
    return ManagerView(state=state, name=name, last_check=checked)


def short_name(title: str) -> str:
    text = " ".join(title.split())
    if len(text) <= NAME_MAX:
        return text
    space = text.rfind(" ", 0, NAME_MAX + 1)
    return text[: space if space > 0 else NAME_MAX] + "…"


def _reached(pull: Pull, inp: Inputs) -> tuple[int, str]:
    """The step one pull request supports, and why it could be no higher."""
    # Imported here and in _row: factory_needs imports this module
    from services.factory_needs import HOST_MAX_AGE, _host

    if pull.stage == "main":
        return 6, ""
    key = pull.repo, pull.number
    source = inp.hosts.get(key)
    # Even a merge needs a fresh answer before the bar claims it
    if source is None or _stale(source.good_at, inp.now, HOST_MAX_AGE):
        return 4, "not_read"
    state, shown = _host(key, inp)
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
    if stage.known and stage.step + 1 < len(_STEPS):
        return NextView(text=_STEPS[stage.step + 1], need_id=None, inferred=True)
    return NextView(text="not known", need_id=None, inferred=False)


def _row(f: WorkFacts, need: Optional[Need], inp: Inputs) -> Row:
    from services.factory_needs import _dict, _str, _wrote_recently

    lead = _dict(f.work.get("lead"))
    raw = _str(lead.get("state"))
    session = _str(lead.get("session"))
    repos = f.work.get("repos")
    first_repo = repos[0] if isinstance(repos, list) and repos else ""
    title = _str(f.work.get("title")) or f.key
    wrote = _wrote_recently(inp.diaries.get(f.key), inp.now)
    stage = stage_for(f, inp)
    return Row(
        work_key=f.key,
        name=short_name(title),
        title=title,
        repo=_str(lead.get("repo")) or _str(first_repo),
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
    """The rows shown and how many more there are; a row with a need is never folded away."""
    first: dict[str, tuple[int, Need]] = {}
    for index, need in enumerate(needs):
        first.setdefault(need.work_key, (index, need))

    def order(f: WorkFacts) -> tuple[bool, int, str]:
        if f.key in first:
            return False, first[f.key][0], f.key
        return True, _LEAD_ORDER.index(f.lead), f.key

    listed = sorted((f for f in facts if f.lead != "ended" or f.key in first), key=order)
    shown = listed[: max(MAX_ROWS, sum(f.key in first for f in listed))]
    rows = [_row(f, first.get(f.key, (0, None))[1], inp) for f in shown]
    return rows, len(listed) - len(shown)
