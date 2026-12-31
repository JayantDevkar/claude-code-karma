"""Asks the factory's commands in background threads, and serves the last answers with their age."""

from __future__ import annotations

import json
import logging
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic
from typing import Any, Callable, Iterable, Optional

from services import factory_cli, factory_record
from services.factory_join import build_view
from services.factory_models import FactoryView, Inputs, Reading, Sourced
from services.factory_unread import open_works

logger = logging.getLogger(__name__)

MANAGER_NOTES = Path.home() / ".claude" / "local-agents.d" / "manager" / "raised.md"
NOTES_MAX_BYTES = 200_000
FIRST_BOARD_WAIT = 5.0
# Under the page's 10 s between polls, so that each poll finds the source due
BOARD_TTL = 8.0
BOARD_LIMIT = 30.0
MANAGER_TTL = 8.0
MANAGER_LIMIT = 10.0
# 0 and 3: a manager session runs; 7: none does; any other exit is no answer
MANAGER_ANSWERS = (0, 3, 7)

_CORE = ("board", "manager")


def _now() -> datetime:
    return datetime.now(timezone.utc)


class SourceFailed(Exception):
    """A source gave no usable answer; the text says why."""


class Source:
    """One command's last answer, when its run began, and why the last try failed."""

    def __init__(self, name: str, key: str, ttl: float, fetch: Callable[[], Any]):
        self.name = name
        self.key = key
        self.ttl = ttl
        self.first_done = threading.Event()
        self._fetch = fetch
        self._lock = threading.Lock()
        self._said = Sourced()
        self._tried_at: Optional[datetime] = None
        self._took = 0.0
        self._refreshing = False
        self._run: Optional[Future] = None

    def read(self) -> Sourced:
        with self._lock:
            return self._said

    def tried(self) -> bool:
        with self._lock:
            return self._tried_at is not None

    def due(self) -> bool:
        with self._lock:
            return self._due()

    def running(self) -> bool:
        with self._lock:
            return self._running()

    def _due(self) -> bool:
        if self._tried_at is None:
            return True
        age = (_now() - self._tried_at).total_seconds()
        return age < 0 or age > max(self.ttl, 2 * self._took)

    def _running(self) -> bool:
        return self._refreshing or (self._run is not None and not self._run.done())

    def start(self, pool: ThreadPoolExecutor) -> Optional[Future]:
        """The run under way, else a new one when due; None when there is neither."""
        with self._lock:
            if self._running():
                return self._run
            if not self._due():
                return None
            try:
                self._run = pool.submit(self.refresh)
            except RuntimeError:  # the pool is shut down
                return None
            return self._run

    def refresh(self) -> None:
        """Runs the command once; returns at once while another run is under way."""
        with self._lock:
            if self._refreshing:
                return
            self._refreshing = True
            began = self._tried_at = _now()
        started = monotonic()
        value, why = None, ""
        try:
            value = self._fetch()
        except SourceFailed as error:
            why = str(error) or "failed"
        except BaseException as error:
            why = f"could not be read: {type(error).__name__}"
            if not isinstance(error, Exception):
                raise
            logger.warning("Factory source %s could not be read: %s", self.name, error)
        finally:
            with self._lock:
                if why:
                    self._said = self._said.model_copy(update={"why": why})
                else:
                    self._said = Sourced(value=value, good_at=began)
                self._took = monotonic() - started
                self._refreshing = False
            self.first_done.set()


def _pool(name: str) -> ThreadPoolExecutor:
    return ThreadPoolExecutor(2, thread_name_prefix=f"factory-{name}")


_sources: dict[tuple[str, str], Source] = {}
_lock = threading.Lock()
core = _pool("core")
extra = _pool("extra")


def source(name: str, key: str, ttl: float, fetch: Callable[[], Any]) -> Source:
    with _lock:
        return _sources.setdefault((name, key), Source(name, key, ttl, fetch))


def kick(src: Source) -> Optional[Future]:
    """Refreshes a due source in the background and never waits for it."""
    return src.start(core if src.name in _CORE else extra)


def kick_all(sources: Iterable[Source]) -> None:
    """A source never tried goes before one that already has an answer to serve."""
    for src in sorted(sources, key=Source.tried):
        kick(src)


