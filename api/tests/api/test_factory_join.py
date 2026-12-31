"""The map's rows and the stage bar: no step is claimed that the record does not show."""

from datetime import timedelta

import pytest

from services import factory_join, factory_needs
from services.factory_cli import Ran
from services.factory_join import build_view, rows_for, short_name, stage_for
from services.factory_models import Inputs, Need, Reading, Resting, Sourced
from services.factory_needs import needs_for, work_facts
from tests.api.factory_fixtures import (
    NOW,
    SESSION_ID,
    agent,
    ago,
    board,
    diary,
    host,
    item,
    items,
    line,
    sourced,
    work,
)

PULL = ("acme/zqx-app", 7)
OTHER = ("acme/zqx-app", 8)


def entry(**body) -> dict:
    return item("entry", needs=[], pick="1", **body)


def approved(**body) -> dict:
    made = item("approved", role="tool", sent_at=ago(60), **body)
    made["body"]["line"] = "yes"
    return made


def pr(stage="pull request", number=7, **body) -> dict:
    return item("report", stage=stage, pull={"repo": "acme/zqx-app", "number": number}, **body)


def inputs(works=(), records=None, hosts=None, diaries=None) -> Inputs:
    return Inputs(
        now=NOW,
        installed=True,
        board=sourced(board(*works)),
        manager_find=Sourced(),
        manager_notes=None,
        records=records or {},
        diaries=diaries or {},
        hosts=hosts or {},
        reading=[],
    )


def facts_of(*dicts, state="busy", hosts=None, reading=None):
    one = work("ZQX-104", state=state)
    reading = reading or Reading(state="read", items=items(*dicts))
    inp = inputs([one], {"ZQX-104": reading}, hosts)
    return work_facts(one, inp), inp


def stage_of(*dicts, **given):
    got = stage_for(*facts_of(*dicts, **given))
    return got.step, got.known, got.note


def answered(state="OPEN", draft=True, age=0.0) -> Sourced:
    return sourced(host(state, draft), age)


@pytest.mark.parametrize(
    ("dicts", "hosts", "expected"),
    [
        ((), {}, (0, False, "none")),
        ((entry(),), {}, (1, True, "none")),
        ((entry(), approved()), {}, (3, True, "none")),
        ((entry(), approved(), pr()), {PULL: answered()}, (4, True, "none")),
        ((entry(), approved(), pr()), {PULL: answered(draft=False)}, (5, True, "none")),
        ((entry(), approved(), pr()), {PULL: answered("MERGED", False)}, (6, True, "none")),
        ((entry(), approved(), pr("main")), {}, (6, True, "none")),
    ],
    ids=["handed over", "scoped", "building", "draft", "review", "host merged", "main"],
)
def test_each_stage_step(dicts, hosts, expected):
    assert stage_of(*dicts, hosts=hosts) == expected


def test_no_reading_of_the_record_is_not_read():
    lost = Reading(state="not_read", why="locked")
    assert stage_of(reading=lost) == (0, False, "not_read")
    assert stage_of(reading=Reading(state="none")) == (0, False, "none")


@pytest.mark.parametrize(
    "hosts",
    [
        {},
        {PULL: Sourced(why="exited 1")},
        {PULL: answered(draft=False, age=241)},
        {PULL: answered("CLOSED", age=241)},
        {PULL: sourced({"state": "OPEN"})},
        {PULL: sourced("MERGED")},
        {PULL: answered(draft=False, age=-60)},
    ],
    ids=["absent", "failed", "old open", "old closed", "no draft flag", "no dict", "future"],
)
def test_a_pull_request_the_host_did_not_answer_for_stops_at_draft(hosts):
    assert stage_of(entry(), approved(), pr(), hosts=hosts) == (4, True, "not_read")


def test_a_host_answer_of_240_seconds_is_still_used():
    hosts = {PULL: answered(draft=False, age=240)}
    assert stage_of(entry(), approved(), pr(), hosts=hosts) == (5, True, "none")


