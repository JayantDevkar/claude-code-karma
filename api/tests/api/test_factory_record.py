"""The record reader: a Work's factory record, opened read-only."""

# A fixture imported by name is shadowed by each test argument
# ruff: noqa: F401, F811
import os
import shutil
import sqlite3
from contextlib import closing

import pytest

from services import factory_record
from services.factory_record import cached_record, read_record, record_path, stamp
from tests.api.factory_fixtures import SESSION_ID, factory_home, item, make_record

KEY = "ZQX-104"
INSERT = (
    "INSERT INTO item(id,kind,v,at,role,session,line,body) "
    "VALUES('0009','need',1,'2026-12-30T11:00:00.000Z','lead',?,'',?)"
)


def _kinds(reading):
    return [i.kind for i in reading.items]


def test_reads_known_kinds_in_order(factory_home):
    make_record(
        factory_home,
        KEY,
        [
            item("entry", goal="g"),
            item("run", command="ls"),
            item("approved", role="tool", line="go", sent_at="t"),
        ],
    )
    got = read_record(KEY)
    assert got.state == "read" and _kinds(got) == ["entry", "approved"]
    approved = got.items[1]
    assert (approved.id, approved.role, approved.line, approved.session) == (
        "0003",
        "tool",
        "go",
        SESSION_ID,
    )
    assert approved.at == "2026-12-30T10:02:00.000Z" and approved.body == {"sent_at": "t"}


def test_lower_case_key_reads_the_same_record(factory_home):
    make_record(factory_home, KEY, [item("entry", repo="acme/zqx-app", ref="0000")])
    got = read_record("zqx-104")
    assert got == read_record(KEY)
    assert (got.items[0].repo, got.items[0].ref) == ("acme/zqx-app", "0000")


def test_missing_file_is_none_not_a_failure(factory_home):
    got = read_record(KEY)
    assert got.state == "none" and got.changed_at is None
    assert cached_record(KEY).state == "none"


def test_record_made_after_a_none_reading_is_seen(factory_home):
    assert cached_record(KEY).state == "none"
    make_record(factory_home, KEY, [item("entry")])
    assert cached_record(KEY).state == "read"


def test_bad_key_is_not_read_and_has_no_path():
    assert record_path("../etc") is None and read_record("../etc").state == "not_read"
    assert cached_record("../etc").state == "not_read"


def test_default_home_is_under_the_user_folder(tmp_path, monkeypatch):
    monkeypatch.delenv("FACTORY_HOME", raising=False)
    monkeypatch.delenv("LOCAL_AGENTS_WORKS", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert record_path("zqx-104") == tmp_path / ".claude/factory/works/ZQX-104/record.sqlite"


def test_local_agents_works_without_factory_home_is_not_read(tmp_path, monkeypatch):
    factory_record.reset()
    monkeypatch.delenv("FACTORY_HOME", raising=False)
    monkeypatch.setenv("LOCAL_AGENTS_WORKS", str(tmp_path))
    assert record_path(KEY) is None
    for got in (read_record(KEY), cached_record(KEY)):
        assert got.state == "not_read" and got.why


def test_local_agents_works_with_factory_home_reads(factory_home, monkeypatch):
    make_record(factory_home, KEY, [item("entry")])
    monkeypatch.setenv("LOCAL_AGENTS_WORKS", str(factory_home / "copy"))
    assert read_record(KEY).state == "read"


def test_other_user_version_is_not_read(factory_home):
    make_record(factory_home, KEY, [item("entry")], user_version=2)
    got = read_record(KEY)
    assert got.state == "not_read" and "2" in got.why and got.items == []


def test_item_of_a_newer_version_is_not_read(factory_home):
    make_record(factory_home, KEY, [item("entry"), item("entry", v=2)])
    got = read_record(KEY)
    assert got.state == "not_read" and got.why and got.items == []


def test_body_that_is_not_an_object_is_not_read(factory_home):
    path = make_record(factory_home, KEY, [])
    with closing(sqlite3.connect(path)) as con, con:
        con.execute(INSERT, (SESSION_ID, "[]"))
    got = read_record(KEY)
    assert got.state == "not_read" and got.why


def test_file_that_is_not_a_database_is_not_read(factory_home):
    path = record_path(KEY)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"not a database" * 100)
    got = read_record(KEY)
    assert got.state == "not_read" and got.changed_at is not None
    assert got.why == "the record is not a database this page knows"


