"""GET /factory/view: what is refreshed when, what is served meanwhile, and how old it says it is."""

# A fixture imported by name is shadowed by each test argument
# ruff: noqa: F401, F811
import asyncio
import json
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest

from services import factory_cli, factory_sources
from services.factory_live import BOARD_MAX_AGE
from services.factory_models import FactoryView
from services.factory_sources import Source, SourceFailed, current_view, kick, kick_all, source
from tests.api.factory_fixtures import (
    BOARD,
    FIND,
    NOW,
    Gate,
    board,
    board_ran,
    clock,
    entry,
    factory_client,
    factory_home,
    fake_run,
    item,
    make_record,
    pr,
    ran,
    settle,
    until,
    work,
)

KEY = "ZQX-104"


@pytest.fixture(autouse=True)
def _no_real_command(monkeypatch):
    ran_for_real = []

    def refuse(cmd, *args, **kwargs):
        ran_for_real.append(cmd)
        raise AssertionError(f"started a real command: {cmd}")

    monkeypatch.setattr(factory_cli.subprocess, "Popen", refuse)
    yield
    assert ran_for_real == []


def ask(client) -> dict:
    answer = client.get("/factory/view")
    assert answer.status_code == 200
    return answer.json()


def settled(client) -> dict:
    ask(client)
    settle()
    return ask(client)


def unread(body: dict, name: str) -> list[str]:
    return [one["why"] for one in body["not_read"] if one["source"] == name]


def read_at(body: dict, name: str) -> datetime:
    return datetime.fromisoformat(body["sources"][name].replace("Z", "+00:00"))


def test_view_from_a_board_and_two_records(factory_client, fake_run, factory_home):
    make_record(factory_home, KEY, [entry()])
    make_record(factory_home, "ZQX-105", [entry(), pr()])
    fake_run.answers[BOARD] = board_ran(work(KEY), work("ZQX-105", title="Harbour lamps"))
    body = settled(factory_client)
    assert body["installed"] is True and body["works"] == 2 and body["reading"] == []
    assert {row["work_key"]: row["record"] for row in body["rows"]} == {
        KEY: "read",
        "ZQX-105": "read",
    }
    assert {(need["work_key"], need["kind"]) for need in body["needs"]} == {
        (KEY, "card"),
        ("ZQX-105", "card"),
        ("ZQX-105", "review"),
    }
    assert unread(body, "board") == [] and unread(body, "record") == []
    assert set(body["sources"]) == {"board", "manager"}


def test_the_answer_is_not_stored_by_a_browser(factory_client):
    assert factory_client.get("/factory/view").headers["cache-control"] == "no-store"


def test_a_board_key_in_lower_case_still_finds_its_record(factory_client, fake_run, factory_home):
    make_record(factory_home, KEY, [entry()])
    fake_run.answers[BOARD] = board_ran(work(KEY.lower()))
    assert [row["record"] for row in settled(factory_client)["rows"]] == ["read"]


def _two_at_once(client, gate: Gate) -> list[dict]:
    with ThreadPoolExecutor(2) as pool:
        asked = [pool.submit(ask, client) for _ in range(2)]
        assert gate.reached.wait(5)
        time.sleep(0.05)
        assert not any(one.done() for one in asked)
        gate.opened.set()
        return [one.result(5) for one in asked]


def test_two_requests_at_once_start_one_board_command(factory_client, fake_run):
    gate = fake_run.hold(BOARD, board_ran(work(KEY)))
    _two_at_once(factory_client, gate)
    settle()
    assert fake_run.calls.count(BOARD) == 1 and fake_run.calls.count(FIND) == 1


def test_second_first_request_waits_on_the_same_run(factory_client, fake_run):
    gate = fake_run.hold(BOARD, board_ran(work(KEY)))
    bodies = _two_at_once(factory_client, gate)
    assert [(body["works"], body["reading"]) for body in bodies] == [(1, []), (1, [])]


