"""The name a user gave a session: in lists, detail, search, linked sessions and live sessions."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from fastapi.testclient import TestClient

from main import app
from models.session import Session
from routers.projects import _enrich_chain_titles
from routers.sessions import _enrich_chain_titles_by_slug
from schemas import SessionChainInfoSummary, SessionSummary
from tests.api_error_fixtures import reply_line, user_line, write_jsonl

PROJECT = "-home-alice-project"
PLAIN = "00000000-0000-4000-8000-000000000000"
# One session per kind of name; the uuid's first group is its number.
NAMES = ["billing export", "fix(auth)", "docs-site", "café déjà vu", "invoices - import"]
UUIDS = {name: f"{n:08d}-0000-4000-8000-000000000000" for n, name in enumerate(NAMES, 1)}


def _name_line(name: str) -> dict:
    return {"type": "agent-name", "agentName": name, "sessionId": "s"}


def _write(project_dir: Path, uuid: str, minute: int, *extra: dict) -> Path:
    def ts(second: int) -> str:
        return f"2026-01-10T10:{minute:02d}:{second:02d}.000Z"

    reply = reply_line(f"a-{uuid}", f"u-{uuid}", ts(1), "ok")
    reply["message"]["content"].append(
        {"type": "tool_use", "id": f"t-{uuid}", "name": "Skill", "input": {"skill": "demo:review"}}
    )
    return write_jsonl(
        project_dir / f"{uuid}.jsonl", [user_line(f"u-{uuid}", None, ts(0), "hello"), reply, *extra]
    )


@pytest.fixture
def project_dir(mock_claude_base, monkeypatch):
    Session.clear_all_caches()
    monkeypatch.setattr("utils._projects_cache", (0.0, []))
    path = mock_claude_base / "projects" / PROJECT
    _write(path, PLAIN, 0)
    for n, (name, uuid) in enumerate(UUIDS.items(), 1):
        _write(path, uuid, n, _name_line("an older name"), _name_line(name))
    return path


@pytest.fixture(params=["sqlite", "jsonl"])
def client(request, project_dir, monkeypatch):
    """The same sessions served from the index and from the transcripts."""
    if request.param == "sqlite":
        import db.connection as connection
        import db.indexer as indexer

        conn = connection.get_writer_db()
        for path in project_dir.glob("*.jsonl"):
            stat = path.stat()
            indexer._index_session(conn, path, PROJECT, stat.st_mtime, stat.st_size)
        conn.commit()
        monkeypatch.setattr(indexer, "is_db_ready", lambda: True)
    return TestClient(app)


def _names(client: TestClient, url: str, **params) -> dict[str, str | None]:
    response = client.get(url, params=params)
    assert response.status_code == 200, response.text
    return {s["uuid"]: s["session_name"] for s in response.json()["sessions"]}


@pytest.mark.parametrize(
    "url", ["/sessions/all", f"/projects/{PROJECT}", "/skills/demo:review/sessions"]
)
def test_lists_carry_the_latest_name(client, url):
    assert _names(client, url) == {PLAIN: None, **{u: n for n, u in UUIDS.items()}}


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize(
    ("url", "params"),
    [
        ("/sessions/all", {"scope": "both"}),
        ("/sessions/all", {"scope": "titles"}),
        (f"/projects/{PROJECT}", {}),
    ],
    ids=["all-both", "all-titles", "project"],
)
def test_typing_the_name_finds_the_session(client, url, params, name):
    assert _names(client, url, search=name, **params) == {UUIDS[name]: name}


def test_prompt_scope_ignores_the_name(client):
    assert _names(client, "/sessions/all", search="billing", scope="prompts") == {}
    assert len(_names(client, "/sessions/all", search="hello", scope="prompts")) == 6


def test_title_scope_needs_every_token(client):
    found = _names(client, "/sessions/all", search="billing,export", scope="titles")
    assert list(found) == [UUIDS["billing export"]]
    assert _names(client, "/sessions/all", search="billing,docs", scope="titles") == {}


def test_name_is_not_a_title(client):
    row = client.get("/sessions/all", params={"search": "billing"}).json()["sessions"][0]
    assert (row["session_titles"], row["chain_title"]) == ([], None)


def test_fallback_reads_only_the_page(project_dir, monkeypatch):
    from routers import sessions

    read: list[str] = []
    monkeypatch.setattr(sessions, "cached_session_name", lambda p: read.append(Path(p).stem))
    client = TestClient(app)

    client.get("/sessions/all", params={"per_page": 2})
    assert len(read) == 2
    read.clear()
    client.get("/sessions/all", params={"per_page": 2, "search": "hello", "scope": "prompts"})
    assert len(read) == 2


def test_fallback_from_the_sessions_index(project_dir):
    def entry(uuid: str) -> dict:
        return {
            "sessionId": uuid,
            "fullPath": str(project_dir / f"{uuid}.jsonl"),
            "fileMtime": 0,
            "firstPrompt": "hello",
            "summary": "A generated title",
            "messageCount": 2,
            "created": "2026-01-10T10:00:00.000Z",
            "modified": "2026-01-10T10:01:00.000Z",
            "projectPath": "/home/alice/project",
            "isSidechain": False,
        }

    entries = [entry(p.stem) for p in project_dir.glob("*.jsonl")]
    (project_dir / "sessions-index.json").write_text(json.dumps({"version": 1, "entries": entries}))
    client = TestClient(app)

    row = next(
        s for s in client.get("/sessions/all").json()["sessions"] if s["uuid"] == UUIDS["fix(auth)"]
    )
    assert (row["session_name"], row["session_titles"]) == ("fix(auth)", ["A generated title"])
    # A title does not hide the name from the search
    assert _names(client, "/sessions/all", search="fix(auth)", scope="titles") == {
        UUIDS["fix(auth)"]: "fix(auth)"
    }


def test_detail_reads_the_name_from_the_transcript(client, project_dir):
    uuid = UUIDS["billing export"]
    first = client.get(f"/sessions/{uuid}")
    assert first.json()["session_name"] == "billing export"
    assert client.get(f"/sessions/{PLAIN}").json()["session_name"] is None

    with open(project_dir / f"{uuid}.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(_name_line("invoice export")) + "\n")

    second = client.get(f"/sessions/{uuid}", headers={"If-None-Match": first.headers["etag"]})
    assert second.status_code == 200
    assert second.json()["session_name"] == "invoice export"


def _summary(uuid: str, name: str | None = None, titles: tuple[str, ...] = ()) -> SessionSummary:
    return SessionSummary(
        uuid=uuid,
        slug="calm-river",
        project_encoded_name=PROJECT,
        message_count=1,
        session_name=name,
        session_titles=list(titles),
        chain_info=SessionChainInfoSummary(chain_id="calm-river", total=3),
    )


@pytest.mark.parametrize("enrich", [_enrich_chain_titles, _enrich_chain_titles_by_slug])
class TestLinkedSessions:
    def test_a_named_sibling_comes_before_a_titled_one(self, enrich):
        titled = _summary("s1", titles=("A generated title",))
        named = _summary("s2", name="billing export")
        bare = _summary("s3")
        enrich([titled, bare, named])

        assert (bare.chain_title, bare.session_name) == ("billing export", None)
        assert (titled.chain_title, titled.session_titles) == (None, ["A generated title"])
        assert named.chain_title is None

    def test_a_titled_sibling_is_used_when_none_is_named(self, enrich):
        titled = _summary("s1", titles=("A generated title",))
        bare = _summary("s2")
        enrich([bare, titled])
        assert bare.chain_title == "A generated title"

    def test_no_name_and_no_title_anywhere(self, enrich):
        summaries = [_summary("s1"), _summary("s2")]
        enrich(summaries)
        assert [s.chain_title for s in summaries] == [None, None]


def test_rename_shows_on_the_next_live_poll(project_dir, tmp_path, monkeypatch):
    import models.live_session as live_model

    live_dir = tmp_path / "live-sessions"
    live_dir.mkdir()
    monkeypatch.setattr(live_model, "get_live_sessions_dir", lambda: live_dir)

    def track(uuid: str, transcript: Path) -> None:
        state = {
            "session_id": uuid,
            "state": "WAITING",
            "cwd": "/home/alice/project",
            "transcript_path": str(transcript),
            "permission_mode": "default",
            "last_hook": "Notification",
            "started_at": "2026-01-10T10:00:00Z",
            "updated_at": "2026-01-10T10:01:00Z",
            "session_ids": [uuid],
        }
        (live_dir / f"{uuid}.json").write_text(json.dumps(state))

    transcript = project_dir / f"{PLAIN}.jsonl"
    track(PLAIN, transcript)
    track("gone", project_dir / "gone.jsonl")
    client = TestClient(app)

    def names() -> dict[str, str | None]:
        rows = client.get("/live-sessions").json()["sessions"]
        return {r["session_id"]: r["session_name"] for r in rows}

    assert names() == {PLAIN: None, "gone": None}
    with open(transcript, "a", encoding="utf-8") as f:
        f.write(json.dumps(_name_line("billing export")) + "\n")
    assert names() == {PLAIN: "billing export", "gone": None}


def _title_line(title: str) -> dict:
    return {"type": "summary", "summary": title, "leafUuid": "leaf"}


@pytest.mark.parametrize(
    "extra, expected",
    [
        ([], (None, None)),
        ([_name_line("billing export")], ("billing export", None)),
        ([_title_line("Export the bills"), _title_line("Later")], (None, "Export the bills")),
        (
            [_title_line("Export the bills"), _name_line("billing export")],
            ("billing export", "Export the bills"),
        ),
    ],
    ids=["neither", "name", "title", "both"],
)
@pytest.mark.parametrize("by", ["uuid", "prefix", "slug"])
def test_lookup_gives_name_and_first_title(mock_claude_base, monkeypatch, by, extra, expected):
    uuid = "0a1b2c3d-0000-4000-8000-000000000000"
    identifier = {"uuid": uuid, "prefix": "0a1b2c3d", "slug": "calm-river-fox"}[by]
    Session.clear_all_caches()
    monkeypatch.setattr("utils._projects_cache", (0.0, []))
    path = _write(mock_claude_base / "projects" / PROJECT, uuid, 1, *extra)
    lines = [json.loads(line) for line in path.read_text().splitlines()]
    lines[1]["slug"] = "calm-river-fox"
    write_jsonl(path, lines)
    url = f"/projects/{PROJECT}/sessions/lookup"

    def names():
        body = TestClient(app).get(url, params={"identifier": identifier}).json()
        assert body["uuid"] == uuid
        return body["session_name"], body["title"]

    # The index is not ready yet, so the transcript answers
    assert names() == expected

    import db.connection as connection
    import db.indexer as indexer
    import routers.projects as projects

    conn = connection.get_writer_db()
    stat = path.stat()
    indexer._index_session(conn, path, PROJECT, stat.st_mtime, stat.st_size)
    conn.commit()
    monkeypatch.setattr(indexer, "is_db_ready", lambda: True)
    monkeypatch.setattr(projects, "_lookup_session_in_project", lambda *a: pytest.fail("not SQL"))
    assert names() == expected


def test_lookup_of_an_index_entry_without_a_transcript_has_no_name(project_dir):
    uuid = "0a1b2c3d-0000-4000-8000-000000000000"
    entry = {
        "sessionId": uuid,
        "fullPath": str(project_dir / f"{uuid}.jsonl"),
        "fileMtime": 0,
        "firstPrompt": "hello",
        "messageCount": 2,
        "created": "2026-01-10T10:00:00Z",
        "modified": "2026-01-10T10:01:00Z",
        "projectPath": "/home/alice/project",
    }
    index = {"version": 1, "entries": [entry]}
    (project_dir / "sessions-index.json").write_text(json.dumps(index))
    response = TestClient(app).get(
        f"/projects/{PROJECT}/sessions/lookup", params={"identifier": uuid}
    )
    body = response.json()
    assert (body["uuid"], body["session_name"], body["title"]) == (uuid, None, None)
