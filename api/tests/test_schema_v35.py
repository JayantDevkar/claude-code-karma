"""Tests for the v35 migration: re-index sessions that used several models, to store their order."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from db.schema import SCHEMA_SQL, SCHEMA_VERSION, ensure_schema

_ROWS = {
    "two": '["claude-sonnet-5-5", "claude-opus-4-8"]',
    "one": '["claude-opus-4-8"]',
    "empty": "[]",
    "null": None,
    "broken": '["claude-opus-4-8", "claude-',
    "blank": "",
    "object": '{"a": 1, "b": 2}',
}


def _db_at(version: int) -> sqlite3.Connection:
    """Current schema stamped at `version`, with one session per models_used shape."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    conn.execute("DELETE FROM schema_version")
    conn.execute("INSERT INTO schema_version (version) VALUES (?)", (version,))
    conn.execute(
        "INSERT INTO projects (encoded_name, display_name, slug) VALUES ('-foo', 'foo', 'foo')"
    )
    conn.executemany(
        "INSERT INTO sessions (uuid, project_encoded_name, jsonl_mtime, models_used) "
        "VALUES (?, '-foo', 100.0, ?)",
        _ROWS.items(),
    )
    conn.commit()
    return conn


def _mtimes(conn: sqlite3.Connection) -> dict[str, float]:
    return dict(conn.execute("SELECT uuid, jsonl_mtime FROM sessions").fetchall())


def _version(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT MAX(version) FROM schema_version").fetchone()[0]


def test_schema_version_is_at_least_35():
    assert SCHEMA_VERSION >= 35


def test_v34_upgrade_reindexes_only_sessions_with_several_models():
    conn = _db_at(34)
    ensure_schema(conn)
    assert _version(conn) == SCHEMA_VERSION
    assert _mtimes(conn) == {uuid: 99.0 if uuid == "two" else 100.0 for uuid in _ROWS}


def test_upgrade_is_idempotent():
    conn = _db_at(34)
    ensure_schema(conn)
    ensure_schema(conn)
    assert _mtimes(conn)["two"] == 99.0


def test_db_already_at_v35_is_not_reindexed():
    conn = _db_at(35)
    ensure_schema(conn)
    assert set(_mtimes(conn).values()) == {100.0}


@pytest.mark.parametrize("version", [31, 32], ids=["v32 and v33 pending", "v33 pending"])
def test_an_earlier_full_reindex_is_not_repeated(version):
    conn = _db_at(version)
    ensure_schema(conn)
    assert set(_mtimes(conn).values()) == {99.0}


def test_a_column_guard_reindex_is_not_repeated():
    conn = _db_at(34)
    conn.execute("ALTER TABLE sessions DROP COLUMN limit_hit_count")
    conn.commit()
    ensure_schema(conn)
    assert set(_mtimes(conn).values()) == {99.0}


def test_missing_sessions_table_does_not_fail():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY, applied_at TEXT)")
    conn.execute("INSERT INTO schema_version (version) VALUES (34)")
    conn.commit()
    ensure_schema(conn)
    assert _version(conn) == SCHEMA_VERSION