def test_first_request_waits_at_most_five_seconds_then_says_reading(
    factory_client, fake_run, monkeypatch
):
    assert factory_sources.FIRST_BOARD_WAIT == 5.0
    monkeypatch.setattr(factory_sources, "FIRST_BOARD_WAIT", 0.2)
    gate = fake_run.hold(BOARD, board_ran(work(KEY)))
    started = time.monotonic()
    body = ask(factory_client)
    assert 0.2 <= time.monotonic() - started < 2
    assert body["reading"] == ["board"] and body["works"] is None and body["installed"] is True
    gate.opened.set()
    settle()
    body = ask(factory_client)
    assert body["reading"] == [] and body["works"] == 1
    assert fake_run.calls.count(BOARD) == 1


def test_a_first_board_that_fails_is_not_still_being_read(factory_client, fake_run):
    fake_run.answers[BOARD] = ran(code=1)
    body = settled(factory_client)
    assert body["reading"] == [] and body["works"] is None
    assert unread(body, "board") == ["exited 1"]
    assert "board" not in body["sources"]


def test_a_failed_refresh_keeps_the_last_board_and_names_it_once_it_is_old(
    factory_client, fake_run, clock
):
    fake_run.answers[BOARD] = board_ran(work(KEY))
    assert unread(settled(factory_client), "board") == []
    fake_run.answers[BOARD] = ran(code=1)
    clock.tick(20)
    body = settled(factory_client)
    assert body["works"] == 1 and unread(body, "board") == []
    clock.tick(20)
    body = settled(factory_client)
    assert body["works"] == 1 and body["resting"]["works"] + len(body["rows"]) == 1
    assert unread(body, "board") == ["last read 40 s ago"]
    assert read_at(body, "board") == NOW
    assert fake_run.calls.count(BOARD) == 3


def test_a_refresh_under_way_does_not_hold_the_request(factory_client, fake_run, clock):
    fake_run.answers[BOARD] = board_ran(work(KEY))
    settled(factory_client)
    gate = fake_run.hold(BOARD, board_ran())
    clock.tick(11)
    started = time.monotonic()
    bodies = [ask(factory_client) for _ in range(3)]
    assert time.monotonic() - started < 1
    assert gate.reached.wait(5)
    assert [(body["works"], body["reading"]) for body in bodies] == [(1, [])] * 3
    assert {read_at(body, "board") for body in bodies} == {NOW}
    gate.opened.set()
    settle()
    body = ask(factory_client)
    assert body["works"] == 0 and read_at(body, "board") == NOW + timedelta(seconds=11)
    assert fake_run.calls.count(BOARD) == 2


def test_an_answer_from_before_a_sleep_is_old(factory_client, fake_run, clock):
    fake_run.answers[BOARD] = board_ran(work(KEY))
    assert settled(factory_client)["manager"]["state"] == "quiet"
    fake_run.hold(BOARD, board_ran())
    fake_run.hold(FIND, ran())
    clock.tick(3 * 3600)
    body = ask(factory_client)
    assert unread(body, "board") == ["last read 10800 s ago"]
    assert body["manager"]["state"] == "not_known" and unread(body, "manager")


def test_board_exit_zero_with_problems_is_listed(factory_client, fake_run):
    fake_run.answers[BOARD] = board_ran(work(KEY), problems=["the sessions could not be listed"])
    body = settled(factory_client)
    assert body["works"] == 1
    assert unread(body, "board") == ["the sessions could not be listed"]


@pytest.mark.parametrize(
    "answer, why",
    [
        (ran("[]"), "did not print a JSON object"),
        (ran("not json"), "did not print a JSON object"),
        (ran("[" * 200_000), "did not print a JSON object"),
        (ran('{"works": []}', code=2), "exited 2"),
        (ran(code=-9, why="took over 30 s"), "took over 30 s"),
    ],
)
def test_a_board_answer_that_cannot_be_used_is_a_failure(factory_client, fake_run, answer, why):
    fake_run.answers[BOARD] = answer
    body = settled(factory_client)
    assert body["works"] is None and unread(body, "board") == [why]


