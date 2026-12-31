"""What was not read: each way a source can be unread or old is named."""

import pytest

from services.factory_models import Reading, Sourced
from tests.api.factory_fixtures import (
    PULL,
    ago,
    answered,
    board,
    entry,
    host,
    item,
    line,
    pr,
    read,
    sourced,
    unread,
    view_of,
    work,
)


def test_everything_read_leaves_not_read_empty():
    view = view_of(work("ZQX-104"))
    assert (view.not_read, view.works, view.resting.works_not_read) == ([], 1, 0)


@pytest.mark.parametrize(
    ("good_at_age", "why"),
    [
        (40, "last read 40 s ago"),
        (31, "last read 31 s ago"),
        (-60, "its time is in the future"),
        (None, "never read"),
        (30, None),
        (-5, None),
    ],
)
def test_an_old_board_is_not_read(good_at_age, why):
    one = work("ZQX-104")
    held = (
        Sourced(value=board(one), why="exited 1")
        if good_at_age is None
        else sourced(board(one), good_at_age, "exited 1")
    )
    got = unread(view_of(one, board=held))
    assert [entry for entry in got if entry[0] == "board"] == (
        [("board", None, why)] if why else []
    )


@pytest.mark.parametrize(
    ("held", "why"),
    [
        (Sourced(why="exited 1"), "exited 1"),
        (Sourced(), "never read"),
        (sourced([1]), "never read"),
    ],
)
def test_no_board_yet_has_works_none_not_zero(held, why):
    view = view_of(board=held)
    assert (view.installed, view.works, view.needs, view.rows) == (True, None, [], [])
    assert unread(view) == [("board", None, why)]


def test_board_with_no_work_has_works_zero():
    view = view_of()
    assert (view.works, view.not_read, view.resting.works) == (0, [], 0)


def test_board_with_only_skipped_works_has_a_not_read_entry():
    held = sourced(board(problems=["ZQX-104 was skipped"]))
    view = view_of(board=held)
    assert (view.works, unread(view)) == (0, [("board", None, "ZQX-104 was skipped")])


def test_a_board_entry_that_is_no_work_is_said_once():
    held = sourced(board("zqx", {"title": "x"}, {"key": 5}, {"key": ""}))
    view = view_of(board=held)
    assert view.works == 0
    assert unread(view) == [("board", None, "a Work on the board could not be read")]


@pytest.mark.parametrize(
    ("value", "why"),
    [
        ({"v": 1, "problems": []}, "its list of Works could not be read"),
        ({"v": 1, "works": [], "problems": "zqx"}, "a board problem could not be read"),
        ({"v": 1, "works": []}, "a board problem could not be read"),
    ],
)
def test_a_board_part_that_is_no_list_is_not_read(value, why):
    assert unread(view_of(board=sourced(value))) == [("board", None, why)]


@pytest.mark.parametrize("v", [2, 0, "1", 1.0, True, None, "missing"])
def test_a_board_in_another_format_is_no_board(v):
    one = work("ZQX-104", state="waiting", lines=[line("Which port?")])
    held = {**board(one, problems=["zqx skipped"]), "v": v}
    if v == "missing":
        del held["v"]
    view = view_of(one, board=sourced(held))
    assert (view.installed, view.works, view.needs, view.rows) == (True, None, [], [])
    assert unread(view) == [("board", None, "the board's format is not one this page knows")]


@pytest.mark.parametrize("needs_you", [None, "zqx"])
def test_a_work_with_no_needs_block_is_not_read(needs_you):
    view = view_of(work("ZQX-104", needs_you=needs_you))
    assert unread(view) == [("needs", "ZQX-104", "no needs block")]
    assert view.resting.works_not_read == 1


def test_needs_block_five_minutes_behind_the_transcript_is_not_read_and_four_minutes_is_fine():
    def got(wrote_at, needs_at="2026-12-30T10:00:00.000Z"):
        return unread(view_of(work("ZQX-104", needs_at=needs_at, wrote_at=wrote_at)))

    behind = [("needs", "ZQX-104", "its lead wrote after the needs block")]
    assert got("2026-12-30T10:05:01.000Z") == behind
    assert got("2026-12-30T10:05:00.000Z") == []
    assert got("2026-12-30T10:04:00.000Z") == []
    assert got("2026-12-30T10:09:00.000Z", needs_at="") == []


