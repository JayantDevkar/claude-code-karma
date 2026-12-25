"""Tests for the read-only Works view (routers/works.py)."""

import json
import os
import sqlite3
import subprocess
import threading
import time
from pathlib import Path

import pytest

import models.live_session as live_session
from config import settings
from routers import works
from services import session_folder, session_roots

FIXTURE = Path(__file__).parent.parent / "fixtures" / "works_command_center.json"
OLDER = Path(__file__).parent.parent / "fixtures" / "works_older.json"
KEPT = Path(__file__).parent.parent / "fixtures" / "works_kept.json"
SERVED = Path(__file__).parent.parent / "fixtures" / "works_kept_served.json"
LEAD = "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"
PEER = "11111111-2222-3333-4444-555555555555"

RECORD = {
    "v": 1,
    "key": "ENG-101",
    "title": "Billing export",
    "url": "https://linear.app/x/issue/ENG-101",
    "lead": "billing-lead",
    "lead_session": LEAD,
    "opened": "2026-12-06",
    "closed": "",
    "tickets": [
        {"key": "ENG-102", "repo": "api", "title": "Export endpoint", "status": "In Progress"}
    ],
}


@pytest.fixture(autouse=True)
def _fresh_cache(tmp_path, monkeypatch):
    # build_works looks up a stopped lead's folder: the projects and live-sessions folders are temp
    (tmp_path / "claude" / "projects").mkdir(parents=True)
    (tmp_path / "live-sessions").mkdir()
    monkeypatch.setattr(settings, "claude_base", tmp_path / "claude")
    monkeypatch.setattr(settings, "extra_roots", [])
    monkeypatch.setattr(live_session, "get_live_sessions_dir", lambda: tmp_path / "live-sessions")
    session_roots.clear_cache()
    session_folder.forget_folders()
    works._cache.clear()
    monkeypatch.setattr(works, "local_agent_bin", lambda: "/usr/bin/local-agent")
    yield
    works._cache.clear()
    session_folder.forget_folders()
    session_roots.clear_cache()


def write_record(record: dict) -> None:
    folder = settings.claude_base / "local-agents.d" / "works"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{record['key']}.json").write_text(json.dumps(record))


def runner(stdout: str = "", returncode: int = 0, stderr: str = "", calls: list | None = None):
    def run(cmd):
        if calls is not None:
            calls.append(cmd)
        return subprocess.CompletedProcess(cmd, returncode, stdout=stdout, stderr=stderr)

    return run


def fixture_work(**changes) -> dict:
    """The fixture's one Work, with top-level overrides; `...` deletes the key."""
    work = json.loads(FIXTURE.read_text())[0]
    for key, value in changes.items():
        if value is ...:
            del work[key]
        else:
            work[key] = value
    return work


def built(raw: dict) -> works.Work:
    return works.build_works([raw])[0]


def step(work: works.Work, step_id: str):
    return next(s for s in work.steps if s.id == step_id)


def test_reads_the_records_when_local_agent_cannot_print_json():
    linked = {**RECORD["tickets"][0], "links": [{"repo": "worker", "branch": "sam/shared-queue"}]}
    write_record({**RECORD, "tickets": [linked]})
    write_record({**RECORD, "key": "ENG-90", "closed": "2026-12-01"})
    old = runner(returncode=2, stderr="local-agent: error: unrecognized arguments: --json")

    open_only = works.load_works(include_closed=False, run=old)
    assert open_only.source == "records"
    assert "JSON" in (open_only.detail or "")
    assert [w.key for w in open_only.works] == ["ENG-101"]
    ticket = open_only.works[0].tickets[0]
    assert ticket.branches == []
    assert [(link.repo, link.branch) for link in ticket.links] == [("worker", "sam/shared-queue")]

    everything = works.load_works(include_closed=True, run=old)
    assert [w.key for w in everything.works] == ["ENG-101", "ENG-90"]