def test_a_board_in_another_format_opens_no_record(factory_client, fake_run, monkeypatch):
    asked = []
    monkeypatch.setattr(factory_sources.factory_record, "cached_record", asked.append)
    fake_run.answers[BOARD] = ran(json.dumps({**board(work(KEY)), "v": 2}))
    body = settled(factory_client)
    assert body["works"] is None and body["rows"] == [] and asked == []
    assert unread(body, "board") == ["the board's format is not one this page knows"]


def test_manager_find_exit_7_is_stopped_and_exit_3_runs(factory_client, fake_run, clock):
    fake_run.answers[FIND] = ran("zqx-manager\n", code=7)
    body = settled(factory_client)
    assert body["manager"]["state"] == "stopped" and unread(body, "manager") == []
    fake_run.answers[FIND] = ran("zqx-manager\n", code=3)
    factory_sources.MANAGER_NOTES.write_text("last check: 2026-12-31T11:50Z\n")
    clock.tick(11)
    body = settled(factory_client)
    assert body["manager"]["state"] == "watching" and body["manager"]["name"] == "zqx-manager"


@pytest.mark.parametrize(
    "answer",
    [
        ran(code=1),
        ran(code=-1, why="not installed"),
        ran(code=-1, why="could not run"),
        ran(code=0, why="took over 10 s"),
    ],
)
def test_a_manager_that_could_not_be_asked_is_not_known(factory_client, fake_run, answer):
    fake_run.answers[FIND] = answer
    body = settled(factory_client)
    assert body["manager"]["state"] == "not_known" and unread(body, "manager") == [answer.why]
    assert "manager" not in body["sources"]


def test_the_managers_notes_are_cut_and_never_raise(factory_client, monkeypatch, tmp_path):
    assert factory_sources._manager_notes() is None
    monkeypatch.setattr(factory_sources, "MANAGER_NOTES", tmp_path)
    assert factory_sources._manager_notes() is None
    notes = tmp_path / "notes.md"
    notes.write_bytes(b"\xff" + b"a" * 300_000)
    monkeypatch.setattr(factory_sources, "MANAGER_NOTES", notes)
    text = factory_sources._manager_notes()
    assert text.startswith("\ufffda") and len(text) == 200_000


def test_factory_not_installed(factory_client, fake_run, monkeypatch):
    monkeypatch.setattr(factory_cli, "find_bin", lambda name: None)
    body = ask(factory_client)
    assert body["installed"] is False and body["works"] is None
    assert body["needs"] == [] and body["reading"] == []
    assert fake_run.calls == []


def test_no_open_work(factory_client):
    body = settled(factory_client)
    assert body["installed"] is True and body["works"] == 0 and body["reading"] == []
    assert body["needs"] == [] and body["not_read"] == []


def test_only_board_and_manager_are_run_in_this_task(factory_client, fake_run, factory_home):
    make_record(factory_home, KEY, [entry(), pr()])
    fake_run.answers[BOARD] = board_ran(work(KEY))
    settled(factory_client)
    assert set(fake_run.calls) == {BOARD, FIND}
    assert fake_run.limits == {BOARD: 30, FIND: 10}


def test_a_bad_work_key_from_the_board_is_not_read_and_reaches_no_path(
    factory_client, fake_run, monkeypatch
):
    opened = []
    monkeypatch.setattr(factory_sources.factory_record, "stamp", opened.append)
    fake_run.answers[BOARD] = board_ran(work("../../ZQX-104"))
    body = settled(factory_client)
    assert [row["record"] for row in body["rows"]] == ["not_read"]
    assert unread(body, "record") and opened == []
    assert set(fake_run.calls) == {BOARD, FIND}


def test_a_record_reader_that_breaks_spares_the_other_works(factory_client, fake_run, monkeypatch):
    real = factory_sources.factory_record.cached_record

    def breaks(key):
        if key == KEY:
            raise RuntimeError("no home")
        return real(key)

    monkeypatch.setattr(factory_sources.factory_record, "cached_record", breaks)
    fake_run.answers[BOARD] = board_ran(work(KEY), work("ZQX-105"))
    body = settled(factory_client)
    assert {row["work_key"]: row["record"] for row in body["rows"]} == {
        KEY: "not_read",
        "ZQX-105": "none",
    }