def test_unknown_kinds_and_fields_are_ignored(factory_home):
    make_record(
        factory_home,
        KEY,
        [item("run", v=9), item("brand-new", v=9), item("entry", goal="g", later="x")],
    )
    got = read_record(KEY)
    assert got.state == "read" and _kinds(got) == ["entry"]
    assert got.items[0].body == {"goal": "g", "later": "x"}


def test_reading_does_not_change_the_record_file(factory_home):
    path = make_record(factory_home, KEY, [item("entry")])
    before = path.read_bytes()
    read_record(KEY)
    assert path.read_bytes() == before


def test_commit_in_the_wal_is_seen_while_a_writer_stays_open(factory_home):
    path = make_record(factory_home, KEY, [item("entry")])
    assert len(cached_record(KEY).items) == 1
    main = os.stat(path)
    writer = sqlite3.connect(path)  # stays open, so nothing is checkpointed
    try:
        writer.execute(INSERT, (SESSION_ID, "{}"))
        writer.commit()
        after = os.stat(path)
        assert (after.st_size, after.st_mtime_ns) == (main.st_size, main.st_mtime_ns)
        assert len(cached_record(KEY).items) == 2
    finally:
        writer.close()


def test_unchanged_record_is_not_opened_again(factory_home, monkeypatch):
    make_record(factory_home, KEY, [item("entry")])
    cached_record(KEY)  # the first read may leave an empty -wal behind
    first = cached_record(KEY)
    monkeypatch.setattr(factory_record.sqlite3, "connect", _locked)
    assert cached_record(KEY) is first


def test_replaced_file_gives_the_new_reading_whole(factory_home):
    path = make_record(factory_home, KEY, [item("entry")])
    assert _kinds(cached_record(KEY)) == ["entry"]
    shutil.rmtree(path.parent)
    make_record(factory_home, KEY, [item("entry"), item("approved"), item("need")])
    assert _kinds(cached_record(KEY)) == ["entry", "approved", "need"]


def _locked(*args, **kwargs):
    raise sqlite3.OperationalError("database is locked")


def test_locked_record_keeps_the_last_reading(factory_home, monkeypatch):
    path = make_record(factory_home, KEY, [item("entry")])
    first = cached_record(KEY)
    with monkeypatch.context() as patch:
        patch.setattr(factory_record.sqlite3, "connect", _locked)
        os.utime(path, ns=(1, 1))
        assert cached_record(KEY) == first
    assert cached_record(KEY).changed_at != first.changed_at


def test_locked_record_never_read_is_busy(factory_home, monkeypatch):
    make_record(factory_home, KEY, [item("entry")])
    with monkeypatch.context() as patch:
        patch.setattr(factory_record.sqlite3, "connect", _locked)
        for got in (cached_record(KEY), read_record(KEY)):
            assert (got.state, got.why) == ("not_read", "busy")
    assert cached_record(KEY).state == "read"


def test_changed_at_is_the_newer_of_file_and_wal(factory_home):
    path = make_record(factory_home, KEY, [item("entry")])
    wal = path.with_name(path.name + "-wal")
    writer = sqlite3.connect(path)
    try:
        writer.execute(INSERT, (SESSION_ID, "{}"))
        writer.commit()
        os.utime(path, (1_000, 1_000))
        os.utime(wal, (2_000, 2_000))
        assert read_record(KEY).changed_at == 2_000
        os.utime(path, (3_000, 3_000))
        assert read_record(KEY).changed_at == 3_000
    finally:
        writer.close()


def test_stamp_marks_an_absent_file(tmp_path):
    path = tmp_path / "record.sqlite"
    assert stamp(path) == (None, None)
    path.write_bytes(b"abc")
    info = os.stat(path)
    assert stamp(path) == ((info.st_ino, 3, info.st_mtime_ns), None)


def test_reading_alone_does_not_move_changed_at(factory_home):
    path = make_record(factory_home, KEY, [item("entry")])
    os.utime(path, (1_000, 1_000))
    assert cached_record(KEY).changed_at == 1_000
    assert cached_record(KEY).changed_at == 1_000


def test_lock_after_a_none_reading_is_not_read(factory_home, monkeypatch):
    assert cached_record(KEY).state == "none"
    make_record(factory_home, KEY, [item("entry")])
    monkeypatch.setattr(factory_record.sqlite3, "connect", _locked)
    got = cached_record(KEY)
    assert (got.state, got.why) == ("not_read", "busy")