def test_keeps_the_joined_fields_from_local_agent():
    joined = [
        {
            **RECORD,
            "lead_state": "busy",
            "tickets": [
                {
                    **RECORD["tickets"][0],
                    "branches": [
                        {
                            "repo": "api",
                            "name": "sam/eng-102-export",
                            "where": "~/wt (clean)",
                            "pr": "PR #14 open",
                            "linked": False,
                        },
                        {
                            "repo": "worker",
                            "name": "sam/shared-queue",
                            "where": "~/worker (clean)",
                            "pr": "",
                            "linked": True,
                        },
                        {
                            "repo": "worker",
                            "name": "sam/old-cron",
                            "where": "no such branch in worker",
                            "pr": "",
                            "linked": True,
                        },
                    ],
                    "links": [
                        {"repo": "worker", "branch": "sam/shared-queue"},
                        {"repo": "worker", "branch": "sam/old-cron"},
                    ],
                }
            ],
            "peers": [
                {
                    "repo": "api",
                    "name": "api-peer",
                    "bg_id": "b1",
                    "session_id": PEER,
                    "state": "blocked",
                    "needs": "ENG-104 merged",
                    "asked": "[TASK] Add the export button",
                    "asked_by": "billing-lead",
                    "asked_at": "2026-12-06T12:00:00Z",
                    "replied": "",
                    "replied_at": "",
                }
            ],
        }
    ]
    calls: list = []
    res = works.load_works(include_closed=True, run=runner(json.dumps(joined), calls=calls))
    assert calls[0][-3:] == ["work", "--json", "--all"]
    assert res.source == "local-agent"
    work = res.works[0]
    assert work.lead_state == "busy"
    named, linked, missing = work.tickets[0].branches
    assert named.pr == "PR #14 open" and not named.linked
    assert (linked.repo, linked.linked) == ("worker", True)
    assert missing.where == "no such branch in worker"
    assert [link.branch for link in work.tickets[0].links] == ["sam/shared-queue", "sam/old-cron"]
    assert work.peers[0].needs == "ENG-104 merged"
    assert (work.peers[0].asked_by, work.peers[0].replied) == ("billing-lead", "")


def test_a_peer_without_an_exchange_from_an_older_local_agent():
    older = [{**RECORD, "peers": [{"repo": "api", "name": "api-peer", "state": "idle"}]}]
    peer = works.load_works(include_closed=False, run=runner(json.dumps(older))).works[0].peers[0]
    assert (peer.asked, peer.asked_by, peer.asked_at, peer.replied, peer.replied_at) == ("",) * 5


def test_caches_the_slow_command_until_refresh():
    calls: list = []
    run = runner("[]", calls=calls)
    works.load_works(include_closed=False, run=run)
    works.load_works(include_closed=False, run=run)
    assert len(calls) == 1
    works.load_works(include_closed=False, refresh=True, run=run)
    assert len(calls) == 2


def test_links_sessions_by_uuid_and_known_tickets(monkeypatch):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.executescript(
        """
        CREATE TABLE sessions (uuid TEXT, project_encoded_name TEXT, session_titles TEXT,
                               session_name TEXT, initial_prompt TEXT);
        CREATE TABLE tickets (provider TEXT, external_key TEXT);
        """
    )
    conn.execute(
        "INSERT INTO sessions VALUES (?, ?, ?, ?, ?)",
        (LEAD, "-Users-me-api", None, "renamed-lead", "export: work #101"),
    )
    conn.execute("INSERT INTO tickets VALUES ('linear', 'ENG-102')")

    class Shared:
        """Hands out the one in-memory connection; closing it is a no-op."""

        def __getattr__(self, name):
            return getattr(conn, name)

        def close(self):
            pass

    import db.connection

    monkeypatch.setattr(db.connection, "create_read_connection", lambda: Shared())
    res = works.load_works(include_closed=False, run=runner(json.dumps([RECORD])))
    work = res.works[0]
    assert work.lead_session_ref is not None
    assert work.lead_session_ref.project_encoded_name == "-Users-me-api"
    assert work.lead_session_ref.title == "renamed-lead"
    assert work.tickets[0].karma_ticket.provider == "linear"


