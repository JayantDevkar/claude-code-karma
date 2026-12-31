"""A factory Work's questions, card, steps and pull requests, from its record."""

import pytest

from services.factory_models import CardState
from services.factory_rules import BadRecord, card, has_entry, pulls, questions, steps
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
    # The factory would call a yes whose act ran used, from run and held items that the reader never returns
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


def test_the_pull_field_wins_over_the_command():
    pull = {"repo": "acme/zqx-lib", "number": 9}
    assert questions(items(asked(pull=pull)))[0].pull == ("acme/zqx-lib", 9)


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


def test_settled_wins_over_a_live_grant():
    assert state(asked(), answer(), grant(), item("settled", ref="q1")) == "done"


def test_a_live_grant_wins_over_a_newer_answer_with_no_grant():
    assert state(asked(), answer(), grant(), answer("s2", no_grant=["x"])) == "yes_given"


def test_the_newest_live_grant_is_the_one_read_for_a_use():
    its = (asked(), grant("g1"), grant("g2", "s2"), item("use", ref="g1"))
    assert state(*its) == "yes_given"


@pytest.mark.parametrize("said, expected", [("s2", "yes_ended"), ("s1", "done")])
def test_the_newest_lapsed_grant_is_the_one_compared(said, expected):
    lapses = (item("lapse", ref="g1"), item("lapse", ref="g2"))
    its = (asked(), grant("g1"), grant("g2", "s2"), *lapses, answer(said))
    assert state(*its) == expected


def test_the_order_of_the_list_does_not_matter():
    its = items(
        asked(),
        answer(no_grant=["x"]),
        answer("s2"),
        entry(not_ready="which db"),
        entry(),
        item("card-held"),
        approved(),
    )
    assert questions(its[::-1]) == questions(its)
    assert card(its[::-1]) == card(its)


@pytest.mark.parametrize(
    "body, field, expected",
    [
        ({"act": ["x"]}, "has_act", False),
        ({"act": "x"}, "is_merge", False),
        ({"act": {}}, "pull", None),
        ({"act": {"kind": ["merge"], "input": {"command": MERGE}}}, "is_merge", False),
        ({"act": {"kind": "merge"}}, "pull", None),
        ({"act": {"kind": "merge", "input": [MERGE]}}, "pull", None),
        ({"act": {"kind": "merge", "input": {"command": None}}}, "pull", None),
        ({"act": {"kind": "merge", "input": {"command": [MERGE]}}}, "pull", None),
        ({"act": act("gh pr merge 7 --body 'open")}, "pull", None),
        ({"pull": ["x"]}, "pull", ("acme/zqx-app", 7)),
        ({"pull": {"repo": ["x"], "number": 7}}, "pull", None),
        ({"pick": "1"}, "pick", None),
        ({"pick": True}, "pick", None),
        ({"sort": None}, "sort", ""),
        ({"title": 3}, "title", ""),
        ({"ask": ["x"]}, "ask", ""),
    ],
)
def test_an_odd_part_of_a_question_falls_back(body, field, expected):
    bad = asked()
    bad["body"].update(body)
    first, good = questions(items(bad, asked("q2", number=2)))
    assert (getattr(first, field), first.state) == (expected, "open")
    assert (good.id, good.pull) == ("q2", ("acme/zqx-app", 7))


@pytest.mark.parametrize("field", ["sort", "title", "ask", "act"])
def test_a_missing_part_of_a_question_falls_back(field):
    bad = asked()
    del bad["body"][field]
    (q,) = questions(items(bad))
    assert q.state == "open" and getattr(q, "has_act" if field == "act" else field) in ("", False)


@pytest.mark.parametrize("no_grant", ["x", 1, True, {"why": "x"}, ["x"]])
def test_any_filled_no_grant_still_waits(no_grant):
    assert state(asked(), answer(no_grant=no_grant)) == "answered_no_grant"


@pytest.mark.parametrize("no_grant", ["", 0, False, None, {}, []])
def test_an_empty_no_grant_is_an_answer(no_grant):
    assert state(asked(), answer(no_grant=no_grant)) == "done"