def test_a_source_nobody_wants_is_dropped(factory_client):
    gate = Gate(ran())
    gone = source("agents", KEY, 20, lambda: {})
    busy = source("agents", "ZQX-105", 20, gate)
    kick(gone).result(5)
    kick(busy)
    assert gate.reached.wait(5)
    ask(factory_client)
    assert set(factory_sources._sources) == {("board", ""), ("manager", ""), ("agents", "ZQX-105")}
    gate.opened.set()
    settle()
    ask(factory_client)
    assert set(factory_sources._sources) == {("board", ""), ("manager", "")}


def test_slow_extra_sources_do_not_delay_the_board(factory_client, fake_run):
    gate = Gate(ran())
    fake_run.gates.append(gate)
    for _ in range(11):
        factory_sources.extra.submit(gate)
    assert gate.reached.wait(5)
    started = time.monotonic()
    body = ask(factory_client)
    assert time.monotonic() - started < 1
    assert body["works"] == 0 and body["reading"] == []


def test_a_slow_manager_does_not_delay_the_board(factory_client, fake_run):
    fake_run.hold(FIND, ran())
    started = time.monotonic()
    body = ask(factory_client)
    assert time.monotonic() - started < 1
    assert body["works"] == 0 and body["manager"]["state"] == "not_known"


def test_the_view_is_dated_after_everything_in_it(factory_client, fake_run, clock):
    def slow():
        clock.tick(8)
        return board_ran()

    fake_run.answers[BOARD] = slow
    body = ask(factory_client)
    assert unread(body, "board") == []
    dated = datetime.fromisoformat(body["read_at"].replace("Z", "+00:00"))
    assert dated == NOW + timedelta(seconds=8) and read_at(body, "board") == NOW


def test_the_callers_time_is_used(factory_client):
    at = datetime.now(timezone.utc) + timedelta(seconds=40)
    current_view(at)
    settle()
    view = current_view(at)
    assert view.read_at == at
    assert [one.source for one in view.not_read] == ["board", "manager"]


def test_nothing_that_breaks_reaches_the_route(factory_client, monkeypatch):
    def broken(name):
        raise RuntimeError("no home")

    monkeypatch.setattr(factory_cli, "find_bin", broken)
    body = ask(factory_client)
    assert body["works"] is None and body["installed"] is True
    assert unread(body, "board") == ["the sources could not be asked: RuntimeError"]


def _source(fetch, ttl=10.0) -> Source:
    return Source("agents", KEY, ttl, fetch)


def _raises(error):
    def fetch():
        raise error

    return fetch


def test_a_success_is_dated_by_the_wall_clock():
    src = _source(lambda: 5)
    assert src.read().good_at is None and not src.first_done.is_set()
    before = datetime.now(timezone.utc)
    src.refresh()
    said = src.read()
    assert said.value == 5 and said.why == "" and src.first_done.is_set()
    assert before <= said.good_at <= datetime.now(timezone.utc)
    assert said.good_at.utcoffset() == timedelta(0)


def test_a_failure_keeps_the_value_and_its_time_until_the_next_success(clock):
    answers = [lambda: 1, _raises(SourceFailed("exited 1")), _raises(KeyError("x")), lambda: 2]
    src = _source(lambda: answers.pop(0)())
    src.refresh()
    clock.tick(20)
    src.refresh()
    assert src.read() == src.read().model_copy(update={"value": 1, "good_at": NOW})
    assert src.read().why == "exited 1"
    src.refresh()
    assert src.read().value == 1 and src.read().why == "could not be read: KeyError"
    src.refresh()
    assert src.read().value == 2 and src.read().why == ""
    assert src.read().good_at == NOW + timedelta(seconds=20)