def test_endpoint_takes_all_as_the_query_name(monkeypatch):
    from fastapi.testclient import TestClient

    from main import app

    seen: list = []
    monkeypatch.setattr(works, "_run", runner("[]", calls=seen))
    client = TestClient(app)
    assert client.get("/works?all=true").status_code == 200
    assert seen and seen[0][-1] == "--all"


def test_recorded_fields_pass_through():
    w = built(fixture_work())
    assert w.brief.before.startswith("An export of a large account")
    assert [p.repo for p in w.parts] == ["collector", "scheduler", "infra", "exporter"]
    assert w.parts[0].feeds[0].label == "row files"
    assert [t.id for t in w.tasks] == ["t1", "t2"]
    assert w.tasks[0].tests == "pytest -q -> 58 passed"
    assert len(w.decisions) == 5
    assert w.decisions[4].replaces == "d1"
    assert (len(w.steps), len(w.dev_log), w.problems) == (10, 2, [])
    assert [r.name for r in w.peers[1].routine] == ["look", "change"]


def test_input_names_are_mapped():
    raw = fixture_work()
    w = built(raw)
    assert w.tasks[0].answered_at == "2026-12-01T09:40:00Z"
    assert step(w, "s4").command == "local-agent work approve ENG-100 s4"
    assert (w.decisions[0].question, w.decisions[0].derived) == (
        "One bucket per environment, or one per account?",
        True,
    )
    raw["peers"][1]["steps"] = raw["peers"][1].pop("routine")
    assert [r.name for r in built(raw).peers[1].routine] == ["look", "change"]


def test_raw_task_text_stays_out_of_the_list():
    w = built(fixture_work())
    assert w.tasks[0].has_text is True
    assert "request" not in w.model_dump()["tasks"][0]


def test_task_text_is_served_on_its_own():
    out = json.dumps([fixture_work()])
    assert works.task_text("ENG-100", "t1", run=runner(out)).request.startswith("[TASK]")
    assert works.task_text("ENG-100", "t9", run=runner(out)) is None


def test_task_text_route(monkeypatch):
    from fastapi.testclient import TestClient

    from main import app

    monkeypatch.setattr(works, "_run", runner(json.dumps([fixture_work()])))
    client = TestClient(app)
    listed = client.get("/works").json()["works"][0]["tasks"][0]
    assert "request" not in listed and "reply" not in listed
    assert client.get("/works/ENG-100/tasks/t1").json()["reply"].startswith("DONE:")
    assert client.get("/works/ENG-100/tasks/t9").status_code == 404


def test_stage_one_task_fields_are_carried():
    t1 = built(fixture_work()).tasks[0]
    assert (t1.tag, t1.session) == ("TASK", "22222222-2222-3333-4444-555555555555")
    assert t1.grounding.startswith("reader.py:40")
    assert (t1.extra[0].label, t1.extra[0].text) == (
        "Dev evidence",
        "Ran a 2 GB account in dev: 41 minutes.",
    )
    assert t1.open == ["Keep the old reader behind a flag, or delete it? That is your call."]


def test_bad_extra_and_open_entries_are_dropped_quietly():
    raw = fixture_work()
    raw["tasks"][0]["extra"] = [
        {"label": "Dev evidence", "text": "ok"},
        "junk",
        {"label": None, "text": 5},
    ]
    raw["tasks"][0]["open"] = ["A real line", None, 7]
    raw["tasks"][1]["extra"] = None
    w = built(raw)
    assert [e.label for e in w.tasks[0].extra] == ["Dev evidence"]
    assert w.tasks[0].open == ["A real line"]
    assert (w.tasks[1].extra, w.tasks[1].open, len(w.tasks), w.problems) == ([], [], 2, [])


def test_peer_doing_and_since_are_carried():
    exporter = built(fixture_work()).peers[1]
    assert (exporter.doing, exporter.since) == ("reading row files", "2026-12-01T12:10:00Z")


def test_peer_task_counts_are_carried():
    peers = built(fixture_work()).peers
    assert [(p.tasks, p.answered) for p in peers] == [(0, 0), (1, 1), (0, 0), (1, 0)]