def test_a_merge_is_final_however_old_the_answer():
    hosts = {PULL: answered("MERGED", False, age=90_000)}
    assert stage_of(entry(), approved(), pr(), hosts=hosts) == (6, True, "none")


def test_note_closed():
    hosts = {PULL: answered("CLOSED")}
    assert stage_of(entry(), approved(), pr(), hosts=hosts) == (4, True, "closed")


def test_note_held():
    assert stage_of(entry(), item("card-held")) == (1, True, "held")


def test_note_choice_open():
    open_choice = item("entry", needs=[], not_ready="which harbour")
    assert stage_of(open_choice, approved()) == (1, True, "choice_open")


@pytest.mark.parametrize(
    ("card", "note"),
    [
        ((item("entry", needs=[]), item("card-held")), "held"),
        ((item("entry", needs=[], not_ready="which harbour"), approved()), "choice_open"),
    ],
)
def test_a_held_or_open_card_does_not_lower_a_reported_pull_request(card, note):
    hosts = {PULL: answered(draft=False)}
    assert stage_of(*card, pr(), hosts=hosts) == (5, True, note)


def test_note_in_advance():
    assert stage_of(approved(advance=True)) == (0, False, "in_advance")
    assert stage_of(approved()) == (0, False, "none")
    assert stage_of(entry(), approved(advance=True)) == (3, True, "none")


def test_note_stopped_only_while_building():
    assert stage_of(entry(), approved(), state="not running") == (3, True, "stopped")
    assert stage_of(entry(), state="not running") == (1, True, "none")


def test_note_priority_not_read_over_held():
    assert stage_of(entry(), item("card-held"), pr()) == (4, True, "not_read")


def test_note_priority_closed_over_held():
    hosts = {PULL: answered("CLOSED")}
    got = stage_of(entry(), item("card-held"), pr(), hosts=hosts)
    assert got == (4, True, "closed")


def test_note_priority_not_read_over_closed():
    hosts = {PULL: answered("CLOSED")}
    got = stage_of(entry(), approved(), pr(), pr(number=8), hosts=hosts)
    assert got == (4, True, "not_read")


def test_note_priority_held_over_in_advance_and_stopped():
    assert stage_of(approved(advance=True), item("card-held")) == (0, False, "held")
    got = stage_of(entry(), approved(), item("card-held"), state="not running")
    assert got == (1, True, "held")


def test_two_pull_requests_follow_the_one_furthest_back():
    hosts = {PULL: answered("MERGED", False), OTHER: answered()}
    f, inp = facts_of(entry(), approved(), pr(), pr(number=8), hosts=hosts)
    got = stage_for(f, inp)
    assert (got.step, got.prs, got.note) == (4, 2, "none")


def test_entry_newer_comes_from_the_card():
    assert stage_for(*facts_of(approved(), entry())).entry_newer
    assert not stage_for(*facts_of(entry(), approved())).entry_newer


def commit_only() -> dict:
    return item("report", stage="main", commit="abc1234")


def test_a_commit_on_main_with_no_pull_request_is_merged():
    assert stage_of(entry(), approved(), commit_only()) == (6, True, "none")
    hosts = {PULL: answered()}
    got = stage_of(entry(), approved(), commit_only(), pr(), hosts=hosts)
    assert got == (4, True, "none")


@pytest.mark.parametrize(
    ("dicts", "expected"),
    [
        ((entry(),), 1),
        ((entry(), approved()), 3),
        ((entry(), approved(), pr("main")), 4),
        ((entry(), approved(), commit_only()), 4),
    ],
)
def test_an_unreadable_pull_request_caps_the_step(dicts, expected):
    bad = item("report", stage="pull request", pull={"repo": "zqx"})
    got = stage_of(*dicts, bad, state="not running")
    assert got == (expected, True, "not_read")


