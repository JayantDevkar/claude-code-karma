"""A factory question's state and a Work's card state, from its record."""

import pytest

from services.factory_models import CardState
from services.factory_rules import card, questions
from tests.api.factory_fixtures import item, items

MERGE = "gh pr merge 7 --repo acme/zqx-app"


def act(command: str = MERGE, kind: str = "merge") -> dict:
    return {"kind": kind, "tool": "Bash", "input": {"command": command}}


def asked(id: str = "q1", *, number: int = 1, ref=None, command: str = MERGE, **body) -> dict:
    fields = {"title": "Merge #7?", "ask": "Merge it?", "number": number, "sort": "decide"}
    return item("question", id=id, ref=ref, **{**fields, "act": act(command), **body})


def answer(said: str = "s1", **body) -> dict:
    return item("answer", ref="q1", said=said, **body)


def grant(id: str = "g1", said: str = "s1") -> dict:
    return item("grant", id=id, ref="q1", said=said, act=act())


def entry(**body) -> dict:
    return item("entry", goal="Ship ZQX-104", checks=["tests pass"], needs=[], **body)


def approved(role: str = "tool", said="go ahead", **body) -> dict:
    fields = {"sent_at": "2026-12-30T10:00:00+00:00"}
    made = item("approved", role=role, **{**fields, **body})
    # `item` takes `line` as the row's own, so the body's is set here
    made["body"]["line"] = said
    return made


def state(*dicts: dict) -> str:
    (only,) = questions(items(*dicts))
    return only.state


def test_open_question():
    (q,) = questions(items(asked(act=None, pick=2)))
    assert q.model_dump() == {
        "id": "q1",
        "number": 1,
        "title": "Merge #7?",
        "ask": "Merge it?",
        "since": "2026-12-30T10:00:00.000Z",
        "sort": "decide",
        "has_act": False,
        "is_merge": False,
        "pull": None,
        "pick": 2,
        "state": "open",
    }


def test_questions_come_oldest_first():
    found = questions(items(asked("q1"), asked("q2", number=2)))
    assert [q.id for q in found] == ["q1", "q2"]


def test_replaced_question_is_left_out_and_keeps_the_first_since():
    found = questions(
        items(asked("q1"), asked("q2", number=2, ref="q1"), asked("q3", number=3, ref="q2"))
    )
    assert [(q.id, q.since) for q in found] == [("q3", "2026-12-30T10:00:00.000Z")]


def test_settled_wins_over_an_answer_with_no_grant():
    assert state(asked(), answer(no_grant=["x"]), item("settled", ref="q1")) == "done"


def test_answer_that_did_not_count_still_waits():
    assert state(asked(), answer(no_grant=["x"])) == "answered_no_grant"


def test_only_the_newest_answer_is_read_for_no_grant():
    assert state(asked(), answer(no_grant=["x"]), answer("s2")) == "done"


def test_an_answer_with_no_act_is_done():
    assert state(asked(act=None), answer()) == "done"


def test_yes_given():
    assert state(asked(), answer(), grant()) == "yes_given"


def test_a_grant_whose_act_ran_without_a_use_item_is_still_yes_given():
    # The factory would call it used, from the run and held items that the reader never returns
    assert state(asked(), answer(), grant()) == "yes_given"


def test_used_grant_is_done():
    assert state(asked(), answer(), grant(), item("use", ref="g1")) == "done"


def test_yes_whose_grant_lapsed_unused_still_waits():
    its = items(
        asked(),
        answer(),
        item("grant", id="g1", ref="q1", said="s1", act={"kind": "merge"}),
        item("lapse", ref="g1"),
    )
    q = questions(its)[0]
    assert q.state == "yes_ended" and q.is_merge and q.pull == ("acme/zqx-app", 7)


def test_a_use_on_a_lapsed_grant_still_waits():
    its = (asked(), answer(), grant(), item("lapse", ref="g1"), item("use", ref="g1"))
    assert state(*its) == "yes_ended"