def test_local_agents_own_problems_are_kept():
    raw = fixture_work(problems=["exporter: could not read its branches"])
    raw["steps"].append("not a step")
    assert built(raw).problems == [
        "exporter: could not read its branches",
        "1 step in the record could not be read",
    ]
    assert built(fixture_work(problems="oops")).problems == []


def test_a_task_session_is_linked_when_karma_knows_it(monkeypatch):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.executescript(
        """
        CREATE TABLE sessions (uuid TEXT, project_encoded_name TEXT, session_titles TEXT,
                               session_name TEXT, initial_prompt TEXT);
        CREATE TABLE tickets (provider TEXT, external_key TEXT);
        """
    )
    answerer = "99999999-2222-3333-4444-555555555555"
    conn.execute(
        "INSERT INTO sessions VALUES (?, ?, ?, ?, ?)",
        (answerer, "-Users-me-exporter", None, "exporter-answer", None),
    )

    class Shared:
        """Hands out the one in-memory connection; closing it is a no-op."""

        def __getattr__(self, name):
            return getattr(conn, name)

        def close(self):
            pass

    import db.connection

    monkeypatch.setattr(db.connection, "create_read_connection", lambda: Shared())
    raw = fixture_work()
    raw["tasks"][0]["session"] = answerer
    w = built(raw)
    assert w.tasks[0].session_ref.uuid == answerer
    assert w.tasks[1].session_ref is None


def test_owner_is_split():
    raw = fixture_work()
    raw["steps"][0]["owner"] = "team:infra"
    raw["steps"][1]["owner"] = "person:"
    w = built(raw)
    assert (step(w, "s10").owner_kind, step(w, "s10").owner_name) == ("person", "Sam")
    assert (step(w, "s4").owner_kind, step(w, "s4").owner_name) == ("user", "")
    assert (step(w, "s1").owner_kind, step(w, "s1").raw_owner) == ("other", "team:infra")
    assert (step(w, "s2").owner_kind, step(w, "s2").owner_name) == ("person", "someone")


def test_ready_comes_from_next():
    w = built(fixture_work())
    assert {s.id for s in w.steps if s.ready} == {"s4", "s6", "s7"}
    assert w.next_known is True


def test_no_next_is_said():
    w = built(fixture_work(next=...))
    assert not any(s.ready for s in w.steps)
    assert w.next_known is False
    assert any("did not say which steps are next" in p for p in w.problems)


def test_unknown_words_become_other():
    raw = fixture_work()
    raw["steps"][3].update(kind="ritual", state="pondering")
    raw["decisions"][0]["kind"] = "hunch"
    w = built(raw)
    s4 = step(w, "s4")
    assert (s4.kind, s4.raw_kind, s4.state, s4.raw_state) == (
        "other",
        "ritual",
        "other",
        "pondering",
    )
    assert (w.decisions[0].kind, w.decisions[0].raw_kind) == ("other", "hunch")


def test_bad_entries_are_skipped():
    raw = fixture_work()
    raw["steps"] += [
        "not a step",
        {"kind": "action", "text": "no id"},
        {"id": "s1", "text": "a second s1"},
    ]
    raw["decisions"].append({"id": "d9", "files": "reader.py", "text": "files is not a list"})
    w = built(raw)
    assert (len(w.steps), len(w.decisions)) == (10, 5)
    assert step(w, "s1").text == "Push the bucket change to dev"
    assert any("2 steps in the record could not be read" in p for p in w.problems)
    assert any("1 step in the record repeats an id" in p for p in w.problems)
    assert any("1 decision in the record could not be read" in p for p in w.problems)


def test_nulls_and_wrong_shapes_do_not_fail():
    raw = fixture_work(brief="", parts={"a": 1}, dev_log=None)
    raw["steps"][0]["evidence"] = None
    raw["peers"][1]["routine"] = [{"name": "look", "count": None}]
    w = built(raw)
    assert (w.brief, w.parts, w.dev_log) == (None, [], [])
    assert step(w, "s1").evidence == ""
    assert w.peers[1].routine[0].count == 0
    assert any("parts" in p for p in w.problems)