def row_inputs(*works, records=None, **given):
    records = records or {}
    for one in works:
        records.setdefault(one.get("key", ""), Reading(state="none"))
    inp = inputs(works, records, **given)
    return [work_facts(one, inp) for one in works], inp


def need(key: str, handle: str = "") -> Need:
    return Need(
        id=f"card:{key}:{handle}",
        handle=handle or f"{key} card",
        kind="card",
        act="Approve the handover card",
        work_key=key,
        work_name="Tide gauges",
        since=None,
        since_known=False,
        goes_to="Tell the manager",
        blocks=False,
        confirmed=True,
    )


def rows_of(*works, needs=(), **given):
    facts, inp = row_inputs(*works, **given)
    return rows_for(facts, list(needs), inp)


def test_row_for_live_leads_and_for_works_with_a_need_only():
    works = [
        work("ZQX-101", state="not running"),
        work("ZQX-102", state="not running"),
        work("ZQX-103", state="idle"),
        work("ZQX-104", state="busy"),
        work("ZQX-105", state="waiting"),
        work("ZQX-106", state="odd"),
        work("ZQX-107", state="busy"),
    ]
    rows, more = rows_of(*works, needs=[need("ZQX-102")])
    assert [row.work_key[-3:] for row in rows] == ["102", "104", "107", "105", "103", "106"]
    assert more == 0


def test_rows_with_a_need_follow_the_order_of_their_first_need():
    works = [work(f"ZQX-10{n}") for n in (4, 5)]
    needs = [need("ZQX-105", "ZQX-105 1"), need("ZQX-104"), need("ZQX-105", "ZQX-105 2")]
    rows, _ = rows_of(*works, needs=needs)
    assert [row.work_key for row in rows] == ["ZQX-105", "ZQX-104"]
    assert rows[0].next.text == "ZQX-105 1"


def test_rows_with_a_need_are_never_folded_away():
    works = [work(f"ZQX-{n}") for n in range(101, 113)]
    needs = [need(f"ZQX-{n}") for n in range(102, 113)]
    rows, more = rows_of(*works, needs=needs)
    assert [row.work_key for row in rows] == [n.work_key for n in needs]
    assert more == 1


def test_ten_live_leads_fold_one():
    rows, more = rows_of(*[work(f"ZQX-{n}") for n in range(101, 111)])
    assert (len(rows), more, rows[-1].work_key) == (9, 1, "ZQX-109")


@pytest.mark.parametrize(
    ("title", "name"),
    [
        ("Tide gauges", "Tide gauges"),
        ("a" * 40, "a" * 40),
        (
            "Tide gauges for the whole northern coast and its islands",
            "Tide gauges for the whole northern coast…",
        ),
        (
            "Tide gauges for every harbour on the northern coast",
            "Tide gauges for every harbour on the…",
        ),
        ("b" * 50, "b" * 40 + "…"),
        ("", ""),
        ("   ", ""),
    ],
)
def test_short_name_cuts_at_a_word(title, name):
    assert short_name(title) == name


def test_next_is_the_first_need_then_needs_a_lead_then_the_usual_step():
    building = Reading(state="read", items=items(entry(), approved()))
    merged = Reading(state="read", items=items(entry(), pr("main")))

    def next_of(state="busy", reading=building, needs=()):
        one = work("ZQX-104", state=state)
        rows, _ = rows_of(one, needs=needs, records={"ZQX-104": reading})
        return rows[0].next.text, rows[0].next.need_id, rows[0].next.inferred

    first = need("ZQX-104")
    assert next_of("not running", needs=[first]) == ("ZQX-104 card", first.id, False)
    assert next_of() == ("draft pull request", None, True)
    assert next_of(reading=merged) == ("not known", None, False)
    assert next_of(reading=Reading(state="none")) == ("not known", None, False)


def records_of(**works) -> dict:
    return {
        f"ZQX-{key[1:]}": Reading(state="read", items=items(*dicts)) for key, dicts in works.items()
    }