@pytest.mark.parametrize("number", ["x", "7", True, None, "missing"])
def test_a_question_without_a_whole_number_is_a_bad_record(number):
    bad = asked(number=number)
    if number == "missing":
        del bad["body"]["number"]
    with pytest.raises(BadRecord):
        questions(items(asked("q2"), bad))


@pytest.mark.parametrize(
    "body", [{"not_ready": None}, {"not_ready": ["x"]}, {"not_ready": 1, "pick": ["x"]}]
)
def test_an_odd_choice_in_the_entry_is_no_choice(body):
    assert card(items(entry(**body), approved())).state == "approved"


def test_a_pick_that_is_no_text_leaves_the_choice_open():
    found = card(items(entry(not_ready="which db", pick=["x"]), approved(advance="yes")))
    assert (found.state, found.choice, found.in_advance) == ("choice_open", "which db", True)


APP = ("acme/zqx-app", 7)


@pytest.mark.parametrize(
    "command, expected",
    [
        ("gh pr merge 7 -R acme/zqx-app", APP),
        ("gh pr merge 7 --repo acme/zqx-app --squash --delete-branch", APP),
        ("gh pr merge 7 -sd -R acme/zqx-app", APP),
        ("gh pr merge 7 -ds --repo acme/zqx-app", APP),
        ("gh pr merge --squash -R acme/zqx-app 7", APP),
        ("gh pr merge --repo=acme/zqx-app 7 --auto", APP),
        ("gh pr merge 7 -R acme/zqx-app -m -r -d -s --merge --rebase --admin", APP),
        ("gh pr merge -F notes.md 7 -R acme/zqx-app", APP),
        ("gh pr merge -F 12 7 -R acme/zqx-app", APP),
        ("gh pr merge --body-file 12 7 -R acme/zqx-app", APP),
        ("gh pr merge -A 12 7 -R acme/zqx-app", APP),
        ("gh pr merge --author-email 12 7 -R acme/zqx-app", APP),
        ("gh pr merge 7 -R acme/zqx-app --body=12 --subject=8", APP),
        ("gh pr merge 7 --body 'see 12 -R x/y' --repo=acme/zqx-app", APP),
        ('gh pr merge 7 --repo acme/zqx-app --body "a -> b"', APP),
        ('gh pr merge 7 --repo acme/zqx-app --subject "x; y"', APP),
        ('gh pr merge 7 -R acme/zqx-app -t "it\'s fine"', APP),
        ("gh pr merge 7 -R acme/zqx-app --match-head-commit abc123", APP),
        ("gh pr merge -b 12 7 -R acme/zqx-app", APP),
        ("gh pr merge 7 -R acme/zqx-app --body-file=12", APP),
        ("gh pr merge 7 -R acme/zqx-app --author-email=robin@example.com", APP),
        ("gh pr merge 7 -R acme/zqx-app --match-head-commit=12", APP),
        ("gh pr merge 999999999 -R acme/zqx-app", ("acme/zqx-app", 999999999)),
        # Not one plain command
        ("gh pr merge 7 -R acme/zqx-*", None),
        ("gh pr merge 7 -R acme/zqx-app --body *", None),
        ("gh pr merge 7 -R acme/zqx-app --body what?", None),
        ("gh pr merge 7 -R acme/zqx-app --body [ab]", None),
        ("gh pr merge 7 -R acme/zqx-app -F ~/notes.md", None),
        ("gh pr merge -R acme/zqx-app # 8", None),
        ("gh pr merge 7 -R acme/zqx-\\\napp", None),
        ("gh pr merge 7 \\\n  --repo acme/zqx-app", None),
        ("gh pr merge 7 -R acme/zqx-app {-R,acme/zqx-lib}", None),
        ("gh pr merge 7 -R acme/zqx-app --body $'a\\'b'", None),
        ("gh pr merge 7 -R acme/zqx-app --body $HOME", None),
        ('gh pr merge 7 --repo acme/zqx-app --body "$(cat x)"', None),
        ('gh pr merge 7 --repo acme/zqx-app --body "`cat x`"', None),
        ("gh pr merge 7 --repo acme/zqx-app --body `cat f`", None),
        ("gh pr merge 7 -R acme/zqx-app --body 'line one\nline two'", None),
        ("gh pr merge 7\necho --repo acme/zqx-lib", None),
        ("gh pr merge 7 -R acme/zqx-app\r", None),
        ("gh pr merge 7 -R acme/zqx-app && gh pr merge 8 -R acme/zqx-lib", None),
        ("gh pr merge 7 -R acme/zqx-app&&gh pr merge 8 -R acme/zqx-lib", None),
        ("gh pr merge 7 --repo acme/zqx-app; echo", None),
        ("gh pr merge 7 --repo acme/zqx-app;echo", None),
        ("gh pr merge 7 --repo acme/zqx-app&&echo", None),
        ("gh pr merge 7 --repo acme/zqx-app | cat", None),
        ("gh pr merge 7 --repo acme/zqx-app > log", None),
        ("gh pr merge 7 -R acme/zqx-app>log", None),
        ('gh pr merge 7 --repo acme/zqx-app --body ";"', None),
        ("(gh pr merge 7 --repo acme/zqx-app)", None),
        ("cd x && gh pr merge 7 --repo acme/zqx-app", None),
        ("echo gh pr merge 7 -R acme/zqx-app", None),
        ("gh api repos/acme/zqx-app/pulls/7/merge", None),
        ("gh pr merge 7 --repo acme/zqx-app --body 'open", None),
        # A token the grammar does not know
        ("gh pr merge 7 -R acme/zqx-app --disable-auto", None),
        ("gh pr merge 7 -R acme/zqx-app --help", None),
        ("gh pr merge 7 -R acme/zqx-app -h", None),
        ("gh pr merge 7 -R acme/zqx-app --unknown-flag", None),
        ("gh pr merge 7 -R acme/zqx-app a-branch", None),
        ("gh pr merge https://github.com/acme/zqx-app/pull/7", None),
        ("gh pr merge https://github.com/acme/zqx-app/pull/7 7 -R acme/zqx-app", None),
        ("gh pr merge 7 -Racme/zqx-app", None),
        ("gh pr merge 7 -R=acme/zqx-app", None),
        ("gh pr merge -sF 12 7 -R acme/zqx-app", None),
        ("gh pr merge -sF 12 -R acme/zqx-app", None),
        ("gh pr merge 7 -R acme/zqx-app --body", None),
        ("gh pr merge 7 -R acme/zqx-app -t=x", None),
        ("gh pr merge 7 -R acme/zqx-app --", None),
        ("gh pr merge -R acme/zqx-app -- 7", None),
        # Not exactly one number and one repo
        ("gh pr merge 7 --repo=", None),
        ("gh pr merge 1234567890 -R acme/zqx-app", None),
        ("gh pr merge " + "7" * 5000 + " -R acme/zqx-app", None),
        ("gh pr merge 7 8 -R acme/zqx-app", None),
        ("gh pr merge --repo acme/zqx-app", None),
        ("gh pr merge 0 --repo acme/zqx-app", None),
        ("gh pr merge 7", None),
        ("gh pr merge 7 -R", None),
        ("gh pr merge 7 --repo -X", None),
        ("gh pr merge 7 -R acme/zqx-app -R acme/zqx-lib", None),
        ("gh pr merge 7 --repo acme/zqx-app --repo=acme/zqx-app", None),
    ],
)
def test_a_merge_command_names_its_pull_request_or_none(command, expected):
    assert questions(items(asked(command=command)))[0].pull == expected