def test_nulls_in_peers_and_tickets_do_not_drop_the_work():
    raw = fixture_work()
    raw["peers"][0]["name"] = None
    raw["tickets"][0]["title"] = None
    raw["tickets"][1]["branches"] = None
    w = built(raw)
    assert (w.brief is not None, len(w.steps), len(w.peers), len(w.tickets)) == (True, 10, 4, 5)
    assert (w.peers[0].name, w.tickets[0].title, w.tickets[1].branches) == ("", "", [])
    assert w.problems == []


def test_wrong_shapes_for_peers_and_tickets_are_said():
    w = built(fixture_work(tickets="oops", peers={"a": 1}))
    assert (w.brief is not None, len(w.steps)) == (True, 10)
    assert (w.tickets, w.peers) == ([], [])
    assert any("tickets in the record could not be read" in p for p in w.problems)
    assert any("peers in the record could not be read" in p for p in w.problems)


def test_bad_ticket_and_peer_entries_are_skipped():
    raw = fixture_work()
    raw["tickets"] += ["not a ticket", {"title": "no key"}, {"key": "ENG-106", "branches": ["x"]}]
    raw["peers"] += [None, "not a peer", {"repo": 5}]
    w = built(raw)
    assert (len(w.tickets), len(w.peers)) == (6, 5)
    assert w.tickets[5].branches == []
    assert w.peers[4].repo == ""
    assert any("2 tickets in the record could not be read" in p for p in w.problems)
    assert any("2 peers in the record could not be read" in p for p in w.problems)
    assert "1 field of an agent with no repo could not be read" in w.problems
    assert any("1 branch of ENG-106 in the record could not be read" in p for p in w.problems)


def test_a_peer_with_one_bad_field_is_kept():
    raw = fixture_work()
    raw["peers"][0].update(needs="Which bucket?", tasks=5.0)
    raw["peers"][1].update(answered="one", since=7)
    w = built(raw)
    collector, exporter = w.peers[0], w.peers[1]
    assert (len(w.peers), collector.needs, collector.tasks) == (4, "Which bucket?", 0)
    assert (exporter.answered, exporter.since, exporter.doing) == (0, "", "reading row files")
    assert w.problems == [
        "1 field of the agent for collector could not be read",
        "2 fields of the agent for exporter could not be read",
    ]


def test_hand_written_decisions_are_read_when_the_view_has_none():
    raw = fixture_work(decisions=...)
    raw["decided"] = [
        {
            "id": "d-1a2b3c4d",
            "kind": "rule",
            "who": "lead",
            "at": "2026-12-01T10:00:00Z",
            "repo": "",
            "ticket": "",
            "files": [],
            "text": "Nothing in prod until the dev export matches.",
            "replaces": "",
            "question": "",
            "task": "",
            "session": "",
            "derived": False,
        },
        "not a decision",
    ]
    w = built(raw)
    assert [(d.id, d.kind, d.who, d.derived) for d in w.decisions] == [
        ("d-1a2b3c4d", "rule", "lead", False)
    ]
    assert w.problems == ["1 decision in the record could not be read"]
    joined = fixture_work(decided=[{"id": "d-9", "text": "an older copy"}])
    assert [d.id for d in built(joined).decisions] == ["d1", "d2", "d3", "d4", "d5"]


def test_the_record_files_show_their_hand_written_decisions():
    write_record(
        {**RECORD, "decided": [{"id": "d-5e6f7a8b", "kind": "choice", "text": "Per account"}]}
    )
    old = runner(returncode=2, stderr="local-agent: error: unrecognized arguments: --json")
    work = works.load_works(include_closed=False, run=old).works[0]
    assert [(d.id, d.text) for d in work.decisions] == [("d-5e6f7a8b", "Per account")]


def test_one_bad_work_does_not_hide_the_others():
    both = works.build_works(
        [{"key": "ENG-200", "title": "Broken", "lead_state": 5}, fixture_work()]
    )
    assert sorted(w.key for w in both) == ["ENG-100", "ENG-200"]
    broken = next(w for w in both if w.key == "ENG-200")
    assert broken.title == "Broken"
    assert any("could not be read" in p for p in broken.problems)