def test_an_ended_lead_that_wrote_after_the_needs_block_is_still_said():
    one = work("ZQX-104", state="not running", wrote_at="2026-12-30T10:05:01.000Z")
    assert unread(view_of(one)) == [("needs", "ZQX-104", "its lead wrote after the needs block")]


WROTE_AFTER = ("needs", "ZQX-104", "its lead wrote after the needs block")


@pytest.mark.parametrize("state", ["not running", "idle"])
def test_a_lead_that_wrote_after_its_asks_is_named_even_at_a_future_time(state):
    one = work("ZQX-104", state=state, needs_at=ago(60), wrote_at=ago(60 - 3600))
    live = [AGE_UNKNOWN] if state == "idle" else []
    assert unread(view_of(one)) == [WROTE_AFTER, *live]


AGE_UNKNOWN = ("needs", "ZQX-104", "the age of its asks is not known")


@pytest.mark.parametrize("state", ["busy", "idle", "waiting"])
@pytest.mark.parametrize(
    ("needs_at", "wrote_at"),
    [
        ("2026-12-30T10:00:00.000Z", ""),
        ("2026-12-30T10:00:00.000Z", None),
        ("2026-12-30T10:00:00.000Z", "zqx"),
        ("zqx", "2026-12-30T10:00:00.000Z"),
        ("2026-12-30T10:00:00", "2026-12-30T10:00:00.000Z"),
        (ago(-6), ago(60)),
        (ago(60), ago(-6)),
        (ago(-3600), ago(-3600)),
        (1798624800, "2026-12-30T10:00:00.000Z"),
        (0, "2026-12-30T10:00:00.000Z"),
        (["2026-12-30T10:00:00.000Z"], "2026-12-30T10:00:00.000Z"),
    ],
)
def test_asks_of_unknown_age_are_not_read_under_a_live_lead(state, needs_at, wrote_at):
    one = work("ZQX-104", state=state, needs_at=needs_at, wrote_at=wrote_at)
    assert unread(view_of(one)) == [AGE_UNKNOWN]


def test_a_report_a_few_seconds_ahead_of_this_clock_is_trusted():
    assert unread(view_of(work("ZQX-104", needs_at=ago(-5), wrote_at=ago(-5)))) == []


@pytest.mark.parametrize("state", ["not running", "odd"])
def test_the_age_of_asks_is_not_judged_for_an_ended_or_unknown_lead(state):
    view = view_of(work("ZQX-104", state=state, wrote_at=""))
    assert AGE_UNKNOWN not in unread(view)


@pytest.mark.parametrize("needs_you", [{}, {"session_wrote_at": ""}, {"at": "", "lines": []}])
def test_a_needs_block_with_no_report_yet_is_read(needs_you):
    assert view_of(work("ZQX-104", needs_you=needs_you)).not_read == []


def test_two_works_under_one_key_are_said():
    view = view_of(
        work("ZQX-104", title="First"),
        work("ZQX-104", title="Second"),
        work("ZQX-104", title="Third"),
    )
    assert unread(view) == [("board", "ZQX-104", "two Works on the board share this key")]
    assert (view.works, [row.title for row in view.rows]) == (1, ["First"])
    assert view.resting.works_not_read == 0


def test_two_works_whose_keys_differ_only_by_case_share_a_key():
    records = {"zqx-104": read(entry()), "ZQX-104": read(entry())}
    view = view_of(work("zqx-104", title="First"), work("ZQX-104", title="Second"), records=records)
    assert unread(view) == [("board", "zqx-104", "two Works on the board share this key")]
    assert (view.works, [row.title for row in view.rows]) == (1, ["First"])
    assert [need.work_name for need in view.needs] == ["First"]


