"""States as the factory computes them; `yes_given` says a yes stands, not that it is unused."""

from __future__ import annotations

import re
import shlex
from typing import Optional

from services.factory_cli import REPO_RE
from services.factory_models import CardState, Item, QuestionState

_NUMBER_RE = re.compile(r"[0-9]+")
# The options of `gh pr merge` that take a value, so that a value is never read as the number
_REPO = ("-R", "--repo")
_TAKES = frozenset(
    {*_REPO, "-t", "--subject", "-b", "--body", "-F", "--body-file", "-A", "--author-email"}
    | {"--match-head-commit"}
)
# The characters shlex gives as tokens of their own when unquoted
_PUNCTUATION = frozenset("();<>|&")
# The short options of `gh pr merge` that take no value
_BOOLEAN = frozenset("dmrs")
_QUOTED_RE = re.compile(r"""'[^']*'|"(?:\\.|[^"\\])*\"""")


class BadRecord(Exception):
    """A known item has a shape this reader cannot trust, so the Work's record is shown as not read."""


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _words(command: str) -> Optional[list[str]]:
    """The command's words, or None when the shell would do more than run them."""
    # Both run inside double quotes too
    if "`" in command or "$(" in command:
        return None
    lex = shlex.shlex(command, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    lex.commenters = ""
    try:
        words = list(lex)
    except ValueError:
        return None
    return None if any(word and set(word) <= _PUNCTUATION for word in words) else words


def _command_pull(command: str) -> Optional[tuple[str, int]]:
    """The pull request of a command that is exactly one `gh pr merge` call."""
    command = command.replace("\\\n", " ").strip()
    # A newline outside quotes starts another command, which shlex reads as a space
    if "\n" in _QUOTED_RE.sub("", command):
        return None
    words = _words(command)
    if words is None or words[:3] != ["gh", "pr", "merge"]:
        return None
    repos, numbers = [], []
    left = iter(words[3:])
    for word in left:
        name, equals, value = word.partition("=")
        if name in _TAKES:
            value = value if equals else next(left, "")
            if name in _REPO:
                repos.append(value)
        elif word.startswith("-"):
            # A joined option that takes a value would take the next word
            if not word.startswith("--") and len(name) > 2 and not set(name[1:]) <= _BOOLEAN:
                return None
        elif _NUMBER_RE.fullmatch(word):
            numbers.append(word)
    return (repos[0], int(numbers[0])) if len(repos) == len(numbers) == 1 else None


def _pull(body: dict, act: Optional[dict]) -> Optional[tuple[str, int]]:
    given = body.get("pull")
    found = None
    if isinstance(given, dict):
        found = given.get("repo"), given.get("number")
    elif act and act.get("kind") == "merge":
        inputs = act.get("input")
        command = inputs.get("command") if isinstance(inputs, dict) else None
        found = _command_pull(command) if isinstance(command, str) else None
    if not found:
        return None
    repo, number = found
    good = isinstance(repo, str) and REPO_RE.fullmatch(repo) and type(number) is int and number > 0
    return (repo, number) if good else None


def _act(body: dict) -> Optional[dict]:
    act = body.get("act")
    return act if isinstance(act, dict) else None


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
    no_grant = newest.get("no_grant")
    if isinstance(no_grant, list) and no_grant:
        return "answered_no_grant"
    if (
        _act(question.body) is not None
        and grants
        and newest.get("said") == grants[-1].body.get("said")
    ):
        return "yes_ended"
    return "done"


def questions(items: list[Item]) -> list[QuestionState]:
    """Every question that no later one replaces, the oldest first. Raises BadRecord."""
    ordered = sorted(items, key=lambda one: one.id)
    asked = [one for one in ordered if one.kind == "question"]
    replaced = {one.ref for one in asked}
    lapsed = {one.ref for one in ordered if one.kind == "lapse"}
    used = {one.ref for one in ordered if one.kind == "use"}
    since: dict[str, str] = {}
    found = []
    for one in asked:
        since[one.id] = since.get(one.ref or "", one.at)
        # Skipping it would hide an ask
        if type(one.body.get("number")) is not int:
            raise BadRecord(f"question {one.id} has no whole number")
        if one.id in replaced:
            continue
        body, act = one.body, _act(one.body)
        found.append(
            QuestionState(
                id=one.id,
                number=body["number"],
                title=_text(body.get("title")),
                ask=_text(body.get("ask")),
                since=since[one.id],
                sort=_text(body.get("sort")),
                has_act=act is not None,
                is_merge=bool(act) and act.get("kind") == "merge",
                pull=_pull(body, act),
                pick=body["pick"] if type(body.get("pick")) is int else None,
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
        if entry and not _text(entry.body.get("pick")):
            choice = _text(entry.body.get("not_ready"))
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
