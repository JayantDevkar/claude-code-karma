"""Who counts as alive: a session that cannot be shown to be is "not known"."""

import time
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from services import factory_join
from services.factory_cli import Ran
from services.factory_join import agent_view, lead_state, manager_view, parse_at, parse_clock
from services.factory_models import AgentView, ManagerView, Sourced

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