def test_a_source_that_fails_for_ever_is_tried_at_its_interval(factory_client, fake_run, clock):
    fake_run.answers[BOARD] = ran(code=1)
    for _ in range(5):
        settled(factory_client)
    assert fake_run.calls.count(BOARD) == 1
    for _ in range(3):
        clock.tick(11)
        settled(factory_client)
    assert fake_run.calls.count(BOARD) == 4


@pytest.mark.parametrize("took, waits", [(1.0, 10.0), (8.0, 16.0)])
def test_due_after_the_longer_of_the_ttl_and_two_runs(clock, monkeypatch, took, waits):
    times = iter([0.0, took])
    monkeypatch.setattr(factory_sources, "monotonic", lambda: next(times))
    src = _source(lambda: 1)
    assert src.due()
    src.refresh()
    clock.tick(waits)
    assert not src.due()
    clock.tick(0.1)
    assert src.due()


# At 10 s a run, waiting for three runs would show a board of 40 s
@pytest.mark.parametrize("took", [6.5, 10.0])
def test_one_tab_is_never_served_an_old_board_by_a_slow_run(clock, monkeypatch, took):
    monkeypatch.setattr(factory_sources, "monotonic", lambda: (clock.now - NOW).total_seconds())
    src = _source(lambda: clock.tick(took), ttl=factory_sources.BOARD_TTL)
    ends, shown, ages = NOW, src.read(), []
    for poll in range(30):
        clock.now = asked = NOW + timedelta(seconds=10 * poll)
        # A run under way is served only once it ended
        if asked >= ends:
            shown = src.read()
            if src.due():
                src.refresh()
                ends = clock.now
        if shown.good_at:
            ages.append((asked - shown.good_at).total_seconds())
    assert len(ages) >= 28 and max(ages) <= BOARD_MAX_AGE


@pytest.mark.parametrize("apart, runs", [(10, 2), (5, 1)])
def test_one_tab_gets_a_new_run_at_every_poll(factory_client, fake_run, clock, apart, runs):
    ask(factory_client)
    settle()
    clock.tick(apart)
    ask(factory_client)
    settle()
    assert fake_run.calls.count(BOARD) == runs and fake_run.calls.count(FIND) == runs


def test_a_success_is_dated_from_the_start_of_its_run(clock):
    src = _source(lambda: clock.tick(2))
    src.refresh()
    assert clock.now == NOW + timedelta(seconds=2)
    assert src.read().good_at == NOW


def test_a_run_that_spans_a_sleep_is_old(factory_client, fake_run, clock):
    def slept():
        clock.tick(3 * 3600)
        return board_ran(work(KEY))

    fake_run.answers[BOARD] = slept
    body = ask(factory_client)
    assert body["works"] == 1 and unread(body, "board") == ["last read 10800 s ago"]


def test_a_clock_set_back_makes_a_source_due(clock):
    src = _source(lambda: 1)
    src.refresh()
    assert not src.due()
    clock.tick(-1)
    assert src.due()


def test_one_refresh_runs_at_a_time(factory_client):
    gate = Gate(ran())
    calls = []

    def fetch():
        calls.append(1)
        return gate()

    src = _source(fetch, ttl=0)
    running = kick(src)
    assert gate.reached.wait(5)
    assert kick(src) is running and src.running()
    src.refresh()
    assert len(calls) == 1
    gate.opened.set()
    running.result(5)
    assert not src.running()


@pytest.mark.parametrize("error", [SystemExit(1), KeyboardInterrupt()])
def test_a_source_is_usable_after_a_run_that_was_stopped(factory_client, clock, error):
    answers = [lambda: 1, _raises(error), lambda: 2]
    src = _source(lambda: answers.pop(0)())
    kick(src).result(5)
    src.first_done.clear()
    clock.tick(11)
    with pytest.raises(type(error)):
        kick(src).result(5)
    assert src.first_done.is_set() and not src.running()
    assert (src.read().value, src.read().good_at) == (1, NOW)
    assert src.read().why == f"could not be read: {type(error).__name__}"
    clock.tick(11)
    kick(src).result(5)
    assert (src.read().value, src.read().why) == (2, "")


