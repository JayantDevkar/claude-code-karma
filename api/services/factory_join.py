"""Joins what the sources said into the factory view; what cannot be shown is "not known"."""

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict

from services.factory_cli import Ran
from services.factory_models import (
    AgentView,
    CardState,
    Inputs,
    LeadState,
    ManagerView,
    Need,
    PullRef,
    Pulls,
    QuestionState,
    Reading,
    Sourced,
    Step,
)
from services.factory_rules import BadRecord, card, pulls, questions, steps

BOARD_MAX_AGE = 30
FIND_MAX_AGE = 30
DIARY_MAX_AGE = 60
AGENT_WRITE_MAX_AGE = 180
CHECK_MAX_AGE = 3600
CLOCK_SLACK = 5
HOST_MAX_AGE = 240

_KINDS = ("card", "step", "review", "yes", "choice", "prompt", "unstored")
_BLOCKING = frozenset({"card", "step", "yes", "choice", "prompt"})
# What a lead stopped at a prompt can be waiting on
_EXPLAINS = frozenset({"card", "step", "yes", "choice"})
_WAITING = frozenset({"open", "answered_no_grant", "yes_ended"})
_NO_CARD = CardState(state="none", since="", choice="", in_advance=False, entry_newer=False)
PullKey = tuple[str, int]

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