def test_an_unreadable_work_keeps_its_dates_lead_and_problems():
    broken = {
        "key": "ENG-200",
        "title": "Broken",
        "lead_state": 5,
        "closed": "2026-12-01",
        "opened": "2026-11-01",
        "url": "https://linear.app/x/issue/ENG-200",
        "lead": "export-lead",
        "problems": ["exporter: could not read its branches", 7],
    }
    both = works.build_works([broken, fixture_work()])
    assert [w.key for w in both] == ["ENG-100", "ENG-200"]
    w = both[1]
    assert (w.closed, w.opened, w.url, w.lead) == (
        "2026-12-01",
        "2026-11-01",
        "https://linear.app/x/issue/ENG-200",
        "export-lead",
    )
    assert w.problems == ["this Work's record could not be read"]
    broken["problems"] = ["exporter: could not read its branches"]
    broken.update(url="javascript:alert(1)", lead=5)
    w = works.build_works([broken])[0]
    assert (w.url, w.lead) == ("", "")
    assert w.problems == [
        "exporter: could not read its branches",
        "this Work's record could not be read",
    ]


def test_url_must_be_http():
    assert built(fixture_work(url="javascript:alert(1)")).url == ""


def test_record_without_new_fields():
    w = built(RECORD)
    assert w.brief is None
    assert (w.parts, w.tasks, w.decisions, w.steps, w.dev_log, w.problems) == (
        [],
        [],
        [],
        [],
        [],
        [],
    )


def test_a_newer_record_refreshes_the_cache():
    calls: list = []
    write_record(RECORD)
    works.load_works(include_closed=False, run=runner("[]", calls=calls))
    write_record({**RECORD, "title": "Billing export, renamed"})
    os.utime(works.works_dir() / "ENG-101.json", (time.time() + 5, time.time() + 5))
    works.load_works(include_closed=False, run=runner("[]", calls=calls))
    assert len(calls) == 2


def test_records_only_sets_read_none():
    # An empty activity would read as "older" in normalize, so only `joined` can keep this "none"
    stray = "11111111-1111-1111-1111-111111111111"
    write_record({**RECORD, "sessions": [stray], "activity": []})
    old = runner(returncode=2, stderr="local-agent: error: unrecognized arguments: --json")
    res = works.load_works(include_closed=False, run=old)
    assert res.source == "records"
    assert (res.works[0].read, res.works[0].sessions) == ("none", [])
    assert works.build_works([{**RECORD, "activity": []}])[0].read == "older"


def test_records_only_serves_no_chain():
    raw = json.loads(KEPT.read_text())[0]
    raw["brief"] = {"before": "One slow export", "after": "An hourly export", "at": ""}
    raw["steps"] = [{"id": "s1", "kind": "action", "repo": "exporter", "text": "Add the flag"}]
    joined = works.build_works([raw])[0]
    w = works.build_works([raw], joined=False)[0]
    assert (joined.read, w.read) == ("kept", "none")
    assert joined.sessions and joined.repo_credits and joined.repo_last and joined.dropped
    assert (w.sessions, w.repo_credits, w.repo_last, w.dropped) == ([], [], [], [])
    assert (w.unknown_commits, w.lead_reads_decisions) == (0, None)
    for t in w.tickets:
        assert (t.stages, t.reached, t.commits, t.commit_count, t.kept_branches) == (
            [],
            "",
            [],
            0,
            [],
        )
        assert [b.stages for b in t.branches] == [[] for _ in t.branches]
    assert [t.proofs for t in w.tasks] == [[], []]
    # what the record says outside the chain is still there
    assert [t.key for t in w.tickets] == [t.key for t in joined.tickets]
    assert [[b.name for b in t.branches] for t in w.tickets] == [
        [b.name for b in t.branches] for t in joined.tickets
    ]
    assert [t.id for t in w.tasks] == [t.id for t in joined.tasks] == ["t1", "t2"]
    assert [s.id for s in w.steps] == ["s1"]
    assert w.brief == joined.brief and w.brief.after == "An hourly export"