@pytest.mark.parametrize(
    ("hosts", "note"),
    [({PULL: answered("CLOSED")}, "closed"), ({}, "not_read")],
)
def test_next_does_not_guess_past_a_stage_it_cannot_stand_on(hosts, note):
    records = records_of(w104=(entry(), approved(), pr()))
    rows, _ = rows_of(work("ZQX-104"), records=records, hosts=hosts)
    assert (rows[0].stage.note, rows[0].next.text, rows[0].next.inferred) == (
        note,
        "not known",
        False,
    )


def test_a_stopped_build_gets_a_row_that_needs_a_lead():
    building = (entry(), approved())
    works = [
        work("ZQX-101"),
        work("ZQX-102", state="not running"),
        work("ZQX-103", state="not running"),
        work("ZQX-104", state="not running"),
    ]
    records = records_of(w102=building, w103=(entry(),), w104=building)
    rows, more = rows_of(*works, needs=[need("ZQX-104")], records=records)
    assert [row.work_key for row in rows] == ["ZQX-104", "ZQX-102", "ZQX-101"]
    assert more == 0
    stopped = rows[1]
    assert stopped.stage.note == "stopped"
    assert (stopped.next.text, stopped.next.need_id, stopped.next.inferred) == (
        "needs a lead",
        None,
        False,
    )


def test_a_stopped_build_is_never_folded_away():
    asking = [work(f"ZQX-{n}") for n in range(101, 110)]
    stopped, idle = work("ZQX-110", state="not running"), work("ZQX-111", state="idle")
    records = records_of(w110=(entry(), approved()))
    needs = [need(one["key"]) for one in asking]
    rows, more = rows_of(*asking, stopped, idle, needs=needs, records=records)
    assert [row.work_key for row in rows] == [n.work_key for n in needs] + ["ZQX-110"]
    assert more == 1


def test_the_needs_of_a_board_land_on_their_rows():
    step = {"what": "Sign in", "check": "a", "when": "now"}
    records = records_of(
        w104=(item("entry", needs=[step], pick="1"), approved()),
        w105=(entry(), approved(), pr()),
    )
    works = [work("ZQX-104", state="idle"), work("ZQX-105", state="idle")]
    facts, inp = row_inputs(*works, records=records, hosts={PULL: answered()})
    needs = needs_for(facts, inp)
    first = {}
    for one in needs:
        first.setdefault(one.work_key, one)
    assert {key: one.kind for key, one in first.items()} == {"ZQX-104": "step", "ZQX-105": "review"}
    rows, _ = rows_for(facts, needs, inp)
    assert {row.work_key: row.next.need_id for row in rows} == {
        key: one.id for key, one in first.items()
    }


@pytest.mark.parametrize("title", ["", "   "])
def test_a_work_with_no_title_is_named_by_its_key(title):
    rows, _ = rows_of(work("ZQX-104", title=title))
    assert (rows[0].name, rows[0].title) == ("ZQX-104", "ZQX-104")


def test_later_lists_after_steps():
    steps = [
        {"what": "Sign in", "check": "a", "when": "now"},
        {"what": "Flip the switch", "check": "b", "when": "after"},
        {"what": "Tell Robin", "check": "c", "when": "after", "state": "ok"},
    ]
    reading = Reading(state="read", items=items(item("entry", needs=steps)))
    rows, _ = rows_of(work("ZQX-104"), records={"ZQX-104": reading})
    assert rows[0].later == ["Flip the switch"]


def test_yes_given_is_counted_on_the_row():
    asked = [item("question", id=f"q{n}", number=n) for n in (1, 2, 3)]
    grants = [item("grant", ref=f"q{n}") for n in (1, 2)]
    reading = Reading(state="read", items=items(*asked, *grants))
    rows, _ = rows_of(work("ZQX-104"), records={"ZQX-104": reading})
    assert rows[0].yes_given == 2