@pytest.mark.parametrize(
    ("state", "age", "why"),
    [
        ("odd", 0, "state not known (odd)"),
        ("", 0, "state not known"),
        ("busy", 31, "the board is too old to tell"),
        ("busy", -60, "the board is too old to tell"),
    ],
)
def test_the_lead_entry_says_why(state, age, why):
    one = work("ZQX-104", state=state)
    view = view_of(one, board=sourced(board(one), age))
    assert [entry for entry in unread(view) if entry[0] == "lead"] == [("lead", "ZQX-104", why)]


def test_one_pull_request_of_two_works_is_filed_under_the_first_by_key():
    records = {key: read(entry(), pr()) for key in ("ZQX-104", "ZQX-105")}
    view = view_of(work("ZQX-105"), work("ZQX-104"), records=records)
    assert unread(view) == [("code host", "ZQX-104", "acme/zqx-app#7: state not read")]


@pytest.mark.parametrize(
    ("state", "dicts"), [("odd", ()), ("busy", (entry(), pr()))], ids=["lead", "code host"]
)
def test_a_lead_or_code_host_entry_alone_leaves_every_work_read(state, dicts):
    view = view_of(work("ZQX-104", state=state), records={"ZQX-104": read(*dicts)})
    assert view.not_read and view.resting.works_not_read == 0


def test_a_record_that_could_not_be_read_is_listed_and_no_record_is_not():
    works = [work("ZQX-104"), work("ZQX-105")]
    records = {"ZQX-104": Reading(state="not_read", why="busy")}
    view = view_of(*works, records=records)
    assert unread(view) == [("record", "ZQX-104", "busy")]


def test_unreadable_pull_request_reports_are_said_once_for_each_stage():
    bad = item("report", stage="pull request", pull={"repo": "zqx"})
    worse = item("report", stage="pull request", pull={"repo": "sam"})
    merged = item("report", stage="main", pull={"repo": "sam"})
    records = {"ZQX-104": read(entry(), bad, worse, merged)}
    view = view_of(work("ZQX-104"), work("ZQX-105"), records=records)
    assert unread(view) == [
        ("record", "ZQX-104", "a report of stage main names no readable pull request"),
        ("record", "ZQX-104", "a report of stage pull request names no readable pull request"),
    ]
    assert view.resting.works_not_read == 1


@pytest.mark.parametrize(
    ("hosts", "why"),
    [
        ({}, "state not read"),
        ({PULL: Sourced(why="exited 1")}, "exited 1"),
        ({PULL: answered(age=241)}, "state not read"),
        ({PULL: sourced({"state": "OPEN"})}, "state not read"),
        ({PULL: sourced(host(), 10, why="exited 1")}, "exited 1"),
        ({PULL: answered()}, None),
    ],
    ids=["absent", "failed", "old", "no draft flag", "last refresh failed", "answered"],
)
def test_a_review_the_host_did_not_answer_for_is_listed(hosts, why):
    view = view_of(work("ZQX-104"), records={"ZQX-104": read(entry(), pr())}, hosts=hosts)
    expected = [("code host", "ZQX-104", f"acme/zqx-app#7: {why}")] if why else []
    assert unread(view) == expected


def test_a_lead_that_is_not_known_is_listed():
    works = [work("ZQX-104", state="odd"), work("ZQX-105", state=None)]
    assert unread(view_of(*works)) == [
        ("lead", "ZQX-104", "state not known (odd)"),
        ("lead", "ZQX-105", "state not known"),
    ]


def test_a_manager_that_is_not_known_is_listed():
    view = view_of(manager_find=Sourced(why="exited 1"))
    assert unread(view) == [("manager", None, "exited 1")]
    assert unread(view_of(manager_find=Sourced())) == [("manager", None, "state not known")]


def test_entries_are_ordered_board_then_work_then_source():
    works = [work("ZQX-105", needs_you=None, state="odd"), work("ZQX-104", state="odd")]
    held = sourced(board(*works, problems=["b", "a", "b"]))
    view = view_of(*works, board=held, manager_find=Sourced())
    assert [one[:2] for one in unread(view)] == [
        ("board", None),
        ("board", None),
        ("manager", None),
        ("lead", "ZQX-104"),
        ("lead", "ZQX-105"),
        ("needs", "ZQX-105"),
    ]