def test_older_chain_values_are_served(monkeypatch):
    from fastapi.testclient import TestClient

    from main import app

    monkeypatch.setattr(works, "_run", runner(OLDER.read_text()))
    work = TestClient(app).get("/works").json()["works"][0]
    assert (work["read"], work["sessions"], work["lead_busy"]) == ("older", [], True)
    assert work["lead_reads_decisions"] is None
    assert work["tickets"][0]["stages"][0]["at_kind"] == "latest_commit"
    newest = work["tickets"][1]["commits"][0]
    assert (newest["who"], newest["way"], newest["copied_from"]) == (
        "export-lead",
        "timing",
        "3333333cccc",
    )
    assert work["tickets"][1]["commit_count"] == 3
    assert work["tasks"][0]["proofs"][0]["names"] == "3333333"
    assert work["repo_credits"][0]["repo"] == "exporter"
    assert work["repo_credits"][0]["who"] == "eng-100-exporter"


def test_many_session_ids_are_looked_up_in_chunks(monkeypatch):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.execute(
        "CREATE TABLE sessions (uuid TEXT, project_encoded_name TEXT, session_titles TEXT, "
        "session_name TEXT, initial_prompt TEXT)"
    )
    ids = [f"{n:08d}-0000-0000-0000-000000000000" for n in range(1200)]
    conn.executemany(
        "INSERT INTO sessions VALUES (?, '-Users-me-api', NULL, ?, '')",
        [(i, f"name-{i[:8]}") for i in ids],
    )
    selects: list[str] = []
    conn.set_trace_callback(
        lambda sql: selects.append(sql[:6]) if sql.startswith("SELECT") else None
    )

    class Shared:
        """Hands out the one in-memory connection; closing it is a no-op."""

        def __getattr__(self, name):
            return getattr(conn, name)

        def close(self):
            pass

    import db.connection

    monkeypatch.setattr(db.connection, "create_read_connection", lambda: Shared())
    found = works.lookup_sessions(set(ids))
    assert len(selects) == 3
    assert len(found) == 1200
    assert (found[ids[0]].title, found[ids[-1]].title) == ("name-00000000", "name-00001199")


@pytest.mark.parametrize(
    ("titles", "name", "prompt", "shown"),
    [
        ('["A generated title"]', "billing export", "hello", "billing export"),
        ('["A generated title"]', None, "hello", "A generated title"),
        (None, None, "hello\nmore", "hello"),
        ("not json", None, None, None),
    ],
)
def test_session_title_order(titles, name, prompt, shown):
    row = {"session_titles": titles, "session_name": name, "initial_prompt": prompt}
    assert works._session_title(row) == shown


def test_a_work_that_cannot_be_read_still_builds():
    work = works.build_works([{"key": "ENG-200", "title": "Broken", "lead_state": 5}])[0]
    assert work.problems == ["this Work's record could not be read"]
    assert work.read == "none"
    assert (work.sessions, work.repo_credits, work.dropped, work.repo_last) == ([], [], [], [])
    assert (work.unknown_commits, work.lead_busy, work.lead_reads_decisions) == (0, False, None)


def test_kept_sessions_are_linked_when_karma_knows_them(monkeypatch):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.executescript(
        """
        CREATE TABLE sessions (uuid TEXT, project_encoded_name TEXT, session_titles TEXT,
                               session_name TEXT, initial_prompt TEXT);
        CREATE TABLE tickets (provider TEXT, external_key TEXT);
        """
    )
    # One agent session karma has indexed; it is neither the lead nor a peer
    known = "11111111-1111-1111-1111-111111111111"
    conn.execute(
        "INSERT INTO sessions VALUES (?, ?, ?, ?, ?)",
        (known, "-Users-sam-exporter", None, "eng-100-exporter", None),
    )

    class Shared:
        """Hands out the one in-memory connection; closing it is a no-op."""

        def __getattr__(self, name):
            return getattr(conn, name)

        def close(self):
            pass

    import db.connection

    monkeypatch.setattr(db.connection, "create_read_connection", lambda: Shared())
    w = works.build_works(json.loads(KEPT.read_text()))[0]
    assert w.peers == []
    linked = [(s.id, s.ref.project_encoded_name) for s in w.sessions if s.ref]
    assert linked == [(known, "-Users-sam-exporter")]
    assert len(w.sessions) == 8


