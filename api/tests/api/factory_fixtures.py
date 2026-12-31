"""Builds factory records for tests: items, the SQLite file, and a home to put it in."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import pytest

from services import factory_record
from services.factory_cli import Ran
from services.factory_join import build_view
from services.factory_models import Inputs, Item, Reading, Sourced

SESSION_ID = "5e1ead00-0000-4000-8000-0000000000a1"
_START = datetime(2026, 12, 30, 10, tzinfo=timezone.utc)
NOW = datetime(2026, 12, 31, 12, tzinfo=timezone.utc)
# The factory's item table without its triggers, which only guard writes
_TABLE = """CREATE TABLE item(
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, v INTEGER NOT NULL, at TEXT NOT NULL,
  role TEXT NOT NULL, session TEXT NOT NULL CHECK(session<>''), agent TEXT NOT NULL DEFAULT '',
  change TEXT, repo TEXT, sha TEXT, ref TEXT, once TEXT UNIQUE,
  line TEXT NOT NULL, body TEXT NOT NULL CHECK(json_valid(body))) WITHOUT ROWID"""


def item(
    kind: str,
    *,
    id: Optional[str] = None,
    ref: Optional[str] = None,
    role: str = "lead",
    at: Optional[str] = None,
    repo: Optional[str] = None,
    line: str = "",
    v: int = 1,
    **body,
) -> dict:
    return {
        "id": id,
        "kind": kind,
        "v": v,
        "at": at,
        "role": role,
        "repo": repo,
        "ref": ref,
        "line": line,
        "body": body,
    }


def items(*dicts: dict) -> list[Item]:
    made = []
    for n, one in enumerate(dicts):
        at = (_START + timedelta(minutes=n)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        filled = {"id": one["id"] or f"{n + 1:04d}", "at": one["at"] or at, "session": SESSION_ID}
        made.append(Item(**{**one, **filled}))
    return made


def make_record(home: Path, key: str, dicts: list[dict], user_version: int = 1) -> Path:
    path = home / "works" / key.upper() / "record.sqlite"
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, isolation_level=None)) as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.execute(f"PRAGMA user_version={int(user_version)}")
        con.execute(_TABLE)
        con.executemany(
            "INSERT INTO item(id,kind,v,at,role,session,agent,repo,ref,line,body) "
            "VALUES(:id,:kind,:v,:at,:role,:session,'',:repo,:ref,:line,:body)",
            [{**i.model_dump(), "body": json.dumps(i.body)} for i in items(*dicts)],
        )
    return path


@pytest.fixture
def factory_home(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_HOME", str(tmp_path))
    monkeypatch.delenv("LOCAL_AGENTS_WORKS", raising=False)
    factory_record.reset()
    yield tmp_path


def line(text: str, sort: str = "decide", state: str = "open", id: str = "a-1") -> dict:
    return {
        "sort": sort,
        "text": text,
        "to": "",
        "pick": "",
        "pick_why": "",
        "topic": "",
        "id": id,
        "answered": None,
        "state": state,
        "typed": None,
    }


def work(
    key: str,
    title: str = "Tide gauges",
    state: str = "busy",
    lines=(),
    note: str = "",
    session: str = SESSION_ID,
    repos=("zqx-app",),
    needs_at: str = "2026-12-30T10:00:00.000Z",
    wrote_at: str = "2026-12-30T10:01:00.000Z",
    needs_you=...,
) -> dict:
    if needs_you is ...:
        needs_you = {
            "at": needs_at,
            "session": session,
            "wrapped": False,
            "lines": list(lines),
            "session_wrote_at": wrote_at,
        }
    lead = {"session": session, "name": "zqx-lead", "state": state, "note": note}
    return {"key": key, "title": title, "repos": list(repos), "lead": lead, "needs_you": needs_you}


def board(*works: dict, problems=()) -> dict:
    return {"v": 1, "at": "2026-12-31T12:00:00.000Z", "works": list(works), "problems": [*problems]}


def host(state: str = "OPEN", draft: bool = True) -> dict:
    return {"isDraft": draft, "state": state, "reviewDecision": "", "mergedAt": None}


def sourced(value, age: float = 0.0, why: str = "") -> Sourced:
    return Sourced(value=value, good_at=NOW - timedelta(seconds=age), why=why)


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


def answered(state="OPEN", draft=True, age=0.0) -> Sourced:
    return sourced(host(state, draft), age)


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
