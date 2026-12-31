"""What needs the user: each row of the rules, with sources that disagree."""

import json
from collections import Counter
from datetime import datetime, timedelta, timezone

import pytest

from services import factory_needs
from services.factory_models import Inputs, PullRef, Reading, Sourced
from services.factory_needs import needs_for, work_facts
from tests.api.factory_fixtures import NOW, board, host, item, items, line, sourced, work


def wrote(seconds: float) -> Sourced:
    """A diary whose one agent last wrote that long ago."""
    last = (NOW - timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return sourced({"agents": [{"last_at": last}], "problems": []})


# --- what needs the user ---

KEY, OTHER = "ZQX-104", "ZQX-105"
APP = "acme/zqx-app"


def record(*dicts) -> Reading:
    return Reading(state="read", items=items(*dicts))


def inputs(*works, records=None, hosts=None, diaries=None, board_age=0.0) -> Inputs:
    given = {str(one.get("key")): record() for one in works}
    return Inputs(
        now=NOW,
        installed=True,
        board=sourced(board(*works), age=board_age),
        manager_find=Sourced(),
        manager_notes=None,
        records={**given, **(records or {})},
        diaries=diaries or {},
        hosts=hosts or {},
        reading=[],
    )


def needs(*works, **given):
    inp = inputs(*works, **given)
    found = needs_for([work_facts(one, inp) for one in works], inp)
    assert len({one.id for one in found}) == len(found)
    return found


def one_need(*works, **given):
    found = needs(*works, **given)
    assert len(found) == 1, found
    return found[0]


def shape(need) -> tuple:
    return need.kind, need.handle, need.act, need.goes_to


def entry(*steps, **body) -> dict:
    whole = [{"what": what, "check": "c", "when": when, "state": ""} for what, when in steps]
    return item("entry", needs=whole, **body)


def approved(**body) -> dict:
    made = item("approved", role="tool", sent_at="2026-12-30T10:00:00Z", **body)
    made["body"]["line"] = "yes"
    return made


def question(number=1, sort="choice", ask="Pick the port", id=None, **body) -> dict:
    return item("question", id=id, number=number, sort=sort, ask=ask, title="t", **body)


MERGE = {"kind": "merge", "tool": "Bash", "input": {"command": "SECRET-TEXT"}}
DEPLOY = {"kind": "deploy", "tool": "Bash", "input": {"command": "SECRET-TEXT"}}


def merge_question(number=1, n=7, **body) -> dict:
    return question(
        number, "choice", "Merge it?", act=MERGE, pull={"repo": APP, "number": n}, **body
    )


def report(n=7, stage="pull request", repo=APP, **body) -> dict:
    return item("report", stage=stage, pull={"repo": repo, "number": n}, **body)


def merged_host(n=7):
    return {(APP, n): sourced(host("MERGED", False))}


def open_host(n=7, draft=True, age=0.0, repo=APP):
    return {(repo, n): sourced(host("OPEN", draft), age=age)}


def test_row_card_is_waiting():
    got = one_need(work(KEY), records={KEY: record(entry())})
    assert shape(got) == ("card", f"{KEY} card", "Approve the handover card", "Tell the manager")
    assert got.id == f"card:{KEY}:card"
    assert got.work_key == KEY and got.work_name == "Tide gauges"
    assert got.confirmed and not got.blocks


def test_waiting_card_holds_its_own_now_steps_inside():
    got = one_need(work(KEY), records={KEY: record(entry(("Turn the key", "now")))})
    assert got.kind == "card"


def test_waiting_card_leaves_a_step_recorded_on_its_own_as_an_item():
    parked = item("need", what="Sign in", check="c")
    held = record(parked, entry(("Turn the key", "now"), ("Sign in", "now")))
    lines = [line(f"Do {KEY} step 1", id="a-1"), line(f"Do {KEY} step 2", id="a-2")]
    got = needs(work(KEY, lines=lines), records={KEY: held})
    assert [(n.kind, n.act) for n in got] == [
        ("card", "Approve the handover card"),
        ("step", "Sign in"),
        ("unstored", f"Do {KEY} step 2"),
    ]


@pytest.mark.parametrize(
    "parked",
    [
        (item("need", what="Sign in", check="c", when="after"),),
        (
            item("need", what="Sign in", check="c"),
            item("need-done", ref="0001", what="Sign in", check="c"),
        ),
    ],
    ids=["after", "done"],
)
def test_waiting_card_shows_no_step_of_its_own_that_is_not_due(parked):
    assert one_need(work(KEY), records={KEY: record(*parked, entry())}).kind == "card"


def test_held_card_leaves_its_now_steps_as_items():
    held = record(entry(("Turn the key", "now")), item("card-held"))
    assert one_need(work(KEY), records={KEY: held}).kind == "step"


def test_choice_open_is_one_choice_never_also_a_card():
    got = one_need(work(KEY), records={KEY: record(entry(not_ready="Which region?"), approved())})
    assert shape(got) == ("choice", f"{KEY} card", "Which region?", "Tell the manager")
    assert got.since == datetime(2026, 12, 30, 10, 0, tzinfo=timezone.utc)


def test_choice_open_of_an_approval_given_in_advance_dates_from_the_entry():
    early = record(approved(advance=True), entry(not_ready="Which region?"))
    got = one_need(work(KEY), records={KEY: early})
    assert got.since == datetime(2026, 12, 30, 10, 1, tzinfo=timezone.utc)


def test_row_step_open_and_now():
    got = one_need(work(KEY), records={KEY: record(entry(("Turn the key", "now")), approved())})
    assert shape(got) == ("step", f"{KEY} step 1", "Turn the key", "Do it, then tell the manager")
    assert got.id == f"step:{KEY}:1"


def test_after_and_done_steps_are_never_items():
    held = record(
        entry(("Later", "after"), ("Done", "now")),
        approved(),
        item("need-done", ref="0001", what="Done", check="c"),
    )
    assert needs(work(KEY), records={KEY: held}) == []


def test_step_listed_again_dates_from_the_newest_entry():
    held = record(entry(("Turn", "now")), entry(("Turn", "now")), approved())
    got = one_need(work(KEY), records={KEY: held})
    assert got.since == datetime(2026, 12, 30, 10, 1, tzinfo=timezone.utc)


def test_step_not_listed_again_dates_from_its_first_listing():
    held = record(item("need", what="Turn", check="c"), approved(), entry())
    got = one_need(work(KEY), records={KEY: held})
    assert got.since == datetime(2026, 12, 30, 10, 0, tzinfo=timezone.utc)


def test_action_question_is_a_step_with_the_questions_handle():
    got = one_need(work(KEY), records={KEY: record(question(2, "action", "Reboot the box"))})
    assert shape(got) == ("step", f"{KEY} 2", "Reboot the box", "Do it, then tell the manager")
    assert got.id == f"step:{KEY}:0001"


def test_row_yes_is_a_waiting_question_with_an_act():
    got = one_need(work(KEY), records={KEY: record(question(3, act=DEPLOY, ask="Deploy?"))})
    assert shape(got) == ("yes", f"{KEY} 3", "Deploy?", f"Answer the manager with {KEY} 3")


def test_ended_yes_says_so():
    held = record(
        question(3, act=DEPLOY, ask="Deploy?"),
        item("answer", ref="0001", said="s"),
        item("grant", ref="0001", said="s"),
        item("lapse", ref="0003"),
    )
    got = one_need(work(KEY), records={KEY: held})
    assert (got.kind, got.act) == ("yes", "Your yes ended; it may need another")


def test_row_choice_is_a_waiting_question_without_an_act():
    got = one_need(work(KEY), records={KEY: record(question(4, ask="Which port?", pick=2))})
    assert shape(got) == ("choice", f"{KEY} 4", "Which port?", f"Answer the manager with {KEY} 4")
    assert got.pick == "option 2"


def test_yes_given_is_not_an_item():
    held = record(
        question(3, act=DEPLOY),
        item("answer", ref="0001", said="s"),
        item("grant", ref="0001", said="s"),
    )
    assert needs(work(KEY), records={KEY: held}) == []


def test_done_question_is_not_an_item():
    assert needs(work(KEY), records={KEY: record(question(), item("settled", ref="0001"))}) == []


def test_row_review_of_a_draft():
    got = one_need(work(KEY), records={KEY: record(report())}, hosts=open_host())
    assert shape(got) == ("review", "zqx-app#7", "Draft pull request is ready", "Open #7 on GitHub")
    assert got.id == f"review:{KEY}:{APP}#7"
    assert got.pr == PullRef(
        repo=APP, number=7, state="draft", link="https://github.com/acme/zqx-app/pull/7"
    )
    assert not got.blocks


def test_row_review_of_one_that_is_not_a_draft():
    got = one_need(work(KEY), records={KEY: record(report())}, hosts=open_host(draft=False))
    assert (got.act, got.pr.state) == ("Pull request is ready", "open")


@pytest.mark.parametrize("state,age", [("MERGED", 0), ("MERGED", 9000), ("CLOSED", 239)])
def test_report_says_ready_but_the_host_says_it_is_over(state, age):
    hosts = {(APP, 7): sourced(host(state), age=age)}
    assert needs(work(KEY), records={KEY: record(report())}, hosts=hosts) == []


@pytest.mark.parametrize("age", [241, 9000])
def test_old_closed_answer_keeps_the_review_as_state_not_read(age):
    hosts = {(APP, 7): sourced(host("CLOSED"), age=age)}
    got = one_need(work(KEY), records={KEY: record(report())}, hosts=hosts)
    assert (got.kind, got.pr.state) == ("review", "not_read")


@pytest.mark.parametrize(
    "hosts",
    [
        {},
        open_host(age=241),
        {(APP, 7): sourced(None, why="exited 1")},
        {(APP, 7): sourced({"state": "OPEN"})},
    ],
)
def test_host_answer_older_than_240_s_is_state_not_read(hosts):
    got = one_need(work(KEY), records={KEY: record(report())}, hosts=hosts)
    assert (got.pr.state, got.act) == ("not_read", "Pull request is ready")


def test_host_answer_just_inside_240_s_is_read():
    got = one_need(work(KEY), records={KEY: record(report())}, hosts=open_host(age=239))
    assert got.pr.state == "draft"


def test_merged_by_report_gives_no_review_item_even_with_no_host_answer():
    held = record(report(), report(stage="main"))
    assert needs(work(KEY), records={KEY: held}) == []


def test_one_work_says_main_while_another_still_says_pull_request():
    records = {KEY: record(report()), OTHER: record(report(stage="main"))}
    assert needs(work(KEY), work(OTHER), records=records, hosts=open_host()) == []


def test_review_and_merge_yes_of_one_pull_request_are_one_item_that_blocks():
    held = record(report(repo="Acme/ZQX-App"), merge_question())
    got = one_need(work(KEY, state="idle"), records={KEY: held}, hosts=open_host())
    assert shape(got) == (
        "review",
        "zqx-app#7",
        "Review, then say yes to the merge",
        f"Open #7 on GitHub, then answer the manager with {KEY} 1",
    )
    assert got.blocks and got.pr.state == "draft" and got.pick == ""


def test_merged_review_of_a_working_lead_does_not_block():
    held = record(report(), merge_question())
    assert not one_need(work(KEY), records={KEY: held}, hosts=open_host()).blocks


def test_review_in_one_work_and_merge_yes_in_another_is_filed_under_the_report():
    records = {KEY: record(report()), OTHER: record(merge_question())}
    got = one_need(
        work(KEY, title="Reported"),
        work(OTHER, title="Asked", state="idle"),
        records=records,
        hosts=open_host(),
    )
    assert (got.kind, got.work_key, got.work_name, got.blocks) == ("review", KEY, "Reported", True)
    assert got.id == f"review:{KEY}:{APP}#7"
    assert got.goes_to == f"Open #7 on GitHub, then answer the manager with {OTHER} 1"


def test_two_works_asking_to_merge_one_reported_pull_request_lose_neither():
    records = {KEY: record(report(), merge_question(2)), OTHER: record(merge_question(1))}
    works = work(OTHER, state="waiting"), work(KEY, state="waiting")
    got = one_need(*works, records=records, hosts=open_host())
    assert got.goes_to == (f"Open #7 on GitHub, then answer the manager with {KEY} 2 and {OTHER} 1")
    assert (got.work_key, got.blocks) == (KEY, True)


def test_three_absorbed_questions_are_named_in_handle_order():
    records = {
        KEY: record(report(), merge_question(10), merge_question(2)),
        OTHER: record(merge_question(1)),
    }
    got = one_need(work(OTHER), work(KEY, state="idle"), records=records, hosts=open_host())
    assert got.goes_to == (
        f"Open #7 on GitHub, then answer the manager with {KEY} 2, {KEY} 10 and {OTHER} 1"
    )
    assert got.blocks


def test_two_works_asking_to_merge_one_unreported_pull_request_stay_two():
    records = {KEY: record(merge_question(2)), OTHER: record(merge_question(1))}
    got = needs(work(KEY), work(OTHER), records=records, hosts=open_host())
    assert sorted((n.kind, n.handle) for n in got) == [("yes", f"{KEY} 2"), ("yes", f"{OTHER} 1")]


def test_pull_request_reported_by_two_works_is_filed_under_the_first_key():
    records = {
        KEY: record(entry(), approved(), report()),
        OTHER: record(report(at="2026-12-29T10:00:00Z")),
    }
    got = one_need(
        work(OTHER, title="Later key"),
        work(KEY, title="First key"),
        records=records,
        hosts=open_host(),
    )
    assert (got.work_key, got.work_name) == (KEY, "First key")
    assert got.since == datetime(2026, 12, 29, 10, tzinfo=timezone.utc)


def test_merge_question_in_another_letter_case_joins_its_review():
    asked = question(1, act=MERGE, pull={"repo": "Acme/ZQX-App", "number": 7})
    got = one_need(work(KEY), records={KEY: record(report(), asked)}, hosts=open_host())
    assert (got.kind, got.act) == ("review", "Review, then say yes to the merge")


def test_merge_question_in_another_letter_case_is_dropped_once_merged():
    asked = question(1, act=MERGE, pull={"repo": "Acme/ZQX-App", "number": 7})
    assert needs(work(KEY), records={KEY: record(asked)}, hosts=merged_host()) == []


def test_merge_question_is_dropped_once_the_host_says_merged():
    held = record(report(), merge_question())
    assert needs(work(KEY), records={KEY: held}, hosts=merged_host()) == []


def test_merge_question_is_dropped_once_a_report_says_main_with_no_host_answer():
    held = record(report(), merge_question(), report(stage="main"))
    assert needs(work(KEY), records={KEY: held}) == []


def test_merge_question_is_dropped_when_another_works_report_says_main():
    records = {KEY: record(merge_question()), OTHER: record(report(stage="main"))}
    assert needs(work(KEY), work(OTHER), records=records, hosts=open_host()) == []


def test_merge_question_with_no_report_stays_a_yes():
    got = one_need(work(KEY), records={KEY: record(merge_question())}, hosts=open_host())
    assert got.kind == "yes"


def test_one_pull_request_named_by_two_works_is_one_need():
    records = {KEY: record(report()), OTHER: record(report())}
    got = one_need(work(OTHER), work(KEY), records=records, hosts=open_host())
    assert got.work_key == KEY


def test_row_prompt():
    got = one_need(work(KEY, state="waiting"))
    assert shape(got) == (
        "prompt",
        f"{KEY} session",
        "Its lead waits at a prompt",
        "Open its session and answer",
    )
    assert got.id == f"prompt:{KEY}:session"
    assert got.blocks and got.confirmed
    assert got.since == datetime(2026, 12, 30, 10, 0, tzinfo=timezone.utc)


def test_prompt_item_only_when_nothing_else_explains_the_wait():
    got = one_need(work(KEY, state="waiting"), records={KEY: record(question())})
    assert got.kind == "choice"


def test_waiting_lead_with_only_a_ready_pull_request_gets_a_prompt_beside_it():
    got = needs(work(KEY, state="waiting"), records={KEY: record(report())}, hosts=open_host())
    assert [(n.kind, n.blocks) for n in got] == [("prompt", True), ("review", False)]


def test_waiting_lead_with_an_unstored_line_gets_a_prompt_beside_it():
    got = needs(work(KEY, state="waiting", lines=[line("Which port?")]))
    assert [n.kind for n in got] == ["prompt", "unstored"]


@pytest.mark.parametrize(
    "held",
    [
        record(entry()),
        record(entry(not_ready="Which region?"), approved()),
        record(question(act=DEPLOY)),
        record(question()),
        record(question(1, "action")),
        record(entry(("Turn the key", "now")), approved()),
    ],
)
def test_waiting_lead_with_something_it_can_wait_on_gets_no_prompt(held):
    assert one_need(work(KEY, state="waiting"), records={KEY: held}).kind != "prompt"


def test_merge_yes_inside_a_review_explains_the_wait_of_the_work_that_asked_only():
    records = {KEY: record(report()), OTHER: record(merge_question())}
    works = work(KEY, state="waiting"), work(OTHER, state="waiting")
    got = needs(*works, records=records, hosts=open_host())
    assert [(n.kind, n.work_key) for n in got] == [("review", KEY), ("prompt", KEY)]


def test_waiting_lead_with_a_note_gives_a_prompt_that_is_not_confirmed():
    got = one_need(work(KEY, state="waiting", note="another session has its name"))
    assert got.kind == "prompt" and not got.confirmed and not got.blocks


def test_nothing_blocks_under_a_waiting_lead_with_a_note():
    held = record(entry(), question(1, act=DEPLOY), report(), merge_question(2))
    noted = work(KEY, state="waiting", note="another session has its name")
    got = needs(noted, records={KEY: held}, hosts=open_host())
    assert [(n.kind, n.blocks) for n in got] == [("card", False), ("review", False), ("yes", False)]


def test_lead_that_is_not_known_gives_no_prompt_and_no_line():
    stale = work(KEY, state="idle", lines=[line("Which port?")])
    assert needs(stale, board_age=40) == []
    assert needs(work(KEY, note="two share its name", lines=[line("Which port?")])) == []


def test_row_unstored():
    got = one_need(work(KEY, state="idle", lines=[line("Which port?", id="a-9")]))
    assert shape(got) == ("unstored", f"{KEY} report", "Which port?", "Answer in its session")
    assert got.id == f"unstored:{KEY}:a-9"
    assert got.since == datetime(2026, 12, 30, 10, 0, tzinfo=timezone.utc)


def test_unstored_line_of_a_live_lead_is_an_item_marked_not_confirmed():
    got = one_need(work(KEY, lines=[line("Which port?", state="answered?")]))
    assert not got.confirmed and not got.blocks


def test_same_line_of_an_ended_lead_is_not_an_item():
    assert needs(work(KEY, state="not running", lines=[line("Which port?")])) == []


def test_ended_by_the_board_but_an_agent_just_wrote_is_not_known_and_gives_no_line():
    gone = work(KEY, state="not running", lines=[line("Which port?")])
    assert needs(gone, diaries={KEY: wrote(10)}) == []


@pytest.mark.parametrize("state", ["decided", "fact", "answered"])
def test_decided_and_fact_lines_are_never_items(state):
    assert needs(work(KEY, lines=[line("Which port?", state=state)])) == []


def test_an_answered_line_of_an_ended_lead_is_not_open():
    gone = work(KEY, state="not running", lines=[line("Which port?", state="answered")])
    inp = inputs(gone)
    assert factory_needs.open_unstored_lines(work_facts(gone, inp), set(), inp) == {}


def test_held_card_is_not_an_item():
    assert needs(work(KEY), records={KEY: record(entry(), item("card-held"))}) == []


def test_stored_question_that_also_shows_as_a_line_is_one_item():
    lines = [line(f"Answer {KEY} 2 about the port")]
    got = one_need(work(KEY, lines=lines), records={KEY: record(question(2))})
    assert got.kind == "choice"


def test_line_naming_a_done_or_replaced_question_is_its_own_item():
    held = record(question(2), question(3, ref="0001"), item("settled", ref="0002"))
    lines = [line(f"{KEY} 2 stands", id="a-1"), line(f"and {KEY} 3", id="a-2")]
    got = needs(work(KEY, lines=lines), records={KEY: held})
    assert [(n.kind, n.act) for n in got] == [
        ("unstored", f"{KEY} 2 stands"),
        ("unstored", f"and {KEY} 3"),
    ]
    gone = work(KEY, state="not running", lines=lines)
    inp = inputs(gone, records={KEY: held})
    assert len(factory_needs.open_unstored_lines(work_facts(gone, inp), set(), inp)) == 2


ANSWER, GRANT = item("answer", ref="0001", said="s"), item("grant", ref="0001", said="s")


@pytest.mark.parametrize(
    "after, kinds",
    [
        ((), ["yes"]),
        ((item("answer", ref="0001", said="s", no_grant=["x"]),), ["yes"]),
        ((ANSWER, GRANT, item("lapse", ref="0003")), ["yes"]),
        ((ANSWER, GRANT), []),
    ],
    ids=["open", "answered with no grant", "yes ended", "yes given"],
)
def test_line_naming_a_question_that_still_stands_is_stored(after, kinds):
    held = record(question(2, act=DEPLOY), *after)
    got = needs(work(KEY, lines=[line(f"{KEY} 2: deploy?")]), records={KEY: held})
    assert [n.kind for n in got] == kinds


@pytest.mark.parametrize("text", [f"{KEY} 21 is new", f"X{KEY} 2", f"pre-{KEY} 2"])
def test_line_naming_another_code_is_its_own_item(text):
    held = record(question(2), item("settled", ref="0001"))
    assert one_need(work(KEY, lines=[line(text)]), records={KEY: held}).kind == "unstored"


def test_send_line_is_stored_only_with_a_waiting_message_question():
    lines = [line("", sort="send")]
    with_message = one_need(
        work(KEY, lines=lines), records={KEY: record(question(1, "message", "Send it?"))}
    )
    assert with_message.kind == "choice"
    done = record(question(1, "message"), item("settled", ref="0001"))
    got = one_need(work(KEY, lines=lines), records={KEY: done})
    assert (got.kind, got.act) == ("unstored", "A message waits to be sent")
    other = needs(work(KEY, lines=lines), records={KEY: record(question(1))})
    assert [n.kind for n in other] == ["choice", "unstored"]


def test_ids_are_unique_for_two_lines_and_two_owners_of_one_repo_name():
    held = record(report(), report(repo="other/zqx-app"))
    lines = [line("One?", id="a-1"), line("Two?", id="a-2"), line("Two?", id="a-2")]
    found = needs(work(KEY, lines=lines), records={KEY: held})
    assert Counter(n.kind for n in found) == {"review": 2, "unstored": 2}


def test_two_lines_under_one_id_are_merged_only_when_their_text_is_equal():
    lines = [line(text) for text in ("Which port?", "Which host?", "Which port?", "Which zone?")]
    got = needs(work(KEY, lines=lines))
    assert {(n.id, n.act) for n in got} == {
        (f"unstored:{KEY}:a-1", "Which port?"),
        (f"unstored:{KEY}:a-1-2", "Which host?"),
        (f"unstored:{KEY}:a-1-3", "Which zone?"),
    }
    gone = work(KEY, state="not running", lines=lines)
    inp = inputs(gone)
    assert len(factory_needs.open_unstored_lines(work_facts(gone, inp), set(), inp)) == 3


def test_lines_with_no_id_are_all_kept():
    lines = [{"text": "One?"}, {"text": "Two?"}]
    assert len(needs(work(KEY, lines=lines))) == 2


@pytest.mark.parametrize("at", ["", "yesterday", "2027-01-05T00:00:00Z", None])
def test_unreadable_time_is_unknown(at):
    got = one_need(work(KEY, state="waiting", needs_at=at))
    assert got.since is None and got.since_known is False


@pytest.mark.parametrize("state,blocks", [("busy", False), ("idle", True), ("waiting", True)])
def test_blocks_follows_the_leads_state(state, blocks):
    assert one_need(work(KEY, state=state), records={KEY: record(entry())}).blocks is blocks


def test_order_blocks_then_kind_then_oldest():
    records = {
        "ZQX-1": record(entry()),
        "ZQX-2": record(question(1, "action"), report(1), question(2, act=DEPLOY), question(3)),
        "ZQX-4": record(question(1, at="2026-12-29T10:00:00Z")),
        "ZQX-5": record(question(1, at="bad")),
        "ZQX-6": record(question(1)),
    }
    works = [
        work("ZQX-1"),
        work("ZQX-2", lines=[line("Which port?")]),
        work("ZQX-3", state="waiting"),
        work("ZQX-4"),
        work("ZQX-5"),
        work("ZQX-6", state="idle"),
    ]
    got = [(n.kind, n.work_key) for n in needs(*works, records=records)]
    assert got == [
        ("choice", "ZQX-6"),
        ("prompt", "ZQX-3"),
        ("card", "ZQX-1"),
        ("step", "ZQX-2"),
        ("review", "ZQX-2"),
        ("yes", "ZQX-2"),
        ("choice", "ZQX-4"),
        ("choice", "ZQX-2"),
        ("choice", "ZQX-5"),
        ("unstored", "ZQX-2"),
    ]


def test_no_command_or_message_text_reaches_a_need():
    secret = dict(shown="SECRET-TEXT", call={"command": "SECRET-TEXT"})
    held = record(
        question(
            1,
            "message",
            "Send it?",
            act={**DEPLOY, "kind": "person"},
            message={"text": "SECRET-TEXT"},
            **secret,
        ),
        merge_question(2, **secret),
        question(3, "action", "Do it", **secret),
        report(),
    )
    lines = [line("SECRET-TEXT", sort="send")]
    found = needs(work(KEY, lines=lines), records={KEY: held})
    assert len(found) == 3
    assert "SECRET-TEXT" not in json.dumps([n.model_dump(mode="json") for n in found])


@pytest.mark.parametrize("reading", [Reading(state="not_read", why="busy"), Reading(state="none")])
def test_record_that_was_not_read_keeps_the_boards_items(reading):
    held = reading.model_copy(update={"items": items(entry())})
    inp = inputs(work(KEY, lines=[line("Which port?")]), records={KEY: held})
    facts = work_facts(inp.board.value["works"][0], inp)
    assert facts.reading.state == reading.state
    assert [n.kind for n in needs_for([facts], inp)] == ["unstored"]


def test_record_that_the_rules_cannot_trust_is_not_read():
    bad = record(entry(), item("question", number="1"))
    inp = inputs(work(KEY), records={KEY: bad})
    facts = work_facts(work(KEY), inp)
    assert facts.reading.state == "not_read" and facts.reading.why
    assert needs_for([facts], inp) == []


def test_any_fault_in_the_rules_is_not_read(monkeypatch):
    def broken(_):
        raise KeyError("SECRET-TEXT")

    monkeypatch.setattr(factory_needs, "steps", broken)
    inp = inputs(work(KEY), records={KEY: record(entry())})
    facts = work_facts(work(KEY), inp)
    assert (facts.reading.state, facts.reading.why) == ("not_read", "KeyError")
    assert needs_for([facts], inp) == []


def test_work_with_no_reading_is_not_read():
    inp = inputs(work(KEY)).model_copy(update={"records": {}})
    assert work_facts(work(KEY), inp).reading.state == "not_read"


@pytest.mark.parametrize(
    "broken",
    [
        {},
        {"key": KEY},
        {"key": KEY, "lead": None, "needs_you": None},
        {"key": KEY, "lead": {"state": None, "note": None}},
        {"key": KEY, "lead": {"state": "idle"}, "needs_you": {}},
        {"key": KEY, "lead": {"state": "idle"}, "needs_you": {"lines": [None, "x", 3]}},
        {"key": 7, "lead": "x", "needs_you": []},
    ],
)
def test_board_work_with_missing_keys_raises_nothing(broken):
    inp = inputs(broken)
    assert needs_for([work_facts(broken, inp)], inp) == []


def test_waiting_lead_with_a_null_note_is_still_waiting():
    got = one_need({"key": KEY, "lead": {"state": "waiting", "note": None}})
    assert (got.kind, got.work_name, got.since_known) == ("prompt", KEY, False)


def test_waiting_lead_on_a_stale_board_is_shown_but_confirms_nothing():
    got = one_need(work(KEY, state="waiting"), board_age=40)
    assert (got.kind, got.confirmed, got.blocks) == ("prompt", False, False)


@pytest.mark.parametrize("age", [40, -6, None])
def test_stale_future_or_undated_board_blocks_nothing(age):
    works = work(KEY, state="waiting"), work(OTHER, state="idle")
    records = {OTHER: record(entry())}
    inp = inputs(*works, records=records, board_age=age or 0)
    if age is None:
        inp = inp.model_copy(update={"board": Sourced(value=board(*works))})
    got = needs_for([work_facts(one, inp) for one in works], inp)
    assert [(n.kind, n.blocks) for n in got] == [("card", False), ("prompt", False)]
    assert not got[1].confirmed


def test_merged_item_on_a_stale_board_does_not_block():
    records = {KEY: record(report(), merge_question())}
    got = one_need(work(KEY, state="waiting"), records=records, hosts=open_host(), board_age=40)
    assert (got.kind, got.blocks) == ("review", False)


def test_board_just_fresh_enough_still_blocks():
    got = one_need(work(KEY, state="waiting"), board_age=30)
    assert (got.confirmed, got.blocks) == (True, True)


@pytest.mark.parametrize("sort", ["choice", "action"])
def test_question_with_an_empty_ask_uses_its_title(sort):
    got = one_need(work(KEY), records={KEY: record(question(1, sort, ""))})
    assert got.act == "t"


def test_question_with_no_text_at_all():
    held = record(item("question", number=1, sort="choice", ask="", title=""))
    assert one_need(work(KEY), records={KEY: held}).act == "A question with no text"


@pytest.mark.parametrize(
    "sort,act", [("send", "A message waits to be sent"), ("decide", "An ask with no text")]
)
def test_empty_line_says_what_it_is(sort, act):
    assert one_need(work(KEY, lines=[line("", sort=sort)])).act == act


@pytest.mark.parametrize(
    "held",
    [record(entry()), record(entry(not_ready="Which region?"), approved())],
)
def test_line_naming_a_card_that_waits_is_stored(held):
    got = one_need(work(KEY, lines=[line(f"Look at {KEY} card.")]), records={KEY: held})
    assert got.kind != "unstored"


@pytest.mark.parametrize(
    "text,held",
    [
        (f"{KEY} card", record(entry(), approved())),
        (f"{KEY} card", record(entry(), item("card-held"))),
        (f"{KEY} cards", record(entry())),
        (f"X{KEY} card", record(entry())),
        (f"{KEY.lower()} card", record(entry())),
        (
            f"{KEY} step 1",
            record(
                entry(("Turn", "ok")),
                approved(),
                item("need-done", ref="0001", what="Turn", check="c"),
            ),
        ),
        (f"{KEY} step 11", record(entry(("Turn", "now")), approved())),
    ],
)
def test_line_naming_nothing_stored_is_its_own_item(text, held):
    got = needs(work(KEY, lines=[line(text)]), records={KEY: held})
    assert "unstored" in [n.kind for n in got]


def test_line_naming_a_step_that_is_an_item_is_stored():
    held = record(entry(("Turn", "now")), approved())
    got = one_need(work(KEY, lines=[line(f"Do {KEY} step 1 please")]), records={KEY: held})
    assert got.kind == "step"


def test_line_naming_an_after_step_is_shown():
    held = record(entry(("Turn", "after")), approved())
    got = one_need(work(KEY, lines=[line(f"Do {KEY} step 1 now?")]), records={KEY: held})
    assert (got.kind, got.act) == ("unstored", f"Do {KEY} step 1 now?")


def test_line_naming_a_step_inside_a_waiting_card_is_shown():
    held = record(entry(("Turn", "now")))
    got = needs(work(KEY, lines=[line(f"Do {KEY} step 1 please")]), records={KEY: held})
    assert [n.kind for n in got] == ["card", "unstored"]


@pytest.mark.parametrize("state", [None, "later", "", 3, ["open"]])
def test_line_in_an_unknown_state_is_shown(state):
    assert one_need(work(KEY, lines=[line("Which port?", state=state)])).kind == "unstored"


def test_line_with_no_state_is_shown():
    assert one_need(work(KEY, lines=[{"text": "Which port?"}])).kind == "unstored"


@pytest.mark.parametrize("seconds,recent", [(179, True), (181, False), (-5, True), (-6, False)])
def test_recent_write_limits(seconds, recent):
    assert factory_needs.wrote_recently(wrote(seconds), NOW) is recent


def test_unstored_line_carries_the_boards_pick():
    given = {**line("Which port?"), "pick": "8080"}
    assert one_need(work(KEY, lines=[given])).pick == "8080"


def test_one_works_failing_record_leaves_the_other_works_items_alone():
    good = {KEY: record(entry())}
    alone = needs(work(KEY), records=good)
    bad = {OTHER: record(item("question", number="1"))}
    assert needs(work(KEY), work(OTHER), records={**good, **bad}) == alone