def need(what: str, check: str = "gh auth status", when: str = "now", state: str = "open") -> dict:
    return {"what": what, "when": when, "check": check, "state": state}


A, B = need("sign in as Robin", "a"), need("add Sam to the repo", "b")


def listing(*needs, id=None) -> dict:
    return item("entry", id=id, needs=list(needs))


def parked(one: dict, id=None) -> dict:
    return item("need", id=id, **one)


def seen_done(ref: str, one: dict, **change) -> dict:
    return item("need-done", ref=ref, **{"what": one["what"], "check": one["check"], **change})


def numbered(*dicts: dict) -> list[tuple[int, str, str]]:
    return [(one.number, one.what, one.state) for one in steps(items(*dicts))]


def test_a_step_keeps_its_number_when_an_earlier_one_is_dropped():
    assert numbered(listing(A, B), listing(B)) == [(2, B["what"], "open")]


def test_a_dropped_steps_number_is_never_given_again():
    c = need("rotate the key", "c")
    assert numbered(listing(A), listing(), listing(c), listing(c, A)) == [
        (1, A["what"], "open"),
        (2, c["what"], "open"),
    ]


def test_steps_are_numbered_in_id_order_not_list_order():
    record = items(listing(A, B), listing(B))
    assert [(one.number, one.what) for one in steps(record[::-1])] == [(2, B["what"])]


