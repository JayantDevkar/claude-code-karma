"""Tests for the read-only Works view (routers/works.py)."""

import json
import sqlite3
import subprocess

import pytest

from config import settings
from routers import works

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
def _fresh_cache(monkeypatch):
    works._cache.clear()
    monkeypatch.setattr(works, "local_agent_bin", lambda: "/usr/bin/local-agent")
    yield
    works._cache.clear()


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
