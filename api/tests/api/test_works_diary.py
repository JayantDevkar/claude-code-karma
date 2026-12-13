"""The diary of a Work (services/works_diary.py) and GET /works/{key}/diary."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers import works
from services import works_diary
from services.works_diary import read_diary

KEY = "ENG-101"
BINARY = "/usr/bin/local-agent"
MORE = "x" * 300
REAL_RUN = works_diary._run


@pytest.fixture(autouse=True)
def _isolated(monkeypatch):
    def refuse(cmd):
        raise AssertionError(f"ran local-agent: {cmd}")

    def clear():
        works._cache.clear()
        works_diary._cache.clear()
        works_diary._locks.clear()

    clear()
    monkeypatch.setattr(works, "local_agent_bin", lambda: BINARY)
    monkeypatch.setattr(works_diary, "_run", refuse)
    yield
    clear()


def cache_work(key: str = KEY) -> None:
    answer = works.WorksResponse(works=[works.Work(key=key)], source="records", fetched_at="")
    works._cache[False] = (time.time(), answer)


def fact(kind: str, at: str = "2026-12-10T10:00:00Z", ok=True, **detail) -> dict:
    return {
        "id": f"{kind}-{at}",
        "kind": kind,
        "at": at,
        "session": "0a0a0a0a-0a0a-4a0a-8a0a-0a0a0a0a0a0a",
        "agent": "",
        "ok": ok,
        "detail": detail,
    }


def diary_json(facts=(), flags=(), left=(), **more) -> str:
    data = {
        "v": 1,
        "target": KEY,
        "facts": list(facts),
        "flags": list(flags),
        "left": list(left),
        "said": [],
        "agents": [],
        **more,
    }
    return json.dumps(data)


def stub(stdout: str = "", returncode: int = 0, stderr: str = "", calls: list | None = None):
    def run(cmd):
        if calls is not None:
            calls.append(cmd)
        return subprocess.CompletedProcess(cmd, returncode, stdout=stdout, stderr=stderr)

    return run


def read(stdout: str, **kwargs):
    return read_diary(KEY, BINARY, run=stub(stdout), **kwargs)


def diary_route(key: str = KEY, query: str = ""):
    app = FastAPI()
    app.include_router(works.router)
    return TestClient(app).get(f"/works/{key}/diary{query}")


def the_six_kinds() -> list[dict]:
    return [
        fact("commit", verb="commit", cwd="/Users/sam/export-api"),
        fact("push", remote="origin", branch="feature/export", cwd="/Users/sam/export-api"),
        fact("pr_open", cwd="/Users/sam/export-api", url="https://example.test/acme/pull/12"),
        fact("pr_merge", number=12, cwd="/Users/sam/export-api"),
        fact("dev", step="deploy", tool="make", env="dev"),
        fact(
            "test", tool="pytest", full=True, command="pytest -k sk-made-up", cwd="/x", piped=False
        ),
    ]


def test_a_folder_shows_its_last_part_and_a_command_line_is_nowhere():
    facts = [
        fact("commit", cwd="/Users/sam/secret/export-api"),
        fact("push", branch="main", cwd="/Users/sam/secret/export-api/"),
        fact(
            "test", tool="pytest", command="pytest -k sk-made-up", cwd="/Users/sam/secret/billing"
        ),
        fact("commit", cwd="C:\\Users\\sam\\secret\\billing"),
    ]

    diary = read(diary_json(facts=facts))
    served = diary.model_dump_json()

    assert [f.text for f in reversed(diary.done)] == [
        "Committed in export-api",
        "Pushed main",
        "Ran the tests (pytest)",
        "Committed in billing",
    ]
    assert "secret" not in served
    assert "Users" not in served
    assert "sk-made-up" not in served


@pytest.mark.parametrize(
    "url, served",
    [
        ("javascript:alert(1)", ""),
        ("https://example.test/pull/1 onclick=alert(1)", ""),
        ("https://example.test/" + MORE, ""),
        (7, ""),
        ("https://example.test/pull/1", "https://example.test/pull/1"),
    ],
)
def test_a_url_that_is_not_http_is_dropped(url, served):
    diary = read(diary_json(facts=[fact("pr_open", url=url)]))

    assert [f.url for f in diary.done] == [served]
    assert diary.done[0].text == "Opened a pull request"


def test_flags_are_their_text():
    flags = [
        {"kind": "stuck", "session": "s1", "agent": "a1", "text": "Waited a day on <b>billing</b>"},
        {"kind": "loop", "session": "s2", "agent": "", "text": MORE},
    ]

    diary = read(diary_json(flags=flags))

    assert diary.flags == ["Waited a day on <b>billing</b>", "x" * 160]
    assert "s1" not in diary.model_dump_json()


def test_left_entries_are_read_and_cut():
    left = [
        {"kind": "worktree", "what": "A worktree for export-api", "remedy": "Remove it"},
        {"kind": MORE, "what": MORE, "remedy": MORE},
    ]

    diary = read(diary_json(left=left))

    assert [(e.kind, e.what, e.remedy) for e in diary.left] == [
        ("worktree", "A worktree for export-api", "Remove it"),
        ("x" * 160, "x" * 160, "x" * 160),
    ]


def test_every_text_is_cut_to_160_characters():
    facts = [fact("push", branch=MORE), fact("dev", step=MORE, env=MORE)]

    done = read(diary_json(facts=facts)).done

    assert [len(f.text) for f in done] == [160, 160]


def test_a_text_that_is_markup_is_served_as_it_was_written():
    left = [{"kind": "k", "what": "<script>alert(1)</script>", "remedy": "**bold**"}]

    diary = read(diary_json(left=left, flags=[{"text": "<img src=x>"}]))

    assert diary.left[0].what == "<script>alert(1)</script>"
    assert diary.left[0].remedy == "**bold**"
    assert diary.flags == ["<img src=x>"]


def test_last_is_the_newest_push_merge_pull_request_or_commit():
    facts = [
        fact("commit", at="2026-12-10T09:00:00Z", cwd="/a/old"),
        fact("push", at="2026-12-10T10:00:00Z", branch="feature/export"),
        fact("dev", at="2026-12-10T11:00:00Z", step="deploy", env="dev"),
        fact("test", at="2026-12-10T12:00:00Z", tool="pytest"),
    ]

    diary = read(diary_json(facts=facts))

    assert diary.last is not None
    assert (diary.last.kind, diary.last.text, diary.last.at) == (
        "push",
        "Pushed feature/export",
        "2026-12-10T10:00:00Z",
    )
    assert [f.kind for f in diary.done] == ["test", "dev", "push", "commit"]


def test_a_bad_entry_is_skipped_and_never_raises():
    facts = [
        1,
        "x",
        None,
        [],
        {"kind": "push", "detail": None},
        {"kind": "push", "detail": "origin main"},
        {"kind": ["push"], "detail": {}},
        fact("commit", cwd="/Users/sam/export-api"),
    ]
    flags = [None, "x", 3, {"text": 5}, {"text": ""}, {"kind": "k"}, {"text": "a flag"}]
    left = [
        1,
        "x",
        {"what": ["x"]},
        {"kind": "k"},
        {"what": ""},
        {"what": "a leftover", "remedy": None},
    ]

    diary = read(diary_json(facts=facts, flags=flags, left=left))

    assert diary.read is True
    assert [f.text for f in diary.done] == ["Committed in export-api"]
    assert diary.flags == ["a flag"]
    assert [(e.what, e.remedy) for e in diary.left] == [("a leftover", "")]


def test_a_time_or_ok_of_the_wrong_type_is_left_empty():
    raw = {"kind": "push", "at": 5, "ok": {}, "detail": {"branch": "main"}}

    done = read(diary_json(facts=[raw])).done

    assert [(f.text, f.at, f.ok) for f in done] == [("Pushed main", "", None)]


@pytest.mark.parametrize(("field", "value"), [("facts", "x"), ("flags", {"a": 1}), ("left", None)])
def test_a_part_of_the_wrong_type_is_left_out_and_the_rest_is_read(field, value):
    data = json.loads(diary_json(facts=[fact("commit", cwd="/a/billing")], flags=[{"text": "f"}]))
    data[field] = value

    diary = read(json.dumps(data))

    assert diary.read is True
    assert (field == "facts") == (diary.done == [])
    assert (field == "flags") == (diary.flags == [])
    assert diary.left == []


@pytest.mark.parametrize(
    "run, reason",
    [
        (
            stub("", returncode=2, stderr="error: argument cmd: invalid choice: 'diary'"),
            "cannot print a diary",
        ),
        (stub("", returncode=1, stderr="Traceback in /Users/sam/secret"), "exited with code 1"),
        (stub("not json"), "did not print a JSON object"),
        (stub("[1, 2]"), "did not print a JSON object"),
        (stub("[" * 100000), "did not print a JSON object"),
    ],
    ids=["invalid-choice", "non-zero", "bad-json", "list", "deep"],
)
def test_a_timeout_invalid_choice_and_bad_json_give_read_false(run, reason):
    diary = read_diary(KEY, BINARY, run=run)

    assert diary.read is False
    assert reason in diary.reason
    assert (diary.flags, diary.left, diary.done, diary.last) == ([], [], [], None)
    assert "secret" not in diary.model_dump_json()


@pytest.mark.parametrize(
    "error, reason",
    [
        (subprocess.TimeoutExpired(["local-agent"], 10), "took over 10"),
        (FileNotFoundError(2, "No such file", "/Users/sam/secret/local-agent"), "could not be run"),
    ],
    ids=["timeout", "missing"],
)
def test_a_command_that_cannot_run_gives_read_false(error, reason):
    def run(cmd):
        raise error

    diary = read_diary(KEY, BINARY, run=run)

    assert diary.read is False
    assert reason in diary.reason
    assert "secret" not in diary.model_dump_json()


def test_the_default_runner_gives_the_command_ten_seconds(monkeypatch):
    seen: dict = {}

    def fake_run(cmd, **kwargs):
        seen.update(kwargs)
        return subprocess.CompletedProcess(cmd, 0, stdout=diary_json(), stderr="")

    monkeypatch.setattr(works_diary, "_run", REAL_RUN)
    monkeypatch.setattr(works_diary.subprocess, "run", fake_run)

    diary = read_diary(KEY, BINARY)

    assert diary.read is True
    assert seen["timeout"] == 10
    assert seen["capture_output"] is True


@pytest.mark.parametrize("key", ["--help", "eng-1", "ENG-1\n", "ENG-12345678"])
def test_a_key_that_fails_the_pattern_raises_and_runs_nothing(key):
    calls: list = []

    with pytest.raises(ValueError):
        read_diary(key, BINARY, run=stub(diary_json(), calls=calls))

    assert calls == []


# --- the route ---------------------------------------------------------------------------


def test_a_key_that_is_not_a_cached_work_is_404_and_runs_nothing(monkeypatch):
    calls: list = []
    monkeypatch.setattr(works_diary, "_run", stub(diary_json(), calls=calls))

    for key in ("ENG-999", "--help", "-x", "eng-101"):
        assert diary_route(key).status_code == 404

    assert calls == []


def test_a_cached_work_is_read_with_the_binary_and_its_key(monkeypatch):
    calls: list = []
    monkeypatch.setattr(works, "local_agent_bin", lambda: "/opt/bin/local-agent")
    monkeypatch.setattr(works_diary, "_run", stub(diary_json(), calls=calls))
    cache_work()

    response = diary_route()

    assert response.status_code == 200
    assert calls == [["/opt/bin/local-agent", "diary", "--json", "--left", "--", KEY]]


def test_a_cached_work_with_a_bad_key_is_409_and_runs_nothing(monkeypatch):
    calls: list = []
    monkeypatch.setattr(works_diary, "_run", stub(diary_json(), calls=calls))
    cache_work(key="eng-1")

    response = diary_route("eng-1")

    assert response.status_code == 409
    assert calls == []


def test_the_route_serves_a_failure_as_read_false(monkeypatch):
    monkeypatch.setattr(
        works_diary, "_run", stub("", returncode=2, stderr="invalid choice: 'diary'")
    )
    cache_work()

    response = diary_route()

    assert response.status_code == 200
    assert response.json()["read"] is False
    assert "Update it" in response.json()["reason"]


def test_without_the_binary_the_route_says_so(monkeypatch):
    monkeypatch.setattr(works, "local_agent_bin", lambda: None)
    cache_work()

    response = diary_route()

    assert response.status_code == 200
    assert (response.json()["read"], "not installed" in response.json()["reason"]) == (False, True)


def test_the_route_refresh_skips_the_cache(monkeypatch):
    calls: list = []
    monkeypatch.setattr(works_diary, "_run", stub(diary_json(), calls=calls))
    cache_work()

    diary_route()
    diary_route()
    assert len(calls) == 1

    diary_route(query="?refresh=true")
    assert len(calls) == 2

    diary_route(query="?refresh=false")
    assert len(calls) == 2


def test_the_served_keys_are_the_shared_names(monkeypatch):
    monkeypatch.setattr(
        works_diary,
        "_run",
        stub(
            diary_json(
                facts=the_six_kinds(),
                flags=[{"kind": "k", "session": "s", "agent": "a", "text": "a flag"}],
                left=[{"kind": "k", "what": "a leftover", "remedy": "fix it", "extra": 1}],
            )
        ),
    )
    cache_work()

    body = diary_route().json()

    assert set(body) == {"read", "reason", "flags", "left", "done", "last"}
    assert set(body["done"][0]) == {"kind", "at", "text", "ok", "url"}
    assert set(body["last"]) == {"kind", "at", "text", "ok", "url"}
    assert set(body["left"][0]) == {"kind", "what", "remedy"}
    assert body["flags"] == ["a flag"]
    assert [f["text"] for f in body["done"][1:3]] == ["deploy on dev", "Merged pull request 12"]


def test_the_route_serves_no_command_line_folder_or_typed_text(monkeypatch):
    facts = [
        *the_six_kinds(),
        fact("typed", text="sk-made-up"),
        fact("cli", command="local-agent diary sk-made-up", cwd="/Users/sam/secret"),
    ]
    monkeypatch.setattr(works_diary, "_run", stub(diary_json(facts=facts)))
    cache_work()

    served = diary_route().text

    for leaked in ("sk-made-up", "secret", "/Users", "pytest -k"):
        assert leaked not in served


def test_the_route_never_runs_the_works_command(monkeypatch):
    def refuse(cmd):
        raise AssertionError(f"ran the Works command: {cmd}")

    monkeypatch.setattr(works, "_run", refuse)
    monkeypatch.setattr(works_diary, "_run", stub(diary_json()))
    cache_work()

    assert diary_route().status_code == 200


def test_the_service_does_not_import_a_router():
    source = Path(works_diary.__file__).read_text()

    assert "routers" not in source