def test_a_later_no_closes_a_lapsed_yes():
    its = (asked(), answer(), grant(), item("lapse", ref="g1"), answer("s2"))
    assert state(*its) == "done"


def test_a_second_yes_that_was_used_is_done():
    its = (
        asked(),
        answer(),
        grant(),
        item("lapse", ref="g1"),
        answer("s2"),
        grant("g2", "s2"),
        item("use", ref="g2"),
    )
    assert state(*its) == "done"


def test_merge_question_without_a_pull_field_reads_it_from_the_command():
    for command in (
        MERGE,
        "gh pr merge --squash -R acme/zqx-app 7",
        "gh pr merge 7 --body 'see 12 -R x/y' --repo=acme/zqx-app",
    ):
        assert questions(items(asked(command=command)))[0].pull == ("acme/zqx-app", 7), command


def test_the_pull_field_wins_over_the_command():
    pull = {"repo": "acme/zqx-lib", "number": 9}
    assert questions(items(asked(pull=pull)))[0].pull == ("acme/zqx-lib", 9)


@pytest.mark.parametrize(
    "command",
    [
        "gh pr merge 7 --repo -X",
        "gh pr merge 0 --repo acme/zqx-app",
        "gh pr merge --repo acme/zqx-app",
        "gh pr merge 7 --repo acme/zqx-app --body 'open",
        "gh api repos/acme/zqx-app/pulls/7/merge",
    ],
)
def test_bad_repo_in_the_command_gives_no_pull(command):
    assert questions(items(asked(command=command)))[0].pull is None


@pytest.mark.parametrize("number", [0, True, "7"])
def test_a_bad_number_in_the_pull_field_gives_no_pull(number):
    pull = {"repo": "acme/zqx-app", "number": number}
    assert questions(items(asked(pull=pull)))[0].pull is None


def test_an_act_that_is_no_merge_has_no_pull_from_its_command():
    q = questions(items(asked(act=act(kind="push"))))[0]
    assert q.has_act and not q.is_merge and q.pull is None


AT = ["2026-12-30T10:00:00.000Z", "2026-12-30T10:01:00.000Z"]


@pytest.mark.parametrize(
    "dicts, expected, since",
    [
        ([], "none", ""),
        ([entry()], "waiting", AT[0]),
        ([entry(), item("card-held")], "held", AT[1]),
        ([entry(), approved()], "approved", AT[1]),
        ([entry(not_ready="which db", pick="the old one"), approved()], "approved", AT[1]),
        ([entry(not_ready="which db"), approved()], "choice_open", AT[1]),
        ([item("card-held")], "held", AT[0]),
        ([approved()], "approved", AT[0]),
    ],
)
def test_card_none_waiting_held_approved_choice_open(dicts, expected, since):
    found = card(items(*dicts))
    assert (found.state, found.since) == (expected, since)
    assert found.choice == ("which db" if expected == "choice_open" else "")


def test_the_newest_entry_approval_or_hold_counts():
    assert card(items(approved(), item("card-held"))).state == "held"
    assert card(items(item("card-held"), approved())).state == "approved"
    assert card(items(entry(not_ready="which db"), entry(), approved())).state == "approved"


def test_approved_by_another_role_or_without_sent_at_is_passed_over():
    for passed in (approved(role="lead"), approved(sent_at=None), approved(said=None)):
        assert card(items(entry(), passed)).state == "waiting"
        assert card(items(passed)).state == "none"
        assert card(items(entry(), item("card-held"), passed)).state == "held"


def test_approved_in_advance_and_entry_newer_are_said():
    found = card(items(approved(advance=True), entry()))
    assert found == CardState(
        state="approved", since=AT[0], choice="", in_advance=True, entry_newer=True
    )
    plain = card(items(entry(), approved()))
    assert (plain.in_advance, plain.entry_newer) == (False, False)
