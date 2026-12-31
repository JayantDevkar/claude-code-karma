"""Who counts as alive: a session that cannot be shown to be is "not known"."""

import json
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from services import factory_join
from services.factory_cli import Ran
from services.factory_join import (
    agent_view,
    lead_state,
    manager_view,
    needs_for,
    parse_at,
    parse_clock,
    work_facts,
)
from services.factory_models import AgentView, Inputs, ManagerView, PullRef, Reading, Sourced
from tests.api.factory_fixtures import board, host, item, items, line, sourced, work

NOW = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def utc_zone(monkeypatch):
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def ago(seconds: float) -> str:
    return (NOW - timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def agent(last=10, ended="", started=600, kind="factory:builder") -> dict:
    return {
        "subagent_type": kind,
        "started": ago(started),
        "ended": ended,
        "last_at": "" if last is None else ago(last),
    }


def diary(*agents, problems=(), age=0.0) -> Sourced:
    value = {"agents": list(agents), "problems": list(problems)}
    return Sourced(value=value, good_at=NOW - timedelta(seconds=age))


def find(code: int, out: str = "manager-zqx\n", age: float = 0.0) -> Sourced:
    ran = Ran(code == 0, code, out, "" if code == 0 else f"exited {code}", 0.1)
    return Sourced(value=ran, good_at=NOW - timedelta(seconds=age))


def checked(seconds: float) -> str:
    return f"last check: {(NOW - timedelta(seconds=seconds)):%Y-%m-%d %H:%M}"


def test_parse_at_reads_a_z_time():
    assert parse_at("2026-12-31T11:59:00.250Z") == datetime(
        2026, 12, 31, 11, 59, 0, 250000, tzinfo=timezone.utc
    )


def test_parse_at_turns_an_offset_into_utc():
    got = parse_at("2026-12-31T17:00:00+05:00")
    assert got == NOW and got.utcoffset() == timedelta(0)


@pytest.mark.parametrize(
    "text",
    ["", "soon", "2026-12-31T11:59:00", "0001-01-01T00:00:00+05:00", None, 5, ["x"]],
)
def test_parse_at_refuses_what_it_cannot_place_in_time(text):
    assert parse_at(text) is None


@pytest.mark.parametrize("raw", ["waiting", "blocked", "blocked (no process)"])
def test_blocked_no_process_waits_for_you(raw):
    assert lead_state(raw, "", 0.0, False) == "waits_for_you"


def test_a_waiting_lead_with_a_note_still_waits_for_you():
    assert lead_state("waiting", "two sessions claim it", None, False) == "waits_for_you"


@pytest.mark.parametrize("raw", ["busy", "running", "idle", "not running"])
@pytest.mark.parametrize("age", [None, 30.1])
def test_old_board_makes_every_other_state_not_known(raw, age):
    assert lead_state(raw, "", age, False) == "not_known"


@pytest.mark.parametrize("raw", ["busy", "running", "idle", "not running"])
def test_a_note_makes_every_other_state_not_known(raw):
    assert lead_state(raw, "two sessions claim it", 0.0, False) == "not_known"


@pytest.mark.parametrize(
    "raw,state",
    [
        ("busy", "working"),
        ("running", "working"),
        ("idle", "idle"),
        ("not running", "ended"),
        ("", "not_known"),
        ("starting", "not_known"),
    ],
)
def test_lead_state_of_a_fresh_board(raw, state):
    assert lead_state(raw, "", 30.0, False) == state


def test_not_running_with_a_recent_agent_write_is_not_known():
    assert lead_state("not running", "", 0.0, True) == "not_known"


@pytest.mark.parametrize(
    "source",
    [
        None,
        Sourced(),
        Sourced(good_at=NOW, why="exited 7"),
        Sourced(value={"agents": [], "problems": []}),
        Sourced(value="agents", good_at=NOW),
        Sourced(value={"problems": []}, good_at=NOW),
        Sourced(value={"agents": {}, "problems": []}, good_at=NOW),
        Sourced(value={"agents": None, "problems": []}, good_at=NOW),
    ],
)
def test_no_readable_diary_is_not_known(source):
    assert agent_view(source, NOW) == AgentView(state="not_known")


def test_a_diary_over_60_s_old_is_not_known():
    assert agent_view(diary(age=61), NOW).state == "not_known"
    assert agent_view(diary(age=60), NOW).state == "none"


def test_diary_with_problems_is_not_known():
    source = diary(agent(), problems=["a transcript could not be read"])
    assert agent_view(source, NOW) == AgentView(state="not_known")


def test_a_working_agent_is_described():
    got = agent_view(diary(agent(kind="factory:code-reviewer", started=600)), NOW)
    assert got == AgentView(
        state="working", role="Code reviewer", since=NOW - timedelta(seconds=600)
    )


def test_the_latest_writer_is_shown_and_the_other_working_ones_counted():
    got = agent_view(
        diary(
            agent(last=90, kind="Explore"),
            agent(last=5),
            agent(last=50, ended=ago(20)),
            agent(last=None),
        ),
        NOW,
    )
    assert (got.state, got.role, got.more) == ("working", "Builder", 1)


def test_an_agent_woken_after_its_end_is_working():
    assert agent_view(diary(agent(last=10, ended=ago(100))), NOW).state == "working"


@pytest.mark.parametrize("ended", [ago(5), ago(10)])
def test_an_agent_that_ended_at_or_after_its_last_write_is_not_working(ended):
    assert agent_view(diary(agent(last=10, ended=ended)), NOW).state == "none"


@pytest.mark.parametrize("last", [180, 900])
def test_an_agent_with_no_end_and_an_old_write_is_not_known(last):
    got = agent_view(diary(agent(last=last), agent(last=1000), agent(ended=ago(0))), NOW)
    assert got == AgentView(state="not_known", last_wrote=NOW - timedelta(seconds=last))


@pytest.mark.parametrize("last_at", ["", "soon", None, 12])
def test_an_agent_with_no_end_and_no_readable_write_is_not_known(last_at):
    got = agent_view(diary({**agent(), "last_at": last_at}), NOW)
    assert got == AgentView(state="not_known")


def test_agent_none_needs_every_start_ended():
    done = agent(last=300, ended=ago(300))
    assert agent_view(diary(done, done), NOW) == AgentView(state="none")
    assert agent_view(diary(done, agent(last=300)), NOW).state == "not_known"


def test_a_read_list_with_no_agent_is_none():
    assert agent_view(diary(), NOW) == AgentView(state="none")


@pytest.mark.parametrize("entry", [None, "builder", 3, []])
def test_an_agent_that_cannot_be_read_is_not_none(entry):
    assert agent_view(diary(entry), NOW).state == "not_known"


@pytest.mark.parametrize("ended", ["soon", 5, True])
def test_an_end_that_cannot_be_read_is_not_an_end(ended):
    assert agent_view(diary(agent(last=10, ended=ended)), NOW).state == "working"
    assert agent_view(diary(agent(last=900, ended=ended)), NOW).state == "not_known"


@pytest.mark.parametrize("ended", [None, ""])
def test_a_missing_end_counts_as_no_end(ended):
    assert agent_view(diary(agent(ended=ended)), NOW).state == "working"


@pytest.mark.parametrize("kind", [None, 4, ""])
def test_odd_role_and_start_do_not_raise(kind):
    got = agent_view(diary({**agent(), "subagent_type": kind, "started": 7}), NOW)
    assert got == AgentView(state="working")


def test_clock_reads_three_shapes_and_ignores_a_zone_word():
    want = datetime(2026, 12, 31, 11, 5, tzinfo=timezone.utc)
    for text in ("2026-12-31 11:05", "2026-12-31T11:05:00", "12-31 11:05"):
        assert parse_clock(f"# Raised\nlast check: {text} PDT, all quiet\n", NOW) == want


@pytest.mark.parametrize(
    "text", ["2026-12-31T11:05Z", "2026-12-31T16:35:00.000+05:30", "2026-12-31T04:05-0700"]
)
def test_clock_honours_an_iso_offset(text):
    want = datetime(2026, 12, 31, 11, 5, tzinfo=timezone.utc)
    assert parse_clock(f"last check: {text}", NOW) == want


def test_clock_gives_python_3_10_an_offset_with_a_colon(monkeypatch):
    seen = []
    monkeypatch.setattr(factory_join, "parse_at", seen.append)
    parse_clock("last check: 2026-12-31T04:05-0700", NOW)
    assert seen == ["2026-12-31T04:05:00-07:00"]


def test_clock_is_local_time(monkeypatch):
    monkeypatch.setenv("TZ", "XXX-02")
    time.tzset()
    got = parse_clock("last check: 2026-12-31 13:00", NOW)
    assert got == datetime(2026, 12, 31, 11, 0, tzinfo=timezone.utc)


def test_clock_takes_the_first_last_check_only():
    notes = "last check: 2026-12-31 09:00\nlast check: 2026-12-31 11:00"
    assert parse_clock(notes, NOW).hour == 9
    assert parse_clock("last check: soon\nlast check: 2026-12-31 11:00", NOW) is None


def test_clock_month_day_just_after_new_year_is_last_year():
    now = datetime(2027, 1, 1, 0, 30, tzinfo=timezone.utc)
    got = parse_clock("last check: 12-31 23:50", now)
    assert got == datetime(2026, 12, 31, 23, 50, tzinfo=timezone.utc)


def test_clock_month_day_up_to_a_day_ahead_stays_this_year():
    assert parse_clock("last check: 12-31 23:00", NOW - timedelta(hours=10)).year == 2026


def test_clock_leap_day_takes_the_year_that_has_it():
    now = datetime(2029, 1, 2, tzinfo=timezone.utc)
    assert parse_clock("last check: 02-29 10:00", now).year == 2028
    assert parse_clock("last check: 02-29 10:00", NOW) is None


def test_clock_returns_a_future_time_as_it_is():
    assert parse_clock("last check: 2027-03-01 10:00", NOW).year == 2027


@pytest.mark.parametrize(
    "notes",
    [
        None,
        "",
        "no check here",
        "last check:",
        "last check:\n2026-12-31 11:00",
        "last check: this morning",
        "last check: 2026-13-40 99:00",
        "last check: 2026-12-31",
        "last check: 0000-00-00 00:00",
        "last check: 2026-12-31T11:00+99:00",
        "last check: 2026-12-31 11:055",
    ],
)
def test_clock_garbage_is_none(notes):
    assert parse_clock(notes, NOW) is None


def test_running_with_a_recent_check_is_watching():
    got = manager_view(find(0), checked(17 * 60), NOW)
    assert got == ManagerView(
        state="watching", name="manager-zqx", last_check=NOW - timedelta(minutes=17)
    )
    assert got.says is True


@pytest.mark.parametrize("notes", [checked(3600), checked(6 * 3600), None, "last check: ?"])
def test_running_with_an_old_check_is_quiet_not_watching(notes):
    assert manager_view(find(0), notes, NOW).state == "quiet"


def test_running_with_a_future_check_is_not_known():
    assert manager_view(find(0), checked(-60), NOW).state == "not_known"


def test_find_exit_3_prints_nothing_and_still_runs():
    got = manager_view(find(3, out=""), checked(60), NOW)
    assert (got.state, got.name) == ("watching", "")


def test_find_exit_7_is_stopped_whatever_the_notes_say():
    assert manager_view(find(7, out=""), checked(60), NOW).state == "stopped"


@pytest.mark.parametrize("code", [1, 2, -1, -9])
def test_any_other_find_exit_is_not_known(code):
    assert manager_view(find(code), checked(60), NOW).state == "not_known"


@pytest.mark.parametrize("source", [Sourced(), Sourced(good_at=NOW), find(0, age=31)])
def test_old_find_answer_is_not_known(source):
    assert manager_view(source, checked(60), NOW).state == "not_known"


def test_a_find_answer_with_no_success_time_is_not_known():
    source = Sourced(value=find(0).value)
    assert manager_view(source, checked(60), NOW).state == "not_known"
    assert manager_view(find(0, age=30), checked(60), NOW).state == "watching"


def test_the_shapes_are_frozen():
    for model in (Sourced(), manager_view(Sourced(), None, NOW), agent_view(None, NOW)):
        with pytest.raises(ValidationError):
            setattr(model, next(iter(type(model).model_fields)), None)


@pytest.mark.parametrize("last", [180, 900])
def test_an_agent_that_wrote_after_its_end_and_went_quiet_is_not_known(last):
    got = agent_view(diary(agent(last=last, ended=ago(1000))), NOW)
    assert got == AgentView(state="not_known", last_wrote=NOW - timedelta(seconds=last))


def test_a_future_last_at_is_not_working():
    for ended in ("", ago(100)):
        assert agent_view(diary(agent(last=-5, ended=ended)), NOW).state == "working"
    assert agent_view(diary(agent(last=-6)), NOW) == AgentView(state="not_known")
    assert agent_view(diary(agent(last=-6, ended=ago(100))), NOW) == AgentView(state="not_known")


def test_a_future_good_at_is_not_known():
    assert agent_view(diary(age=-5), NOW).state == "none"
    assert agent_view(diary(age=-6), NOW).state == "not_known"
    assert manager_view(find(0, age=-5), checked(60), NOW).state == "watching"
    assert manager_view(find(0, age=-6), checked(60), NOW).state == "not_known"
    assert lead_state("busy", "", -5.0, False) == "working"
    assert lead_state("busy", "", -6.0, False) == "not_known"


@pytest.mark.parametrize("last_at", [ago(-3600), "soon", 12])
def test_an_ended_agent_with_an_untrusted_last_write_is_not_none(last_at):
    got = agent_view(diary({**agent(ended=ago(100)), "last_at": last_at}), NOW)
    assert got == AgentView(state="not_known")


@pytest.mark.parametrize("last_at", ["", None])
def test_an_ended_agent_with_no_last_write_is_still_ended(last_at):
    got = agent_view(diary({**agent(ended=ago(100)), "last_at": last_at}), NOW)
    assert got == AgentView(state="none")


def test_a_future_end_is_not_an_end():
    assert agent_view(diary(agent(last=10, ended=ago(-3600))), NOW).state == "working"
    got = agent_view(diary(agent(last=900, ended=ago(-3600))), NOW)
    assert got == AgentView(state="not_known", last_wrote=NOW - timedelta(seconds=900))


@pytest.mark.parametrize("problems", ["missing", None, "", 0, {}])
def test_a_diary_without_a_problems_list_is_not_known(problems):
    value = {"agents": []}
    if problems != "missing":
        value["problems"] = problems
    assert agent_view(Sourced(value=value, good_at=NOW), NOW).state == "not_known"


def test_an_hour_only_offset_is_never_local_time(monkeypatch):
    monkeypatch.setenv("TZ", "XXX-02")
    time.tzset()
    assert parse_at("2026-12-31T12:00+00") in (NOW, None)
    assert parse_clock("last check: 2026-12-31T12:00+00", NOW) in (NOW, None)


def test_clock_keeps_seconds():
    got = parse_clock("last check: 2026-12-31 03:59:59", NOW)
    assert got == datetime(2026, 12, 31, 3, 59, 59, tzinfo=timezone.utc)


@pytest.mark.parametrize("raw,note", [(None, ""), (7, ""), ("busy", None), ("waiting", 3)])
def test_lead_state_of_wrong_types_is_not_known(raw, note):
    assert lead_state(raw, note, 0.0, False) == "not_known"


@pytest.mark.parametrize("value", ["exit 0", 0, {"code": 0}, (True, 0, "", "", 0.1)])
def test_a_find_answer_that_is_not_a_run_is_not_known(value):
    got = manager_view(Sourced(value=value, good_at=NOW), checked(60), NOW)
    assert got == ManagerView(state="not_known")


def test_a_naive_good_at_is_not_known():
    naive = NOW.replace(tzinfo=None)
    source = Sourced(value=diary().value, good_at=naive)
    assert agent_view(source, NOW).state == "not_known"
    source = Sourced(value=find(0).value, good_at=naive)
    assert manager_view(source, checked(60), NOW).state == "not_known"


def test_watching_ends_at_an_hour():
    now = NOW + timedelta(seconds=59)
    source = Sourced(value=find(0).value, good_at=now)
    assert manager_view(source, "last check: 2026-12-31 11:01", now).state == "watching"
    now = NOW + timedelta(seconds=1)
    source = Sourced(value=find(0).value, good_at=now)
    assert manager_view(source, "last check: 2026-12-31 11:00", now).state == "quiet"


def test_an_old_exit_7_is_not_known_rather_than_stopped():
    assert manager_view(find(7, age=31), checked(60), NOW).state == "not_known"


def test_clock_month_day_takes_the_local_year(monkeypatch):
    monkeypatch.setenv("TZ", "XXX-14")
    time.tzset()
    got = parse_clock("last check: 01-01 01:00", NOW)
    assert got == datetime(2026, 12, 31, 11, 0, tzinfo=timezone.utc)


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


@pytest.mark.parametrize("state", ["MERGED", "CLOSED"])
def test_report_says_ready_but_the_host_says_it_is_over(state):
    hosts = {(APP, 7): sourced(host(state), age=9000)}
    assert needs(work(KEY), records={KEY: record(report())}, hosts=hosts) == []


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


def test_review_in_one_work_and_merge_yes_in_another_is_one_item_under_the_yes():
    records = {KEY: record(report()), OTHER: record(merge_question())}
    got = one_need(work(KEY), work(OTHER, state="idle"), records=records, hosts=open_host())
    assert (got.kind, got.work_key, got.blocks) == ("review", OTHER, True)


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
    assert [(n.kind, n.work_key) for n in got] == [("review", OTHER), ("prompt", KEY)]


def test_waiting_lead_with_a_note_gives_a_prompt_that_is_not_confirmed():
    got = one_need(work(KEY, state="waiting", note="another session has its name"))
    assert got.kind == "prompt" and not got.confirmed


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
    assert needs(gone, diaries={KEY: diary(agent(last=10))}) == []


@pytest.mark.parametrize("state", ["decided", "fact"])
def test_decided_and_fact_lines_are_never_items(state):
    assert needs(work(KEY, lines=[line("Which port?", state=state)])) == []


def test_held_card_is_not_an_item():
    assert needs(work(KEY), records={KEY: record(entry(), item("card-held"))}) == []


def test_stored_question_that_also_shows_as_a_line_is_one_item():
    lines = [line(f"Answer {KEY} 2 about the port")]
    got = one_need(work(KEY, lines=lines), records={KEY: record(question(2))})
    assert got.kind == "choice"


def test_line_naming_a_done_or_replaced_question_is_not_an_item():
    held = record(question(2), question(3, ref="0001"), item("settled", ref="0002"))
    lines = [line(f"{KEY} 2 stands", id="a-1"), line(f"and {KEY} 3", id="a-2")]
    assert needs(work(KEY, lines=lines), records={KEY: held}) == []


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

    monkeypatch.setattr(factory_join, "steps", broken)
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