ASKS_UNREAD = ("needs", "ZQX-104", "its asks could not be read")


def with_lines(lines) -> dict:
    one = work("ZQX-104")
    one["needs_you"]["lines"] = lines
    return one


@pytest.mark.parametrize("lines", ["zqx", None, {"a": 1}, ["zqx"], [None, 5]])
def test_asks_that_cannot_be_read_are_not_read(lines):
    view = view_of(with_lines(lines))
    assert unread(view) == [ASKS_UNREAD]
    assert view.resting.works_not_read == 1


@pytest.mark.parametrize("state", ["busy", "not running"])
def test_a_report_with_no_lines_key_is_not_read(state):
    one = work("ZQX-104", state=state)
    del one["needs_you"]["lines"]
    assert unread(view_of(one)) == [ASKS_UNREAD]


@pytest.mark.parametrize("at", ["", None])
def test_a_needs_block_with_no_report_and_no_lines_key_is_read(at):
    one = work("ZQX-104", needs_at=at)
    del one["needs_you"]["lines"]
    assert view_of(one).not_read == []


@pytest.mark.parametrize("problems", [[5], [None, {}], "zqx", None])
def test_a_board_problem_that_is_no_text_is_not_read(problems):
    held = sourced({"v": 1, "works": [], "problems": problems})
    got = unread(view_of(board=held))
    assert got == [("board", None, "a board problem could not be read")]


def test_a_readable_board_problem_is_kept_beside_an_unreadable_one():
    held = sourced(board(problems=["zqx skipped", 5, 6]))
    assert [one[2] for one in unread(view_of(board=held))] == [
        "a board problem could not be read",
        "zqx skipped",
    ]


def merge_question(number=7, **body) -> dict:
    pull = {"repo": "acme/zqx-app", "number": number}
    return item("question", number=1, ask="Merge?", act={"kind": "merge"}, pull=pull, **body)


def host_entries(*dicts, hosts=None) -> list[tuple]:
    view = view_of(work("ZQX-104"), records={"ZQX-104": read(*dicts)}, hosts=hosts or {})
    return [one for one in unread(view) if one[0] == "code host"]


def named(why="state not read") -> list[tuple]:
    return [("code host", "ZQX-104", f"acme/zqx-app#7: {why}")]


def test_a_closed_pull_request_whose_refresh_failed_is_listed_at_once():
    hosts = {PULL: sourced(host("CLOSED"), 10, why="exited 1")}
    assert host_entries(entry(), pr(), hosts=hosts) == named("exited 1")


@pytest.mark.parametrize(
    "held",
    [answered("CLOSED"), answered("MERGED"), answered("MERGED", age=90_000)],
    ids=["closed", "merged", "merged long ago"],
)
def test_a_pull_request_the_host_says_is_over_is_read(held):
    assert host_entries(entry(), pr(), hosts={PULL: held}) == []


@pytest.mark.parametrize(
    ("hosts", "expected"),
    [
        ({}, named()),
        ({PULL: Sourced(why="exited 1")}, named("exited 1")),
        ({PULL: answered(age=241)}, named()),
        ({PULL: answered()}, []),
    ],
    ids=["absent", "failed", "old", "answered"],
)
def test_the_pull_request_of_a_waiting_merge_question_is_listed(hosts, expected):
    assert host_entries(entry(), merge_question(), hosts=hosts) == expected


def test_a_pull_request_named_by_a_report_and_a_question_is_listed_once():
    assert host_entries(entry(), pr(), merge_question()) == named()


def test_an_answered_merge_question_names_no_pull_request():
    done = item("settled", ref="0002")
    assert host_entries(entry(), merge_question(), done) == []


def test_a_pull_request_merged_by_report_is_never_listed():
    records = {
        "ZQX-104": read(entry(), merge_question(), pr()),
        "ZQX-105": read(entry(), pr("main")),
    }
    view = view_of(work("ZQX-104"), work("ZQX-105"), records=records)
    assert view.not_read == []
