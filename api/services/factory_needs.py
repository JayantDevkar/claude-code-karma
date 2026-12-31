"""What needs the user: one item for one decision, and a Work that cannot be read is never "nothing"."""

import re
from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict

from services.factory_live import (
    AGENT_WRITE_MAX_AGE,
    BOARD_MAX_AGE,
    _age,
    _stale,
    _trusted,
    from_future,
    lead_state,
)
from services.factory_models import (
    CardState,
    Inputs,
    LeadState,
    Need,
    PullRef,
    Pulls,
    QuestionState,
    Reading,
    Sourced,
    Step,
    writable,
)
from services.factory_rules import BadRecord, card, pulls, questions, steps

HOST_MAX_AGE = 240

_KINDS = ("card", "step", "review", "yes", "choice", "prompt", "unstored")
_BLOCKING = frozenset({"card", "step", "yes", "choice", "prompt"})
# What a lead stopped at a prompt can be waiting on
_EXPLAINS = frozenset({"card", "step", "yes", "choice"})
_WAITING = frozenset({"open", "answered_no_grant", "yes_ended"})
_CLOSED_LINE = ("decided", "fact", "answered")
_NO_CARD = CardState(state="none", since="", choice="", in_advance=False, entry_newer=False)
PullKey = tuple[str, int]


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


def as_dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def as_str(value: Any) -> str:
    return writable(value) if isinstance(value, str) else ""


def wrote_recently(diary: Optional[Sourced], now: datetime) -> bool:
    agents = as_dict(diary.value if diary else None).get("agents")
    for agent in agents if isinstance(agents, list) else []:
        wrote = _trusted(as_dict(agent).get("last_at"), now)
        if wrote is not None and _age(wrote, now) < AGENT_WRITE_MAX_AGE:
            return True
    return False


def board_age(inp: Inputs) -> Optional[float]:
    good_at = inp.board.good_at
    return None if good_at is None or good_at.utcoffset() is None else _age(good_at, inp.now)


def board_is_old(inp: Inputs) -> bool:
    age = board_age(inp)
    return age is None or age > BOARD_MAX_AGE or from_future(age)


def work_facts(work: dict, inp: Inputs) -> WorkFacts:
    key, lead = as_str(work.get("key")), as_dict(work.get("lead"))
    raw, note = ("" if lead.get(name) is None else lead[name] for name in ("state", "note"))
    wrote = wrote_recently(inp.diaries.get(key), inp.now)
    state = lead_state(raw, note, board_age(inp), wrote)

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


def _noted(f: WorkFacts) -> bool:
    """The board adds a note to a lead it is not sure about."""
    return bool(as_dict(f.work.get("lead")).get("note"))


