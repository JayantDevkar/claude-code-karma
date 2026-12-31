"""Opens a Work's factory record read-only and returns its rows; it decides nothing about them."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Optional
from urllib.parse import quote

from services.factory_models import Item, Reading
from services.works_record import WORK_KEY_RE

KINDS = frozenset(
    {
        "question",
        "settled",
        "answer",
        "grant",
        "lapse",
        "use",
        "stop",
        "entry",
        "need",
        "need-done",
        "approved",
        "card-held",
        "report",
        "withdrawn",
        "session-start",
    }
)

_SCHEMA = 1
_VERSION = 1
_COLUMNS = ("id", "kind", "v", "at", "role", "session", "repo", "ref", "line", "body")
_SELECT = (
    f"SELECT {', '.join(_COLUMNS)} FROM item "
    f"WHERE kind IN ({', '.join('?' * len(KINDS))}) ORDER BY id"
)

_cache: dict[Path, tuple[tuple, Reading]] = {}


class _Unreadable(Exception):
    """The record holds something this code cannot read."""


def record_path(key: str) -> Optional[Path]:
    key = key.upper()
    home = os.environ.get("FACTORY_HOME")
    # Works pointed at a copy while this folder was not: the real records are not the ones asked about
    if not WORK_KEY_RE.fullmatch(key) or (os.environ.get("LOCAL_AGENTS_WORKS") and not home):
        return None
    return Path(home or "~/.claude/factory").expanduser() / "works" / key / "record.sqlite"


def _wal(path: Path) -> Path:
    return path.with_name(f"{path.name}-wal")


def _mark(path: Path) -> Optional[tuple[int, int, int]]:
    try:
        info = os.stat(path)
    except FileNotFoundError:
        return None
    return info.st_ino, info.st_size, info.st_mtime_ns


def stamp(path: Path) -> tuple:
    return _mark(path), _mark(_wal(path))


def _changed_at(mark: tuple) -> float:
    main, wal = mark
    # A read-only open leaves an empty -wal behind, which holds no commit
    return max(m[2] for m in (main, wal if wal and wal[1] else None) if m) / 1e9


def _item(row: tuple) -> Item:
    fields = dict(zip(_COLUMNS, row))
    if fields["v"] > _VERSION:
        raise _Unreadable(f"an item is of a newer version than {_VERSION}")
    fields["body"] = json.loads(fields["body"])
    if not isinstance(fields["body"], dict):
        raise _Unreadable("an item has a body that is not an object")
    return Item(**fields)


def _rows(path: Path) -> list[Item]:
    uri = f"file:{quote(str(path))}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=0.25, isolation_level=None)) as con:
        con.execute("BEGIN")
        version = con.execute("PRAGMA user_version").fetchone()[0]
        if version != _SCHEMA:
            raise _Unreadable(f"the record is version {version}, this reads version {_SCHEMA}")
        items = [_item(row) for row in con.execute(_SELECT, sorted(KINDS))]
        con.execute("COMMIT")
    return items


def _busy(error: Exception) -> bool:
    # Matched at the start: a driver's message can quote the record's own text
    return isinstance(error, sqlite3.OperationalError) and str(error).startswith(
        ("database is locked", "database table is locked")
    )


def _why(error: Exception) -> str:
    """Fixed words for each kind of failure, never the message, which can quote the record."""
    if isinstance(error, _Unreadable):
        return str(error)
    if _busy(error):
        return "busy"
    if isinstance(error, OSError):
        return error.strerror or "the record could not be opened"
    if isinstance(error, sqlite3.Error):
        said = str(error)
        if said.startswith("Could not decode"):
            return "the record could not be decoded"
        if isinstance(error, sqlite3.OperationalError) and not said.startswith("no such "):
            return "the record could not be opened"
        return "the record is not a database this page knows"
    return "the record could not be decoded"


def _read(path: Path, mark: tuple) -> Reading:
    """Raises OperationalError, a failure that may pass without the file changing."""
    if mark[0] is None:
        return Reading(state="none")
    changed_at = _changed_at(mark)
    try:
        return Reading(state="read", items=_rows(path), changed_at=changed_at)
    except sqlite3.OperationalError:
        raise
    except (_Unreadable, sqlite3.Error, TypeError, ValueError, RecursionError) as error:
        return Reading(state="not_read", why=_why(error), changed_at=changed_at)


def _failed(error: sqlite3.OperationalError | OSError) -> Reading:
    return Reading(state="not_read", why=_why(error))


def _no_path() -> Reading:
    return Reading(state="not_read", why="no record can be looked for under this key and setup")


def read_record(key: str) -> Reading:
    path = record_path(key)
    if path is None:
        return _no_path()
    try:
        return _read(path, stamp(path))
    except (sqlite3.OperationalError, OSError) as error:
        return _failed(error)


def cached_record(key: str) -> Reading:
    path = record_path(key)
    if path is None:
        return _no_path()
    kept = _cache.get(path)
    try:
        mark = stamp(path)
        if kept and kept[0] == mark:
            return kept[1]
        reading = _read(path, mark)
    except sqlite3.OperationalError as error:
        # Only a reading of the record stands in: a kept none or not_read may no longer be true
        if _busy(error) and kept and kept[1].state == "read":
            return kept[1]
        return _failed(error)
    except OSError as error:
        return _failed(error)
    _cache[path] = (mark, reading)
    return reading


def reset() -> None:
    _cache.clear()