def _drop_unwanted(wanted: list[Source]) -> None:
    with _lock:
        for at, src in list(_sources.items()):
            if src.key and src not in wanted and not src.running():
                del _sources[at]


def _ask(args: list[str], limit: float) -> factory_cli.Ran:
    binary = factory_cli.find_bin("factory")
    if not binary:
        raise SourceFailed("not installed")
    return factory_cli.run([binary, *args], limit)


def _fetch_board() -> dict:
    ran = _ask(["board", "--json"], BOARD_LIMIT)
    if not ran.ok:
        raise SourceFailed(ran.why)
    try:
        board = json.loads(ran.out)
    except (ValueError, RecursionError):
        board = None
    if not isinstance(board, dict):
        raise SourceFailed("did not print a JSON object")
    return board


def _fetch_manager() -> factory_cli.Ran:
    ran = _ask(["manager", "--find"], MANAGER_LIMIT)
    # A run cut at its limit can still carry an exit code that looks like an answer
    if ran.code not in MANAGER_ANSWERS or ran.why not in ("", f"exited {ran.code}"):
        raise SourceFailed(ran.why)
    return ran


def _manager_notes() -> Optional[str]:
    try:
        if not MANAGER_NOTES.is_file():
            return None
        with open(MANAGER_NOTES, "rb") as notes:
            return notes.read(NOTES_MAX_BYTES).decode("utf-8", "replace")
    except OSError:
        return None


def _record(key: str) -> Reading:
    try:
        return factory_record.cached_record(key.upper())
    except Exception as error:
        logger.warning("Factory record of %s could not be read: %s", key, error)
        return Reading(state="not_read", why=f"could not be read: {type(error).__name__}")


def _inputs(now: Optional[datetime], **given: Any) -> Inputs:
    """Dated here, after the sources are read, so none of them is newer than the view."""
    empty = {
        "installed": True,
        "board": Sourced(),
        "manager_find": Sourced(),
        "manager_notes": None,
        "records": {},
        "diaries": {},
        "hosts": {},
        "reading": [],
    }
    return Inputs(**{**empty, **given}, now=now or _now())


def _gather(now: Optional[datetime]) -> tuple[Inputs, list[Source]]:
    """What the view is built from, and the sources it wanted."""
    if not factory_cli.find_bin("factory"):
        return _inputs(now, installed=False), []
    board = source("board", "", BOARD_TTL, _fetch_board)
    manager = source("manager", "", MANAGER_TTL, _fetch_manager)
    wanted = [board, manager]
    kick_all(wanted)
    # With no run under way, as after a shutdown, there is nothing to wait for
    answered = board.first_done.wait(FIRST_BOARD_WAIT if board.running() else 0)
    found = board.read()
    inp = _inputs(
        now,
        board=found,
        manager_find=manager.read(),
        manager_notes=_manager_notes(),
        reading=[] if answered or found.value is not None else ["board"],
    )
    # Under the board's own spelling of the key, which is how the join looks it up
    records = {one["key"]: _record(one["key"]) for one in open_works(inp)[0]}
    return inp.model_copy(update={"records": records}), wanted


def current_view(now: Optional[datetime] = None) -> FactoryView:
    """The view from what is cached; it never raises, and waits only for the first board."""
    try:
        inp, wanted = _gather(now)
        view = build_view(inp)
        _drop_unwanted(wanted)
        return view
    except Exception as error:
        logger.exception("The factory view's sources could not be asked")
        why = f"the sources could not be asked: {type(error).__name__}"
        return build_view(_inputs(now, board=Sourced(why=why)))


def shutdown() -> None:
    """Stops the pools and the commands they run; later requests are served from the cache."""
    for pool in (core, extra):
        pool.shutdown(wait=False, cancel_futures=True)
    factory_cli.kill_children()


def reset() -> None:
    """Back to a fresh start, for tests: it waits for the runs under way to end."""
    global core, extra
    shutdown()
    for pool in (core, extra):
        pool.shutdown(wait=True)
    with _lock:
        _sources.clear()
        core, extra = _pool("core"), _pool("extra")
    factory_record.reset()