def _need(
    *,
    f: WorkFacts,
    now: datetime,
    kind: str,
    ref: str,
    handle: str,
    act: str,
    at: Any,
    **given: Any,
) -> Need:
    since = _trusted(at, now)
    fields: dict[str, Any] = {
        "id": f"{kind}:{f.key}:{ref}",
        "handle": handle,
        "kind": kind,
        "act": act,
        "work_key": f.key,
        "work_name": as_str(f.work.get("title")) or f.key,
        "since": since,
        "since_known": since is not None,
        "blocks": kind in _BLOCKING and f.lead in ("idle", "waits_for_you") and not _noted(f),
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
    return [
        _need(
            f=f,
            now=now,
            kind=kind,
            ref="card",
            handle=handle,
            act=act,
            at=_entry_at(f),
            goes_to=goes_to,
        )
    ]


def _due_steps(f: WorkFacts) -> list[Step]:
    """The steps that are items of their own: a waiting card holds the steps only an entry lists."""
    folded = f.card.state == "waiting"
    return [
        step
        for step in f.steps
        if step.state == "open" and step.when == "now" and (step.own or not folded)
    ]


def _step_needs(f: WorkFacts, now: datetime) -> list[Need]:
    return [
        _need(
            f=f,
            now=now,
            kind="step",
            ref=str(step.number),
            handle=f"{f.key} step {step.number}",
            act=step.what,
            at=_entry_at(f) if step.listed_again else step.since,
            goes_to="Do it, then tell the manager",
        )
        for step in _due_steps(f)
    ]


def host_state(key: PullKey, inp: Inputs) -> tuple[str, str]:
    """The host's last state of a pull request, and how far it can be shown as draft or open."""
    source = inp.hosts.get(key)
    value = as_dict(source.value if source else None)
    state, draft = as_str(value.get("state")), value.get("isDraft")
    # A closed one can be reopened, so only a fresh answer says it is closed
    if state == "CLOSED" and _stale(source.good_at, inp.now, HOST_MAX_AGE):
        return "", "not_read"
    if (
        state != "OPEN"
        or not isinstance(draft, bool)
        or _stale(source.good_at, inp.now, HOST_MAX_AGE)
    ):
        return state, "not_read"
    return state, "draft" if draft else "open"


def question_pull(q: QuestionState) -> Optional[PullKey]:
    """The pull request a question names, spelled as the reports' pull requests are."""
    return (q.pull[0].lower(), q.pull[1]) if q.pull else None


def waiting_merge_pull(q: QuestionState) -> Optional[PullKey]:
    """The pull request a waiting merge question is about."""
    return question_pull(q) if q.state in _WAITING and q.is_merge else None


def merged_by_report(facts: list[WorkFacts]) -> set[PullKey]:
    """The pull requests that any Work's report says are on main."""
    return {(p.repo, p.number) for f in facts for p in f.pulls.found if p.stage == "main"}


def _asks_a_done_merge(q: QuestionState, merged: set[PullKey], inp: Inputs) -> bool:
    """Whether the pull request a merge question is about is already merged."""
    pull = question_pull(q) if q.is_merge else None
    return pull is not None and (pull in merged or host_state(pull, inp)[0] == "MERGED")


def _question_needs(
    f: WorkFacts, merged: set[PullKey], inp: Inputs
) -> list[tuple[Optional[PullKey], Need]]:
    """Each waiting question's need, with the pull request a merge question is about."""
    found = []
    for q in f.questions:
        if q.state not in _WAITING or _asks_a_done_merge(q, merged, inp):
            continue
        pull = waiting_merge_pull(q)
        handle = f"{f.key} {q.number}"
        ask = q.ask or q.title or "A question with no text"
        act, goes_to = ask, f"Answer the manager with {handle}"
        if q.sort == "action":
            kind, goes_to = "step", "Do it, then tell the manager"
        elif q.has_act:
            kind = "yes"
            act = "Your yes ended; it may need another" if q.state == "yes_ended" else ask
        else:
            kind = "choice"
        pick = "" if q.pick is None else f"option {q.pick}"
        need = _need(
            f=f,
            now=inp.now,
            kind=kind,
            ref=q.id,
            handle=handle,
            act=act,
            at=q.since,
            goes_to=goes_to,
            pick=pick,
        )
        found.append((pull, need))
    return found


def _review_needs(f: WorkFacts, merged: set[PullKey], inp: Inputs) -> list[tuple[PullKey, Need]]:
    found = []
    for pull in f.pulls.found:
        key = pull.repo, pull.number
        state, shown = host_state(key, inp)
        if pull.stage != "pull request" or key in merged or state in ("MERGED", "CLOSED"):
            continue
        ref = f"{pull.repo}#{pull.number}"
        # With no host answer the words must not claim it is a draft
        act = "Draft pull request is ready" if shown == "draft" else "Pull request is ready"
        need = _need(
            f=f,
            now=inp.now,
            kind="review",
            ref=ref,
            handle=f"{pull.repo.split('/')[-1]}#{pull.number}",
            act=act,
            at=pull.since,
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


def _stored(f: WorkFacts, merged: set[PullKey], inp: Inputs) -> Optional[re.Pattern]:
    """Matches a line that names something the Work stores and that still stands."""
    # A finished question asks nothing, so a line that names it is a new ask
    standing = _WAITING | {"yes_given"}
    names = [
        rf"{q.number}(?!\d)"
        for q in f.questions
        if q.state in standing and not _asks_a_done_merge(q, merged, inp)
    ]
    if f.card.state in ("waiting", "choice_open"):
        names.append(r"card(?!\w)")
    names += [rf"step {step.number}(?!\d)" for step in _due_steps(f)]
    if not names:
        return None
    return re.compile(rf"(?<![\w-]){re.escape(f.key)} (?:{'|'.join(names)})")


def open_unstored_lines(f: WorkFacts, merged: set[PullKey], inp: Inputs) -> dict[str, dict]:
    """The board lines still open that name nothing the Work stores, by id."""
    lines = as_dict(f.work.get("needs_you")).get("lines")
    message_asked = any(q.sort == "message" and q.state in _WAITING for q in f.questions)
    stored = _stored(f, merged, inp)
    found: dict[str, dict] = {}
    for index, one in enumerate(lines if isinstance(lines, list) else []):
        # A state this reader does not know is shown, never dropped
        if not isinstance(one, dict) or one.get("state") in _CLOSED_LINE:
            continue
        send = one.get("sort") == "send"
        text = "" if send else as_str(one.get("text"))
        if (send and message_asked) or (stored and stored.search(text)):
            continue
        ref = name = as_str(one.get("id")) or f"line-{index}"
        copy = 1
        # Two different asks under one id are both kept
        while name in found and found[name].get("text") != one.get("text"):
            copy += 1
            name = f"{ref}-{copy}"
        found[name] = one
    return found


def _line_needs(f: WorkFacts, merged: set[PullKey], inp: Inputs) -> list[Need]:
    if f.lead not in ("working", "idle", "waits_for_you"):
        return []
    at = as_dict(f.work.get("needs_you")).get("at")
    found = []
    for ref, one in open_unstored_lines(f, merged, inp).items():
        # A send line's words are the message itself, which is never shown
        send = one.get("sort") == "send"
        text = "" if send else as_str(one.get("text"))
        need = _need(
            f=f,
            now=inp.now,
            kind="unstored",
            ref=ref,
            handle=f"{f.key} report",
            act=text or ("A message waits to be sent" if send else "An ask with no text"),
            at=at,
            goes_to="Answer in its session",
            confirmed=False,
            pick=as_str(one.get("pick")),
        )
        found.append(need)
    return found


def _prompt_need(f: WorkFacts, now: datetime) -> Need:
    return _need(
        f=f,
        now=now,
        kind="prompt",
        ref="session",
        handle=f"{f.key} session",
        act="Its lead waits at a prompt",
        at=as_dict(f.work.get("needs_you")).get("at"),
        goes_to="Open its session and answer",
        confirmed=not _noted(f),
    )


def _age_order(need: Need) -> tuple:
    return need.since is None, need.since or datetime.min.replace(tzinfo=timezone.utc), need.id


def _handle_order(need: Need) -> tuple[str, int]:
    return need.work_key, int(need.handle.rsplit(" ", 1)[1])


def _unconfirmed(need: Need) -> Need:
    """A need as an old board shows it: nothing is claimed to be stopped."""
    update: dict[str, Any] = {"blocks": False}
    if need.kind == "prompt":
        update["confirmed"] = False
    return need.model_copy(update=update)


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
        # Filed under the first Work by key, dated by the oldest report
        review = min(named, key=lambda one: one.work_key)
        oldest = min(named, key=_age_order)
        update: dict[str, Any] = {"since": oldest.since, "since_known": oldest.since_known}
        if key in merges:
            yeses = sorted(merges[key], key=_handle_order)
            *first, last = [one.handle for one in yeses]
            handles = f"{', '.join(first)} and {last}" if first else last
            update |= {
                "act": "Review, then say yes to the merge",
                "goes_to": f"{review.goes_to}, then answer the manager with {handles}",
                "blocks": any(one.blocks for one in yeses),
            }
        found.append(review.model_copy(update=update))
    return found


def _order(needs: list[Need]) -> list[Need]:
    return sorted(needs, key=lambda n: (not n.blocks, _KINDS.index(n.kind), *_age_order(n)))


def needs_for(facts: list[WorkFacts], inp: Inputs) -> list[Need]:
    merged = merged_by_report(facts)
    alone: list[Need] = []
    reviews: list[tuple[PullKey, Need]] = []
    asked: list[tuple[Optional[PullKey], Need]] = []
    # A Work with no key has no handle to show; its record is already not read
    keyed = [f for f in facts if f.key]
    for f in keyed:
        alone += _card_needs(f, inp.now) + _step_needs(f, inp.now) + _line_needs(f, merged, inp)
        reviews += _review_needs(f, merged, inp)
        asked += _question_needs(f, merged, inp)
    waited_on = alone + [need for _, need in asked]
    explained = {need.work_key for need in waited_on if need.kind in _EXPLAINS}
    alone += [
        _prompt_need(f, inp.now)
        for f in keyed
        if f.lead == "waits_for_you" and f.key not in explained
    ]
    found = alone + _merge_decisions(reviews, asked)
    if board_is_old(inp):
        found = [_unconfirmed(need) for need in found]
    return _order(found)
