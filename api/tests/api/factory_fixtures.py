"""Builds factory records for tests: items, the SQLite file, and a home to put it in."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import pytest

from services import factory_record
from services.factory_models import Item

SESSION_ID = "5e1ead00-0000-4000-8000-0000000000a1"
_START = datetime(2026, 12, 30, 10, tzinfo=timezone.utc)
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