def test_session_that_is_not_a_uuid_is_dropped():
    rows, _ = rows_of(work("ZQX-104", session="../zqx"), work("ZQX-105"))
    assert [row.lead.session for row in rows] == [None, SESSION_ID]


def test_the_lead_says_why_it_is_not_known_or_that_it_is_at_a_prompt():
    wrote = {"ZQX-104": diary(agent(last=10))}
    works = [work("ZQX-104", state="not running"), work("ZQX-105", state="waiting")]
    rows, _ = rows_of(*works, diaries=wrote)
    seen = {r.work_key: r.lead for r in rows}
    stale, prompt = seen["ZQX-104"], seen["ZQX-105"]
    assert (stale.state, stale.stale, stale.at_prompt) == ("not_known", True, False)
    assert stale.raw_state == "not running"
    assert (prompt.stale, prompt.at_prompt) == (False, True)
    assert rows[1].agent.state == "working" and rows[0].agent.state == "not_known"


def test_a_board_work_with_missing_keys_still_makes_a_row():
    rows, more = rows_of({"key": "ZQX-104"}, {})
    by_key = {row.work_key: row for row in rows}
    one = by_key["ZQX-104"]
    assert (one.name, one.title, one.repo, one.lead.raw_state) == ("ZQX-104", "ZQX-104", "", "")
    assert by_key[""].record == "not_read" and more == 0


def test_the_repo_is_the_leads_then_the_first_listed():
    own = work("ZQX-104", repos=("zqx-web",))
    own["lead"] = {**own["lead"], "repo": "zqx-app"}
    rows, _ = rows_of(own, work("ZQX-105", repos=("zqx-web", "zqx-app")))
    assert [row.repo for row in rows] == ["zqx-app", "zqx-web"]


def test_a_repo_of_the_lead_that_is_not_text_is_passed_over():
    own = work("ZQX-104", repos=("zqx-web",))
    own["lead"] = {**own["lead"], "repo": 5}
    rows, _ = rows_of(own)
    assert rows[0].repo == "zqx-web"


def watching() -> Sourced:
    return sourced(Ran(True, 0, "zqx-manager\n", "", 0.1))


def whole(*works, records=None, **given) -> Inputs:
    records = dict(records or {})
    for one in works:
        records.setdefault(one["key"], Reading(state="none"))
    base = inputs(works, records, given.pop("hosts", None), given.pop("diaries", None))
    return base.model_copy(update={"manager_find": watching(), **given})


def read(*dicts) -> Reading:
    return Reading(state="read", items=items(*dicts))


def unread(view) -> list[tuple]:
    return [(one.source, one.work_key, one.why) for one in view.not_read]


def view_of(*works, **given):
    return build_view(whole(*works, **given))


def test_everything_read_leaves_not_read_empty():
    view = view_of(work("ZQX-104"))
    assert (view.not_read, view.works, view.resting.works_not_read) == ([], 1, 0)


