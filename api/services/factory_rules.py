"""The state of each question and of the handover card, as the factory computes them."""

from __future__ import annotations

import re
import shlex
from typing import Optional

from services.factory_cli import REPO_RE
from services.factory_models import CardState, Item, QuestionState

_NUMBER_RE = re.compile(r"[1-9][0-9]*")
# The options of `gh pr merge` that take a value, so that a value is never read as the number
_TAKES = frozenset({"-R", "--repo", "-t", "--subject", "-b", "--body", "--match-head-commit"})


def _command_pull(command: str) -> Optional[tuple[str, int]]:
    try:
        words = shlex.split(command)
    except ValueError:
        return None
    if words[:3] != ["gh", "pr", "merge"]:
        return None
    repo = number = ""
    left = iter(words[3:])
    for word in left:
        name, equals, value = word.partition("=")
        if name in _TAKES:
            value = value if equals else next(left, "")
            repo = value if name in ("-R", "--repo") else repo
        elif not word.startswith("-"):
            number = number or word
    return (repo, int(number)) if _NUMBER_RE.fullmatch(number) else None


def _pull(body: dict) -> Optional[tuple[str, int]]:
    given, act = body.get("pull"), body.get("act")
    if given:
        found = given.get("repo"), given.get("number")
    elif act and act["kind"] == "merge":
        found = _command_pull(act["input"].get("command", ""))
    else:
        found = None
    if not found:
        return None
    repo, number = found
    good = isinstance(repo, str) and REPO_RE.fullmatch(repo) and type(number) is int and number > 0
    return (repo, number) if good else None


def _state(question: Item, mine: list[Item], lapsed: set, used: set) -> str:
    answers = [one for one in mine if one.kind == "answer"]
    grants = [one for one in mine if one.kind == "grant"]
    live = [one for one in grants if one.id not in lapsed]
    if any(one.kind == "settled" for one in mine):
        return "done"
    if live:
        return "done" if live[-1].id in used else "yes_given"
    if not answers:
        return "open"
    newest = answers[-1].body
    if newest.get("no_grant"):
        return "answered_no_grant"
    if question.body.get("act") and grants and newest.get("said") == grants[-1].body.get("said"):
        return "yes_ended"
    return "done"


def questions(items: list[Item]) -> list[QuestionState]:
    """Every question that no later one replaces, the oldest first."""
    ordered = sorted(items, key=lambda one: one.id)
    asked = [one for one in ordered if one.kind == "question"]
    replaced = {one.ref for one in asked}
    lapsed = {one.ref for one in ordered if one.kind == "lapse"}
    used = {one.ref for one in ordered if one.kind == "use"}
    since: dict[str, str] = {}
    found = []
    for one in asked:
        since[one.id] = since.get(one.ref or "", one.at)
        if one.id in replaced:
            continue
        body, act = one.body, one.body.get("act")
        found.append(
            QuestionState(
                id=one.id,
                number=body["number"],
                title=body["title"],
                ask=body["ask"],
                since=since[one.id],
                sort=body["sort"],
                has_act=act is not None,
                is_merge=bool(act) and act["kind"] == "merge",
                pull=_pull(body),
                pick=body.get("pick"),
                state=_state(one, [i for i in ordered if i.ref == one.id], lapsed, used),
            )
        )
    return found


def _kept(one: Item) -> bool:
    return one.role == "tool" and all(
        isinstance(one.body.get(name), str) for name in ("line", "sent_at")
    )


def card(items: list[Item]) -> CardState:
    """The handover card, from the newest entry and the newest approval or hold."""
    ordered = sorted(items, key=lambda one: one.id)
    entry = next((one for one in reversed(ordered) if one.kind == "entry"), None)
    found = next(
        (
            one
            for one in reversed(ordered)
            if one.kind == "card-held" or (one.kind == "approved" and _kept(one))
        ),
        None,
    )
    state, since, choice, in_advance, entry_newer = "none", "", "", False, False
    if found is None:
        if entry:
            state, since = "waiting", entry.at
    elif found.kind == "card-held":
        state, since = "held", found.at
    else:
        choice = entry.body.get("not_ready", "") if entry and not entry.body.get("pick") else ""
        state, since = "choice_open" if choice else "approved", found.at
        in_advance = bool(found.body.get("advance"))
        entry_newer = bool(entry) and entry.id > found.id
    return CardState(
        state=state,
        since=since,
        choice=choice,
        in_advance=in_advance,
        entry_newer=entry_newer,
    )