def test_served_shape_is_the_snapshot(monkeypatch):
    from fastapi.testclient import TestClient

    from main import app

    monkeypatch.setattr(works, "_run", runner(KEPT.read_text()))
    served = TestClient(app).get("/works").json()
    # The one value that changes run to run
    served.pop("fetched_at")
    if os.environ.get("REGEN_WORKS_SNAPSHOT") == "1":
        SERVED.write_text(json.dumps(served, indent=1) + "\n")
    assert served == json.loads(SERVED.read_text())


class CountingLock:
    """Wraps the real lock and counts every caller that has come to take it."""

    def __init__(self):
        self._lock = threading.Lock()
        self._seen = threading.Condition()
        self.callers = 0

    def __enter__(self):
        with self._seen:
            self.callers += 1
            self._seen.notify_all()
        return self._lock.__enter__()

    def __exit__(self, *exc):
        return self._lock.__exit__(*exc)

    def wait_for(self, n: int) -> None:
        with self._seen:
            assert self._seen.wait_for(lambda: self.callers >= n, timeout=5)


def slow_runner():
    """The first run waits for `release`; every run answers with its number in the title."""
    started: list[float] = []
    entered = threading.Event()
    release = threading.Event()

    def run(cmd):
        started.append(time.time())
        n = len(started)
        if n == 1:
            entered.set()
            assert release.wait(5)
        out = json.dumps([{**RECORD, "title": f"run {n}"}])
        return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")

    return run, started, entered, release


def in_thread(fn) -> tuple[threading.Thread, list]:
    out: list = []
    t = threading.Thread(target=lambda: out.append(fn()))
    t.start()
    return t, out


def test_a_refresh_during_a_run_is_not_answered_by_that_run(monkeypatch):
    lock = CountingLock()
    monkeypatch.setattr(works, "_lock", lock)
    run, started, entered, release = slow_runner()
    first, first_out = in_thread(lambda: works.load_works(False, run=run))
    assert entered.wait(5)
    arrived = time.time()
    refresh, out = in_thread(lambda: works.load_works(False, refresh=True, run=run))
    lock.wait_for(2)
    release.set()
    first.join(5)
    refresh.join(5)
    assert first_out[0].works[0].title == "run 1"
    answer = out[0].works[0].title
    assert answer == "run 2"
    assert started[int(answer.split()[1]) - 1] >= arrived


def test_cached_work_never_runs_the_command(monkeypatch):
    works.load_works(include_closed=False, run=runner(json.dumps([RECORD])))

    def refuse(cmd):
        raise AssertionError("cached_work ran the command")

    monkeypatch.setattr(works, "_run", refuse)
    # A stale entry is still read: no freshness test
    asked_at, response = works._cache[False]
    works._cache[False] = (asked_at - works.CACHE_SECONDS - 1, response)
    assert works.cached_work("ENG-101").key == "ENG-101"
    assert works.cached_work("ENG-999") is None
    works._cache.clear()
    assert works.cached_work("ENG-101") is None


def test_cached_work_takes_the_entry_asked_latest():
    def answer(*items: dict) -> works.WorksResponse:
        return works.WorksResponse(
            works=works.build_works(list(items)), source="local-agent", fetched_at=""
        )

    closed = {**RECORD, "key": "ENG-90", "closed": "2026-12-01"}
    works._cache[False] = (100.0, answer({**RECORD, "title": "from the open answer"}))
    works._cache[True] = (200.0, answer({**RECORD, "title": "from the all answer"}, closed))
    assert works.cached_work("ENG-101").title == "from the all answer"
    assert works.cached_work("ENG-90").closed == "2026-12-01"
    works._cache[False] = (300.0, works._cache[False][1])
    assert works.cached_work("ENG-101").title == "from the open answer"
    assert works.cached_work("ENG-90").closed == "2026-12-01"
