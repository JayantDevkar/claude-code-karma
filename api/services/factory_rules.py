"""States as the factory computes them; `yes_given` says a yes stands, not that it is unused."""

from __future__ import annotations

import re
import shlex
from typing import Optional

from services.factory_cli import REPO_RE
from services.factory_models import CardState, Item, Pull, Pulls, QuestionState, Step

_NUMBER_RE = re.compile(r"[0-9]{1,9}")
_NAMED_RE = re.compile(f"{REPO_RE.pattern}#{_NUMBER_RE.pattern}")
# What a shell may rewrite, run or drop before gh sees the words
_REWRITTEN = frozenset("`$\\#{}*?[~\n\r")
# The characters shlex gives as tokens of their own when unquoted
_PUNCTUATION = frozenset("();<>|&")
# The whole of `gh pr merge` that is read: every other word names no pull request
_REPO = frozenset({"-R", "--repo"})
_FLAGS = frozenset({"--squash", "--merge", "--rebase", "--delete-branch", "--auto", "--admin"})
_CLUSTER_RE = re.compile(r"-[dmrs]+")
_LONG = frozenset({"--subject", "--body", "--body-file", "--author-email", "--match-head-commit"})
_TAKES = _LONG | {"-t", "-b", "-F", "-A"}


class BadRecord(Exception):
    """A known item has a shape this reader cannot trust, so the Work's record is shown as not read."""


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _words(command: str) -> Optional[list[str]]:
    """The command's words, or None when the shell would do more than run them."""
    if _REWRITTEN & set(command):
        return None
    lex = shlex.shlex(command, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    try:
        words = list(lex)
    except ValueError:
        return None
    return None if any(word and set(word) <= _PUNCTUATION for word in words) else words


def _command_pull(command: str) -> Optional[tuple[str, int]]:
    """A closed grammar: anything not recognised names no pull request."""
    words = _words(command)
    if words is None or words[:3] != ["gh", "pr", "merge"]:
        return None
    repos, numbers = [], []
    left = iter(words[3:])
    for word in left:
        name, equals, value = word.partition("=")
        if word in _REPO:
            repos.append(next(left, ""))
        elif equals and name == "--repo":
            repos.append(value)
        elif word in _TAKES:
            if next(left, None) is None:
                return None
        elif _NUMBER_RE.fullmatch(word):
            numbers.append(word)
        elif not (word in _FLAGS or _CLUSTER_RE.fullmatch(word) or (equals and name in _LONG)):
            return None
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
    if newest.get("no_grant"):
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
            raise BadRecord("a question has no whole number")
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


def steps(items: list[Item]) -> list[Step]:
    """The user's steps, numbered as `factory batch needs` numbers them. Raises BadRecord."""
    ordered = sorted(items, key=lambda one: one.id)
    entries = [one for one in ordered if one.kind == "entry"]
    newest = entries[-1].id if entries else None
    numbers: dict[tuple[str, str], int] = {}
    first: dict[tuple[str, str], Item] = {}
    holders: dict[tuple[str, str], tuple[str, dict]] = {}
    again: set[tuple[str, str]] = set()
    own: set[tuple[str, str]] = set()
    unreadable = 0
    for one in ordered:
        if one.kind == "entry":
            needs = one.body.get("needs", [])
            # Reading it as empty would hide the steps it lists
            if not isinstance(needs, list):
                raise BadRecord("the steps of a handover entry could not be read")
        elif one.kind == "need":
            needs = [one.body]
        else:
            continue
        for need in needs:
            pair = (need.get("what"), need.get("check")) if isinstance(need, dict) else (None, None)
            if not all(isinstance(part, str) for part in pair):
                unreadable += 1
                continue
            numbers.setdefault(pair, len(numbers) + 1)
            origin = first.setdefault(pair, one)
            if one.kind == "need":
                own.add(pair)
            if one.kind == "need" or one.id == newest:
                holders[pair] = one.id, need
            if one.id == newest and origin.kind == "entry" and origin.id != newest:
                again.add(pair)
    # Skipping one would hide a thing the user must do
    if unreadable:
        raise BadRecord(f"{unreadable} of the user's steps could not be read")
    done = {
        (one.ref, _text(one.body.get("what")), _text(one.body.get("check")))
        for one in ordered
        if one.kind == "need-done"
    }
    found = []
    for pair, number in numbers.items():
        if pair not in holders:
            continue
        holder, need = holders[pair]
        found.append(
            Step(
                number=number,
                what=pair[0],
                check=pair[1],
                when="after" if need.get("when") == "after" else "now",
                state="done" if need.get("state") == "ok" or (holder, *pair) in done else "open",
                listed_again=pair in again,
                own=pair in own,
                since=first[pair].at,
            )
        )
    return found


def _bad_report(stage: str, given: object) -> str:
    """Fixed words: of what the report says, only a clean owner/name#number is repeated."""
    why = f"a report of stage {stage} names no readable pull request"
    clean = isinstance(given, str) and _NAMED_RE.fullmatch(given)
    return f"{why} ({given})" if clean else why


def pulls(items: list[Item]) -> Pulls:
    """The pull requests that standing reports name, each at its newest `pull request` or `main`."""
    ordered = sorted(items, key=lambda one: one.id)
    withdrawn = {one.ref for one in ordered if one.kind == "withdrawn"}
    found: dict[tuple[str, int], Pull] = {}
    bad: list[str] = []
    main_without_pull = False
    for one in ordered:
        stage = one.body.get("stage")
        if one.kind != "report" or one.id in withdrawn or stage not in ("pull request", "main"):
            continue
        given = one.body.get("pull")
        # A `main` report may name a commit alone
        if given is None and stage == "main":
            commit = one.body.get("commit")
            if isinstance(commit, str) and commit:
                main_without_pull = True
            else:
                bad.append("a report of stage main names no pull request or commit")
            continue
        repo, number = (
            (given.get("repo"), given.get("number")) if isinstance(given, dict) else (None, None)
        )
        if isinstance(repo, str) and REPO_RE.fullmatch(repo) and type(number) is int and number > 0:
            key = repo.lower(), number
            found[key] = Pull(repo=key[0], number=number, stage=stage, since=one.at)
        else:
            bad.append(_bad_report(stage, given))
    return Pulls(found=list(found.values()), bad=bad, main_without_pull=main_without_pull)


def has_entry(items: list[Item]) -> bool:
    return any(one.kind == "entry" for one in items)