@pytest.mark.parametrize(
    ("good_at_age", "why"),
    [
        (40, "last read 40 s ago"),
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
    held = sourced({"works": ["zqx", {"title": "x"}, {"key": 5}, {"key": ""}]})
    view = view_of(board=held)
    assert view.works == 0
    assert unread(view) == [("board", None, "a Work on the board could not be read")]


@pytest.mark.parametrize(
    ("value", "why"),
    [
        ({}, "its list of Works could not be read"),
        ({"works": [], "problems": "zqx"}, "a board problem could not be read"),
    ],
)
def test_a_board_part_that_is_no_list_is_not_read(value, why):
    assert unread(view_of(board=sourced(value))) == [("board", None, why)]


def test_a_key_listed_twice_keeps_the_first():
    view = view_of(work("ZQX-104", title="First"), work("ZQX-104", title="Second"))
    assert (view.works, [row.title for row in view.rows]) == (1, ["First"])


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
    assert got("") == got("zqx") == got("2026-12-30T10:09:00.000Z", needs_at="") == []


def test_a_record_that_could_not_be_read_is_listed_and_no_record_is_not():
    works = [work("ZQX-104"), work("ZQX-105")]
    records = {"ZQX-104": Reading(state="not_read", why="busy")}
    view = view_of(*works, records=records)
    assert unread(view) == [("record", "ZQX-104", "busy")]


def test_each_unreadable_pull_request_report_is_listed_once():
    bad = item("report", stage="pull request", pull={"repo": "zqx"})
    worse = item("report", stage="pull request", pull={"repo": "sam"})
    view = view_of(work("ZQX-104"), work("ZQX-105"), records={"ZQX-104": read(entry(), bad, worse)})
    assert [one[:2] for one in unread(view)] == [("record", "ZQX-104")] * 2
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
        ("lead", "ZQX-104", "odd"),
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


def test_resting_works_are_open_works_with_no_row_and_not_folded():
    live = [work(f"ZQX-{n}") for n in range(101, 111)]
    view = view_of(*live, work("ZQX-111", state="not running"))
    assert (len(view.rows), view.more_rows, view.resting.works) == (9, 1, 1)


def test_unchecked_counts_only_open_and_answered_lines_of_ended_or_unknown_leads():
    states = ["open", "answered?", None, "zqx", "answered", "decided", "fact"]
    lines = [line("Which port?", state=state, id=f"a-{n}") for n, state in enumerate(states)]
    missing = line("Which port?", id="a-8")
    del missing["state"]
    stored = [
        line("ZQX-105 2 waits", id="a-9"),
        line("ZQX-105 step 1 waits", id="a-10"),
    ]
    step = {"what": "Sign in", "check": "a", "when": "now"}
    record = read(item("entry", needs=[step]), item("question", number=2), item("card-held"))
    works = [
        work("ZQX-106", state="odd", lines=[line("Which port?")]),
        work("ZQX-105", state="not running", lines=[*lines, missing, *stored]),
        work("ZQX-104", state="idle", lines=lines),
        work("ZQX-107", state="not running", lines=[line("x", state="answered")]),
    ]
    view = view_of(*works, records={"ZQX-105": record})
    assert [(one.work_key, one.count) for one in view.resting.unchecked] == [
        ("ZQX-105", 5),
        ("ZQX-106", 1),
    ]
    assert view.resting.unchecked[0].work_name == "Tide gauges"


def test_not_installed_is_an_empty_view_with_works_none():
    view = view_of(work("ZQX-104"), installed=False, reading=["ZQX-104"])
    assert (view.installed, view.works, view.needs, view.rows, view.more_rows) == (
        False,
        None,
        [],
        [],
        0,
    )
    assert view.resting == Resting(works=0, unchecked=[], works_not_read=0)
    assert (view.not_read, view.sources) == ([], {})
    assert (view.manager.state, view.reading, view.read_at) == ("quiet", ["ZQX-104"], NOW)


def test_a_record_for_a_work_that_left_the_board_is_ignored():
    left = read(entry(), pr())
    view = view_of(
        work("ZQX-104"),
        records={"ZQX-999": left},
        diaries={"ZQX-999": diary()},
        hosts={PULL: answered()},
    )
    assert (view.needs, view.not_read, [r.work_key for r in view.rows]) == ([], [], ["ZQX-104"])
    assert set(view.sources) == {"board", "manager"}


def test_sources_hold_the_newest_good_answer_of_each_kind():
    works = [work("ZQX-104"), work("ZQX-105")]
    records = {"ZQX-104": read(entry(), pr(), pr(number=8))}
    view = view_of(
        *works,
        records=records,
        diaries={"ZQX-104": diary(age=50), "ZQX-105": diary(age=20)},
        hosts={PULL: answered(age=90), OTHER: answered(age=30)},
        board=sourced(board(*works), 12),
    )
    ages = {name: (NOW - at) / timedelta(seconds=1) for name, at in view.sources.items()}
    assert ages == {"board": 12, "manager": 0, "agents": 20, "code host": 30}
    never = view_of(*works, diaries={"ZQX-104": Sourced(why="x")}, manager_find=Sourced())
    assert set(never.sources) == {"board"}


def test_whole_view_from_the_working_fixture():
    step = {"what": "Reload the cloud sign-in", "check": "aws sts", "when": "now"}
    records = {
        "ZQX-104": read(item("entry", needs=[step], pick="1"), approved()),
        "ZQX-105": read(entry(), approved(), pr()),
    }
    works = [work("ZQX-104", state="idle"), work("ZQX-105", state="idle")]
    view = view_of(*works, records=records, hosts={PULL: answered()}, reading=["ZQX-105"])
    assert [need.handle for need in view.needs] == ["ZQX-104 step 1", "zqx-app#7"]
    assert [(r.work_key, r.stage.step, r.next.text) for r in view.rows] == [
        ("ZQX-104", 3, "ZQX-104 step 1"),
        ("ZQX-105", 4, "zqx-app#7"),
    ]
    assert (view.not_read, view.works, view.more_rows) == ([], 2, 0)
    assert (view.reading, view.read_at, view.manager.name) == (["ZQX-105"], NOW, "zqx-manager")


@pytest.mark.parametrize("broken", ["facts", "needs", "row"])
def test_one_work_that_throws_leaves_the_other_intact(monkeypatch, broken):
    module, name = {
        "facts": (factory_join, "work_facts"),
        "needs": (factory_needs, "_card_needs"),
        "row": (factory_join, "_row"),
    }[broken]
    real = getattr(module, name)

    def throws(first, *rest):
        key = first["key"] if broken == "facts" else first.key
        if key == "ZQX-104":
            raise KeyError("zqx")
        return real(first, *rest)

    monkeypatch.setattr(module, name, throws)
    works = [work("ZQX-104"), work("ZQX-105")]
    records = {key: read(entry()) for key in ("ZQX-104", "ZQX-105")}
    view = view_of(*works, records=records)
    assert unread(view) == [("record", "ZQX-104", "could not be joined: KeyError")]
    assert [row.work_key for row in view.rows] == ["ZQX-105"]
    kept = ["ZQX-104", "ZQX-105"] if broken == "row" else ["ZQX-105"]
    assert [need.work_key for need in view.needs] == kept
    assert (view.works, view.resting.works_not_read) == (2, 1)


def test_the_view_never_carries_the_words_of_an_act_or_a_message():
    secret = "SECRET-TEXT"
    asked = item(
        "question",
        number=1,
        ask="May it merge?",
        shown=secret,
        call=secret,
        act={"kind": "merge", "input": {"command": secret, "body": secret}},
    )
    send = line(secret, sort="send")
    records = {"ZQX-104": read(entry(shown=secret), asked, pr(shown=secret, call=secret))}
    works = [
        work("ZQX-104", state="idle", lines=[send]),
        work("ZQX-105", state="not running", lines=[send]),
    ]
    view = view_of(*works, records=records)
    assert view.needs and view.resting.unchecked
    assert secret not in view.model_dump_json()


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


def test_a_needs_block_with_no_lines_key_is_read():
    one = work("ZQX-104")
    del one["needs_you"]["lines"]
    assert view_of(one).not_read == []


@pytest.mark.parametrize("problems", [[5], [None, {}], "zqx", None])
def test_a_board_problem_that_is_no_text_is_not_read(problems):
    held = sourced({"works": [], "problems": problems})
    got = unread(view_of(board=held))
    assert got == [("board", None, "a board problem could not be read")]


def test_a_readable_board_problem_is_kept_beside_an_unreadable_one():
    held = sourced({"works": [], "problems": ["zqx skipped", 5, 6]})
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