class WorkFacts(BaseModel):
    """One Work's board entry and everything read about it."""

    model_config = ConfigDict(frozen=True)

    work: dict[str, Any]
    key: str
    reading: Reading
    questions: list[QuestionState] = []
    card: CardState = _NO_CARD
    steps: list[Step] = []
    pulls: Pulls = Pulls()
    lead: LeadState = "not_known"


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _str(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _wrote_recently(diary: Optional[Sourced], now: datetime) -> bool:
    agents = _dict(diary.value if diary else None).get("agents")
    for agent in agents if isinstance(agents, list) else []:
        wrote = _trusted(_dict(agent).get("last_at"), now)
        if wrote is not None and _age(wrote, now) < AGENT_WRITE_MAX_AGE:
            return True
    return False


def work_facts(work: dict, inp: Inputs) -> WorkFacts:
    key, lead = _str(work.get("key")), _dict(work.get("lead"))
    raw, note = ("" if lead.get(name) is None else lead[name] for name in ("state", "note"))
    good_at = inp.board.good_at
    board_age = None if good_at is None or good_at.utcoffset() is None else _age(good_at, inp.now)
    state = lead_state(raw, note, board_age, _wrote_recently(inp.diaries.get(key), inp.now))

    reading = inp.records.get(key) if key else None
    if reading is None:
        reading = Reading(state="not_read", why="no reading" if key else "no key")
    found: dict[str, Any] = {}
    if reading.state == "read":
        try:
            found = {
                "questions": questions(reading.items),
                "card": card(reading.items),
                "steps": steps(reading.items),
                "pulls": pulls(reading.items),
            }
        # A record that breaks the rules must never pass as one with nothing in it
        except Exception as error:
            why = str(error) if isinstance(error, BadRecord) else type(error).__name__
            reading = Reading(state="not_read", why=why)
    return WorkFacts(work=work, key=key, reading=reading, lead=state, **found)


def _need(
    f: WorkFacts, now: datetime, kind: str, ref: str, handle: str, act: str, at: Any, **given: Any
) -> Need:
    since = _trusted(at, now)
    fields: dict[str, Any] = {
        "id": f"{kind}:{f.key}:{ref}",
        "handle": handle,
        "kind": kind,
        "act": act,
        "work_key": f.key,
        "work_name": _str(f.work.get("title")) or f.key,
        "since": since,
        "since_known": since is not None,
        "blocks": kind in _BLOCKING and f.lead in ("idle", "waits_for_you"),
        "confirmed": True,
    }
    return Need(**{**fields, **given})


def _entry_at(f: WorkFacts) -> str:
    entries = [one for one in f.reading.items if one.kind == "entry"]
    return max(entries, key=lambda one: one.id).at if entries else ""


def _card_needs(f: WorkFacts, now: datetime) -> list[Need]:
    if f.card.state == "waiting":
        kind, act = "card", "Approve the handover card"
    elif f.card.state == "choice_open":
        kind, act = "choice", f.card.choice
    else:
        return []
    handle, goes_to = f"{f.key} card", "Tell the manager"
    return [_need(f, now, kind, "card", handle, act, _entry_at(f), goes_to=goes_to)]


def _step_needs(f: WorkFacts, now: datetime) -> list[Need]:
    if f.card.state == "waiting":
        return []
    return [
        _need(
            f,
            now,
            "step",
            str(step.number),
            f"{f.key} step {step.number}",
            step.what,
            _entry_at(f) if step.listed_again else step.since,
            goes_to="Do it, then tell the manager",
        )
        for step in f.steps
        if step.state == "open" and step.when == "now"
    ]


def _host(key: PullKey, inp: Inputs) -> tuple[str, str]:
    """The host's last state of a pull request, and how far it can be shown as draft or open."""
    source = inp.hosts.get(key)
    value = _dict(source.value if source else None)
    state, draft = _str(value.get("state")), value.get("isDraft")
    if (
        state != "OPEN"
        or not isinstance(draft, bool)
        or _stale(source.good_at, inp.now, HOST_MAX_AGE)
    ):
        return state, "not_read"
    return state, "draft" if draft else "open"


def _question_needs(
    f: WorkFacts, merged: set[PullKey], inp: Inputs
) -> list[tuple[Optional[PullKey], Need]]:
    """Each waiting question's need, with the pull request a merge question is about."""
    found = []
    for q in f.questions:
        if q.state not in _WAITING:
            continue
        pull = (q.pull[0].lower(), q.pull[1]) if q.is_merge and q.pull else None
        if pull and (pull in merged or _host(pull, inp)[0] == "MERGED"):
            continue
        handle = f"{f.key} {q.number}"
        act, goes_to = q.ask, f"Answer the manager with {handle}"
        if q.sort == "action":
            kind, goes_to = "step", "Do it, then tell the manager"
        elif q.has_act:
            kind = "yes"
            act = "Your yes ended; it may need another" if q.state == "yes_ended" else q.ask
        else:
            kind = "choice"
        pick = "" if q.pick is None else f"option {q.pick}"
        need = _need(f, inp.now, kind, q.id, handle, act, q.since, goes_to=goes_to, pick=pick)
        found.append((pull, need))
    return found


def _review_needs(f: WorkFacts, merged: set[PullKey], inp: Inputs) -> list[tuple[PullKey, Need]]:
    found = []
    for pull in f.pulls.found:
        key = pull.repo, pull.number
        state, shown = _host(key, inp)
        if pull.stage != "pull request" or key in merged or state in ("MERGED", "CLOSED"):
            continue
        ref = f"{pull.repo}#{pull.number}"
        # With no host answer the words must not claim it is a draft
        act = "Draft pull request is ready" if shown == "draft" else "Pull request is ready"
        need = _need(
            f,
            inp.now,
            "review",
            ref,
            f"{pull.repo.split('/')[-1]}#{pull.number}",
            act,
            pull.since,
            goes_to=f"Open #{pull.number} on GitHub",
            pr=PullRef(
                repo=pull.repo,
                number=pull.number,
                state=shown,
                link=f"https://github.com/{pull.repo}/pull/{pull.number}",
            ),
        )
        found.append((key, need))
    return found


def _stored(text: str, f: WorkFacts) -> bool:
    numbers = {
        one.body.get("number")
        for one in f.reading.items
        if f.reading.state == "read" and one.kind == "question"
    }
    return any(
        re.search(rf"(?<![\w-]){re.escape(f.key)} {number}(?!\d)", text) for number in numbers
    )


def _line_needs(f: WorkFacts, now: datetime) -> list[Need]:
    if f.lead not in ("working", "idle", "waits_for_you"):
        return []
    needs_you = _dict(f.work.get("needs_you"))
    lines = needs_you.get("lines")
    message_asked = any(q.sort == "message" and q.state in _WAITING for q in f.questions)
    found: dict[str, Need] = {}
    for index, one in enumerate(lines if isinstance(lines, list) else []):
        if not isinstance(one, dict) or one.get("state", "open") not in ("open", "answered?"):
            continue
        # A send line's words are the message itself, which is never shown
        send = one.get("sort") == "send"
        text = "" if send else _str(one.get("text"))
        if (send and message_asked) or (text and _stored(text, f)):
            continue
        ref = _str(one.get("id")) or f"line-{index}"
        found[ref] = _need(
            f,
            now,
            "unstored",
            ref,
            f"{f.key} report",
            text or "A message waits to be sent",
            needs_you.get("at"),
            goes_to="Answer in its session",
            confirmed=False,
            pick=_str(one.get("pick")),
        )
    return list(found.values())


def _prompt_need(f: WorkFacts, now: datetime) -> Need:
    return _need(
        f,
        now,
        "prompt",
        "session",
        f"{f.key} session",
        "Its lead waits at a prompt",
        _dict(f.work.get("needs_you")).get("at"),
        goes_to="Open its session and answer",
        confirmed=not _dict(f.work.get("lead")).get("note"),
    )


def _age_order(need: Need) -> tuple:
    return need.since is None, need.since or datetime.min.replace(tzinfo=timezone.utc), need.id


def _merge_decisions(
    reviews: list[tuple[PullKey, Need]], asked: list[tuple[Optional[PullKey], Need]]
) -> list[Need]:
    """One need for each pull request under review; a waiting yes to its merge joins it."""
    by_pull: dict[PullKey, list[Need]] = {}
    for key, need in reviews:
        by_pull.setdefault(key, []).append(need)
    merges: dict[PullKey, list[Need]] = {}
    found = []
    for key, need in asked:
        if key in by_pull:
            merges.setdefault(key, []).append(need)
        else:
            found.append(need)
    for key, named in by_pull.items():
        review = min(named, key=_age_order)
        if key in merges:
            # It is filed under the Work whose session asked, a stopped one first
            yes = min(merges[key], key=lambda one: (not one.blocks, *_age_order(one)))
            review = review.model_copy(
                update={
                    "id": f"review:{yes.work_key}:{key[0]}#{key[1]}",
                    "work_key": yes.work_key,
                    "work_name": yes.work_name,
                    "act": "Review, then say yes to the merge",
                    "goes_to": f"{review.goes_to}, then answer the manager with {yes.handle}",
                    "blocks": yes.blocks,
                }
            )
        found.append(review)
    return found


def _order(needs: list[Need]) -> list[Need]:
    return sorted(needs, key=lambda n: (not n.blocks, _KINDS.index(n.kind), *_age_order(n)))


def needs_for(facts: list[WorkFacts], inp: Inputs) -> list[Need]:
    merged = {(p.repo, p.number) for f in facts for p in f.pulls.found if p.stage == "main"}
    alone: list[Need] = []
    reviews: list[tuple[PullKey, Need]] = []
    asked: list[tuple[Optional[PullKey], Need]] = []
    # A Work with no key has no handle to show; its record is already not read
    keyed = [f for f in facts if f.key]
    for f in keyed:
        alone += _card_needs(f, inp.now) + _step_needs(f, inp.now) + _line_needs(f, inp.now)
        reviews += _review_needs(f, merged, inp)
        asked += _question_needs(f, merged, inp)
    waited_on = alone + [need for _, need in asked]
    explained = {need.work_key for need in waited_on if need.kind in _EXPLAINS}
    alone += [
        _prompt_need(f, inp.now)
        for f in keyed
        if f.lead == "waits_for_you" and f.key not in explained
    ]
    return _order(alone + _merge_decisions(reviews, asked))