def test_no_text_of_a_record_reaches_the_view(factory_client, fake_run, factory_home):
    secret = item("report", stage="pull request", pull={"repo": "SECRET", "why": "SECRET"})
    make_record(factory_home, KEY, [entry(), secret])
    path = make_record(factory_home, "ZQX-105", [entry()])
    with closing(sqlite3.connect(path)) as con, con:
        con.execute("UPDATE item SET line = CAST(X'534543524554FF' AS TEXT)")
    fake_run.answers[BOARD] = board_ran(work(KEY), work("ZQX-105"))
    body = settled(factory_client)
    assert unread(body, "record") == [
        "a report of stage pull request names no readable pull request",
        "the record could not be decoded",
    ]
    assert "SECRET" not in json.dumps(body)


def test_a_source_that_is_not_due_is_not_run(factory_client):
    src = _source(lambda: 1)
    kick(src).result(5)
    assert kick(src) is None


def test_a_source_never_tried_goes_first(factory_client, clock):
    order = []
    old = Source("agents", KEY, 10, lambda: order.append("old"))
    new = Source("agents", "ZQX-105", 10, lambda: order.append("new"))
    old.refresh()
    clock.tick(11)
    order.clear()
    one, other = Gate(ran()), Gate(ran())
    for gate in (one, other):
        factory_sources.extra.submit(gate)
        assert gate.reached.wait(5)
    kick_all([old, new])
    one.opened.set()
    until(lambda: len(order) == 2)
    other.opened.set()
    assert order == ["new", "old"]


def test_one_source_for_each_name_and_key(factory_client):
    first = source("agents", KEY, 20, lambda: 1)
    assert source("agents", KEY, 20, lambda: 2) is first
    assert source("agents", "ZQX-105", 20, lambda: 2) is not first


def test_after_shutdown_the_last_answer_is_served(factory_client, fake_run, clock, monkeypatch):
    killed = []
    fake_run.answers[BOARD] = board_ran(work(KEY))
    settled(factory_client)
    monkeypatch.setattr(factory_cli, "kill_children", lambda: killed.append(1))
    factory_sources.shutdown()
    assert killed == [1]
    clock.tick(40)
    body = ask(factory_client)
    assert body["works"] == 1 and unread(body, "board") == ["last read 40 s ago"]
    assert fake_run.calls.count(BOARD) == 1


def test_after_shutdown_a_board_never_read_is_not_waited_for(factory_client, fake_run):
    factory_sources.shutdown()
    started = time.monotonic()
    body = ask(factory_client)
    assert time.monotonic() - started < 1
    assert body["works"] is None and body["reading"] == ["board"] and fake_run.calls == []


def test_reset_forgets_everything_and_works_after_a_shutdown(factory_client, fake_run):
    settled(factory_client)
    factory_sources.shutdown()
    factory_sources.reset()
    assert factory_sources._sources == {}
    assert settled(factory_client)["works"] == 0
    assert fake_run.calls.count(BOARD) == 2


def test_reset_leaves_no_thread(factory_client):
    settled(factory_client)
    names = ("factory-core", "factory-extra")
    assert any(t.name.startswith(names) for t in threading.enumerate())
    factory_sources.reset()
    assert not any(t.name.startswith(names) for t in threading.enumerate())


def test_the_app_serves_the_view_and_shuts_the_sources_down(monkeypatch):
    import main

    calls = []
    monkeypatch.setattr(main.settings, "use_sqlite", False)
    monkeypatch.setattr(main.settings, "reconciler_enabled", False)
    monkeypatch.setattr(main, "shutdown_executor", lambda: None)
    monkeypatch.setattr(factory_sources, "shutdown", lambda: calls.append(1))
    assert "/factory/view" in main.app.openapi()["paths"]

    async def live():
        async with main.lifespan(main.app):
            assert calls == []

    asyncio.run(live())
    assert calls == [1]


def test_the_route_serves_the_view_model(factory_client):
    assert FactoryView.model_validate(settled(factory_client)).works == 0