def test_a_parked_need_stays_when_a_later_entry_leaves_it_out():
    assert numbered(parked(A), listing(B)) == [(1, A["what"], "open"), (2, B["what"], "open")]


def test_an_older_entry_does_not_take_a_step_from_its_need():
    (one,) = steps(items(parked(A), listing({**A, "when": "after", "state": "ok"}), listing()))
    assert (one.when, one.state) == ("now", "open")


def test_need_done_names_the_later_holder():
    assert numbered(listing(A), parked(A), seen_done("0002", A)) == [(1, A["what"], "done")]
    assert numbered(listing(A), parked(A), seen_done("0001", A)) == [(1, A["what"], "open")]


def test_need_done_must_match_ref_what_and_check():
    for wrong in (
        seen_done("0009", A),
        seen_done("0001", A, what="sign in as Sam"),
        seen_done("0001", A, check="z"),
        seen_done("0001", A, check=["a"]),
    ):
        assert numbered(listing(A), wrong) == [(1, A["what"], "open")]


def test_a_new_entry_opens_a_step_again_after_need_done():
    assert numbered(listing(A), seen_done("0001", A), listing(A)) == [(1, A["what"], "open")]


def test_after_steps_are_kept_with_their_when():
    (one,) = steps(items(listing({**A, "when": "after"})))
    assert one.model_dump() == {
        "number": 1,
        "what": A["what"],
        "check": "a",
        "when": "after",
        "state": "open",
        "listed_again": False,
        "own": False,
        "since": "2026-12-30T10:00:00.000Z",
    }


def test_a_step_that_a_need_item_holds_is_its_own():
    found = steps(items(parked(A), listing(A, B)))
    assert [(one.what, one.own) for one in found] == [(A["what"], True), (B["what"], False)]
    assert [one.own for one in steps(items(listing(A), parked(A)))] == [True]


def test_ok_state_is_done():
    assert numbered(listing({**A, "state": "ok"})) == [(1, A["what"], "done")]


def test_a_step_listed_again_by_a_new_entry_says_so():
    (again, new) = steps(items(listing(A), listing(A, B)))
    assert (again.listed_again, again.since) == (True, "2026-12-30T10:00:00.000Z")
    assert new.listed_again is False
    assert steps(items(parked(A), listing(A)))[0].listed_again is False
    assert steps(items(listing(A), parked(A), listing()))[0].listed_again is False


def test_odd_optional_parts_of_a_step_fall_back():
    (one,) = steps(items(listing({**A, "when": 3, "state": ["ok"]})))
    assert (one.when, one.state) == ("now", "open")
    assert steps(items(item("entry"))) == []


@pytest.mark.parametrize("needs", ["sign in", None, {"what": "sign in"}, 0])
def test_an_entry_whose_needs_are_no_list_is_a_bad_record(needs):
    with pytest.raises(BadRecord):
        steps(items(item("entry", needs=needs), listing(A)))


def test_an_unreadable_step_is_not_dropped_quietly():
    record = items(listing(A, "sign in", {**B, "check": None}), item("need", what=7, check="c"))
    with pytest.raises(BadRecord, match="3"):
        steps(record)


def report(stage: str, number=7, repo="acme/zqx-app", id=None, **body) -> dict:
    return item("report", id=id, stage=stage, pull={"repo": repo, "number": number}, **body)


def ready(*dicts: dict) -> list[tuple[str, int, str]]:
    return [(one.repo, one.number, one.stage) for one in pulls(items(*dicts)).found]


def test_ready_pull_request_survives_a_later_dev_report():
    (one,) = pulls(items(report("pull request"), report("dev"), report("seen live"))).found
    assert (one.stage, one.since) == ("pull request", "2026-12-30T10:00:00.000Z")


