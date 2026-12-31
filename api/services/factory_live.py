"""Who counts as alive: a session, agent or manager that cannot be shown to be is "not known"."""

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from services.factory_cli import Ran
from services.factory_models import AgentView, LeadState, ManagerView, Sourced

BOARD_MAX_AGE = 30
FIND_MAX_AGE = 30
DIARY_MAX_AGE = 60
AGENT_WRITE_MAX_AGE = 180
CHECK_MAX_AGE = 3600
CLOCK_SLACK = 5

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