def test_lock_after_a_not_read_reading_says_busy(factory_home, monkeypatch):
    path = make_record(factory_home, KEY, [item("entry")], user_version=2)
    assert cached_record(KEY).state == "not_read"
    monkeypatch.setattr(factory_record.sqlite3, "connect", _locked)
    os.utime(path, ns=(1, 1))
    assert cached_record(KEY).why == "busy"


def _unopenable(*args, **kwargs):
    raise sqlite3.OperationalError("unable to open database file")


def test_passing_failure_is_tried_again(factory_home, monkeypatch):
    make_record(factory_home, KEY, [item("entry")])
    with monkeypatch.context() as patch:
        patch.setattr(factory_record.sqlite3, "connect", _unopenable)
        for got in (cached_record(KEY), read_record(KEY)):
            assert (got.state, got.why) == ("not_read", "the record could not be opened")
    assert cached_record(KEY).state == "read"


def _raising(error):
    def connect(*args, **kwargs):
        raise error

    return connect


@pytest.mark.parametrize(
    "error, why",
    [
        (sqlite3.OperationalError("database is locked"), "busy"),
        (sqlite3.OperationalError("database table is locked: item"), "busy"),
        (
            sqlite3.OperationalError("Could not decode to UTF-8 column 'line' with text 'locked'"),
            "the record could not be decoded",
        ),
        (sqlite3.OperationalError("SECRET is locked and busy"), "the record could not be opened"),
        (
            sqlite3.OperationalError("no such table: SECRET"),
            "the record is not a database this page knows",
        ),
        (sqlite3.DatabaseError("SECRET"), "the record is not a database this page knows"),
        (ValueError("SECRET"), "the record could not be decoded"),
        (OSError("SECRET"), "the record could not be opened"),
        (PermissionError(13, "Permission denied", "/SECRET"), "Permission denied"),
    ],
)
def test_the_reason_is_never_the_drivers_message(factory_home, monkeypatch, error, why):
    make_record(factory_home, KEY, [item("entry")])
    monkeypatch.setattr(factory_record.sqlite3, "connect", _raising(error))
    for got in (cached_record(KEY), read_record(KEY)):
        assert (got.state, got.why) == ("not_read", why)


def _insert(path, id="'0009'", v="1", line="''", body="'{}'"):
    with closing(sqlite3.connect(path)) as con, con:
        con.execute(
            "INSERT INTO item(id,kind,v,at,role,session,line,body) "
            f"VALUES({id},'need',{v},'2026-12-30T11:00:00.000Z','lead','s',{line},{body})"
        )


# "SECRET locked" and one byte that is not UTF-8
_UNDECODABLE = "CAST(X'534543524554206C6F636B6564FF' AS TEXT)"


@pytest.mark.parametrize(
    "row",
    [
        {"line": _UNDECODABLE},
        {"id": "X'534543524554FF'"},
        {"id": "'SECRET'", "v": "2"},
        {"id": "'SECRET'", "v": "'SECRET'"},
        {"id": "'SECRET'", "body": "'[\"SECRET\"]'"},
    ],
    ids=["undecodable", "id is no text", "newer version", "version is text", "body is a list"],
)
def test_a_row_that_cannot_be_read_never_shows_its_text(factory_home, row):
    _insert(make_record(factory_home, KEY, [item("entry")]), **row)
    got = read_record(KEY)
    assert got.state == "not_read" and got.why and "SECRET" not in got.why


def test_a_row_that_became_undecodable_does_not_keep_the_last_reading(factory_home):
    path = make_record(factory_home, KEY, [item("entry")])
    assert cached_record(KEY).state == "read"
    _insert(path, line=_UNDECODABLE)
    got = cached_record(KEY)
    assert (got.state, got.why) == ("not_read", "the record could not be decoded")


def test_a_database_with_no_item_table_is_not_one_this_page_knows(factory_home):
    path = make_record(factory_home, KEY, [])
    with closing(sqlite3.connect(path)) as con, con:
        con.execute("DROP TABLE item")
    assert read_record(KEY).why == "the record is not a database this page knows"


def test_unreadable_content_stays_cached(factory_home, monkeypatch):
    make_record(factory_home, KEY, [item("entry", v=2)])
    cached_record(KEY)  # the first read may leave an empty -wal behind
    first = cached_record(KEY)
    monkeypatch.setattr(factory_record.sqlite3, "connect", _unopenable)
    assert first.state == "not_read" and cached_record(KEY) is first