def test_withdrawn_report_is_not_standing():
    assert ready(report("pull request"), item("withdrawn", ref="0001")) == []
    merged = (report("pull request"), report("main"), item("withdrawn", ref="0002"))
    assert ready(*merged) == [("acme/zqx-app", 7, "pull request")]


def test_main_report_marks_it_merged():
    (one,) = pulls(items(report("pull request"), report("main"))).found
    assert (one.stage, one.since) == ("main", "2026-12-30T10:01:00.000Z")


def test_pull_request_stage_is_taken_in_id_order_not_list_order():
    record = items(report("pull request"), report("main"))
    assert [one.stage for one in pulls(record[::-1]).found] == ["main"]


def test_a_newer_pull_request_report_after_main_is_a_pull_request_again():
    record = items(report("pull request"), report("main"), report("pull request", again=True))
    assert [one.stage for one in pulls(record).found] == ["pull request"]


def test_repos_differing_only_by_case_are_one_pull_request():
    both = (report("pull request", repo="Acme/ZQX-App"), report("main"))
    assert ready(*both) == [("acme/zqx-app", 7, "main")]


def test_two_pull_requests_in_one_work():
    two = (report("pull request"), report("pull request", repo="acme/zqx-lib"))
    assert ready(*two) == [("acme/zqx-app", 7, "pull request"), ("acme/zqx-lib", 7, "pull request")]


def test_bad_repo_or_number_goes_to_bad_not_away():
    read = pulls(
        items(
            report("pull request", repo="acme/zqx-app; rm -rf"),
            report("pull request", number=True),
            report("main", number=0),
        )
    )
    assert read.found == [] and len(read.bad) == 3


def test_an_unreadable_pull_never_raises_and_a_branch_report_is_no_pull():
    read = pulls(
        items(
            item("report", stage="pull request", pull="acme/zqx-app#7"),
            item("report", stage="pull request"),
            report("main", number="7", repo=["acme"]),
            item("report", stage="main", commit="a" * 40),
            item("report", stage=["main"]),
        )
    )
    assert read.found == [] and len(read.bad) == 3


def test_a_main_report_naming_neither_pull_nor_commit_goes_to_bad():
    read = pulls(items(item("report", stage="main")))
    assert (read.found, read.bad) == (
        [],
        ["a report of stage main names no pull request or commit"],
    )


UNREADABLE = "a report of stage pull request names no readable pull request"


@pytest.mark.parametrize(
    "pull, why",
    [
        ("acme/zqx-app#7", f"{UNREADABLE} (acme/zqx-app#7)"),
        ("acme/zqx-app#7 SECRET", UNREADABLE),
        ("acme/zqx-app#7\n", UNREADABLE),
        ("acme/zqx-app#" + "7" * 5000, UNREADABLE),
        ({"repo": "acme/zqx-app", "number": "SECRET"}, UNREADABLE),
        ({"repo": "SECRET SECRET", "number": 7}, UNREADABLE),
        (["SECRET"], UNREADABLE),
    ],
)
def test_a_bad_report_is_named_by_its_stage_and_a_clean_pull_request_only(pull, why):
    assert pulls(items(item("report", id="SECRET", stage="pull request", pull=pull))).bad == [why]


def test_a_bad_record_names_no_item():
    with pytest.raises(BadRecord) as raised:
        questions(items(asked("SECRET", number="SECRET")))
    assert "SECRET" not in str(raised.value)


def test_has_entry():
    assert has_entry(items(parked(A), listing())) is True
    assert has_entry(items(parked(A))) is False


def test_a_main_report_with_a_commit_alone_is_noted():
    alone = item("report", stage="main", commit="abc1234", id="m1")
    assert pulls(items(alone)).main_without_pull
    assert not pulls(items(alone, item("withdrawn", ref="m1"))).main_without_pull
    assert not pulls(items(report("main", commit="abc1234"))).main_without_pull
    assert not pulls(items(item("report", stage="main"))).main_without_pull
    assert not pulls(
        items(item("report", stage="pull request", commit="abc1234"))
    ).main_without_pull


@pytest.mark.parametrize("commit", ["", 5, True, ["abc1234"]])
def test_a_main_report_whose_commit_is_no_text_goes_to_bad(commit):
    read = pulls(items(item("report", stage="main", commit=commit)))
    assert not read.main_without_pull and len(read.bad) == 1
