"""Who counts as alive: a session that cannot be shown to be is "not known"."""

import time
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from services import factory_join
from services.factory_cli import Ran
from services.factory_join import (
    agent_view,
    lead_state,
    manager_view,
    parse_at,
    parse_clock,
    rows_for,
    short_name,
    stage_for,
)
from services.factory_models import (
    AgentView,
    Inputs,
    ManagerView,
    Need,
    NextView,
    Reading,
    Sourced,
    StageView,
)
from services.factory_needs import work_facts
from tests.api.factory_fixtures import SESSION_ID, board, host, item, items, sourced, work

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
        {PULL: answered("MERGED", False, age=241)},
        {PULL: answered("CLOSED", age=241)},
        {PULL: sourced({"state": "OPEN"})},
    ],
    ids=["absent", "failed", "old open", "old merged", "old closed", "no draft flag"],
)
def test_a_pull_request_the_host_did_not_answer_for_stops_at_draft(hosts):
    assert stage_of(entry(), approved(), pr(), hosts=hosts) == (4, True, "not_read")


def test_a_host_answer_of_240_seconds_is_still_used():
    hosts = {PULL: answered(draft=False, age=240)}
    assert stage_of(entry(), approved(), pr(), hosts=hosts) == (5, True, "none")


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


def test_an_ended_lead_with_no_need_needs_a_lead():
    stage = StageView(step=3, known=True, note="stopped", prs=0, entry_newer=False)
    got = factory_join._next("ended", stage, None)
    assert got == NextView(text="needs a lead", need_id=None, inferred=False)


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
