"""
Works router: read-only view of local-agent Works.

Endpoint:
  GET /works   each Work (a Linear parent ticket, its per-repo sub-tickets, the
               session leading it and one peer session per repo)

Works belong to local-agent (claude-communicate): it writes the records in
~/.claude/local-agents.d/works/<KEY>.json and `local-agent work --json` joins
them with branches, worktrees, PRs and peer sessions. Karma never writes
them. That command calls `gh pr list` per repo (about 6 s), so its answer is
cached; without it (an older local-agent, or none on PATH) the records are
read as they are, without the joined fields.

Sessions are matched by uuid (lead_session, peers[].session_id), never by
name, since a session can be renamed.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import sqlite3
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any, Callable, Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel, BeforeValidator, Field, model_validator

from config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/works", tags=["works"])

CACHE_SECONDS = 120
COMMAND_TIMEOUT = 45


class SessionRef(BaseModel):
    """A session karma has indexed, for linking."""

    uuid: str
    project_encoded_name: Optional[str] = None
    title: Optional[str] = None


class TicketRef(BaseModel):
    """A ticket karma already knows, for linking to its page."""

    provider: str
    external_key: str


class WorkBranch(BaseModel):
    name: str = ""
    # The registry entry the branch lives in; a linked branch can be in another repo than its ticket
    repo: str = ""
    where: str = ""
    pr: str = ""
    # True when the branch was linked to the ticket by hand rather than found by its name
    linked: bool = False


class WorkLink(BaseModel):
    """A branch linked to a ticket by hand."""

    repo: str = ""
    branch: str = ""


class WorkTicket(BaseModel):
    key: str
    repo: str = ""
    title: str = ""
    status: str = ""
    branches: list[WorkBranch] = Field(default_factory=list)
    links: list[WorkLink] = Field(default_factory=list)
    karma_ticket: Optional[TicketRef] = None


# Fields added in later local-agent versions; a null reads as empty
Count = Annotated[int, BeforeValidator(lambda v: v or 0)]
Text = Annotated[str, BeforeValidator(lambda v: v or "")]


class WorkStep(BaseModel):
    """One of the seven steps every peer's work moves through: asked, look, change, test, push, prove, reply."""

    name: Text = ""
    # done | skipped | active | waiting | pending
    state: Text = ""
    count: Count = 0
    at: Text = ""
    # A waiting step: what it waits on (build, deploy, run, checks or timer) and since when
    on: Text = ""
    since: Text = ""


class WorkPeer(BaseModel):
    repo: str = ""
    name: str = ""
    bg_id: str = ""
    session_id: str = ""
    state: str = ""
    needs: str = ""
    # The last [ASK] or [TASK] another session sent this peer, and its reply; empty when there is none
    asked: str = ""
    asked_by: str = ""
    asked_at: str = ""
    replied: str = ""
    replied_at: str = ""
    # Claude Code's one-line note on the session, and what its last reply left for the user
    doing: Text = ""
    ready_for_you: Text = ""
    # Requests still unanswered besides the one shown
    waiting: Count = 0
    # None from a local-agent older than 0.14; empty when the peer has no request
    steps: Optional[list[WorkStep]] = None
    tasks: Count = 0
    answered: Count = 0
    # When the peer entered its current state
    since: Text = ""
    # The whole text of the request shown and of its reply; `asked` and `replied` are their first lines
    request: Text = ""
    reply: Text = ""
    session: Optional[SessionRef] = None

    @model_validator(mode="before")
    @classmethod
    def _whole_text(cls, data: Any) -> Any:
        """local-agent 0.14 sends whole texts only in `exchanges`, a peer's recent requests; take the shown one's."""
        if not isinstance(data, dict) or data.get("request") or not data.get("asked"):
            return data
        shown = next(
            (
                e
                for e in data.get("exchanges") or []
                if isinstance(e, dict)
                and e.get("asked_at") == data.get("asked_at")
                and e.get("asked") == data.get("asked")
            ),
            None,
        )
        if shown is None:
            return data
        return {**data, "request": shown.get("request"), "reply": shown.get("reply")}


class Work(BaseModel):
    key: str
    title: str = ""
    url: str = ""
    lead: str = ""
    lead_session: str = ""
    lead_state: Optional[str] = None
    opened: str = ""
    closed: str = ""
    tickets: list[WorkTicket] = Field(default_factory=list)
    peers: list[WorkPeer] = Field(default_factory=list)
    # What local-agent could not read for this Work, one line each
    problems: list[str] = Field(default_factory=list)
    lead_session_ref: Optional[SessionRef] = None


class WorksResponse(BaseModel):
    works: list[Work]
    # "local-agent" when the joined view came back, "records" when only the files were read
    source: str
    detail: Optional[str] = None
    fetched_at: str


# --------------------------------------------------------------------------
# Reading Works
# --------------------------------------------------------------------------


def works_dir() -> Path:
    return settings.claude_base / "local-agents.d" / "works"


def local_agent_bin() -> Optional[str]:
    """The launchd-started API may not have ~/.local/bin on PATH, where uv installs it."""
    found = shutil.which("local-agent")
    if found:
        return found
    fallback = Path.home() / ".local" / "bin" / "local-agent"
    return str(fallback) if fallback.exists() else None


Runner = Callable[[list[str]], subprocess.CompletedProcess]


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd, capture_output=True, text=True, timeout=COMMAND_TIMEOUT, env=os.environ.copy()
    )


def read_records(include_closed: bool) -> list[dict[str, Any]]:
    """The raw Work records, skipping any file that does not parse."""
    folder = works_dir()
    if not folder.is_dir():
        return []
    records = []
    for path in sorted(folder.glob("*.json")):
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError) as e:
            logger.warning("Skipping unreadable Work record %s: %s", path, e)
            continue
        if not isinstance(data, dict) or not data.get("key"):
            continue
        if data.get("closed") and not include_closed:
            continue
        records.append(data)
    return records


def fetch_joined(
    include_closed: bool, run: Optional[Runner] = None
) -> tuple[Optional[list], Optional[str]]:
    """`local-agent work --json`, or (None, why) when it is missing or cannot answer."""
    binary = local_agent_bin()
    if not binary:
        return None, "local-agent is not installed, so branches, PRs and peers are not shown."
    cmd = [binary, "work", "--json"] + (["--all"] if include_closed else [])
    try:
        proc = (run or _run)(cmd)
    except subprocess.TimeoutExpired:
        return (
            None,
            f"local-agent work --json took over {COMMAND_TIMEOUT}s; showing the records only.",
        )
    except OSError as e:
        return None, f"Could not run local-agent: {e}"
    if proc.returncode != 0:
        if "unrecognized arguments" in (proc.stderr or ""):
            return None, (
                "This local-agent cannot print Works as JSON yet, so branches, PRs and peers "
                "are not shown. Update it to see them."
            )
        return None, f"local-agent work --json failed: {(proc.stderr or '').strip()[:200]}"
    try:
        data = json.loads(proc.stdout or "[]")
    except ValueError:
        return None, "local-agent work --json did not print JSON; showing the records only."
    if isinstance(data, dict):
        data = data.get("works", [])
    return (data if isinstance(data, list) else []), None


# --------------------------------------------------------------------------
# Linking to what karma knows
# --------------------------------------------------------------------------


def _session_title(row: sqlite3.Row) -> Optional[str]:
    titles = row["session_titles"]
    if titles:
        try:
            parsed = json.loads(titles)
            if parsed:
                return str(parsed[0])
        except ValueError:
            pass
    if row["session_name"]:
        return row["session_name"]
    prompt = (row["initial_prompt"] or "").strip()
    return prompt.splitlines()[0][:120] if prompt else None


def lookup_sessions(uuids: set[str]) -> dict[str, SessionRef]:
    if not uuids:
        return {}
    try:
        from db.connection import create_read_connection

        conn = create_read_connection()
    except (ImportError, sqlite3.Error) as e:
        logger.debug("Works: no session index to link against: %s", e)
        return {}
    try:
        cur = conn.cursor()
        cur.row_factory = sqlite3.Row
        marks = ",".join("?" * len(uuids))
        rows = cur.execute(
            "SELECT uuid, project_encoded_name, session_titles, session_name, initial_prompt "
            f"FROM sessions WHERE uuid IN ({marks})",
            sorted(uuids),
        ).fetchall()
    except sqlite3.Error as e:
        logger.debug("Works: session lookup failed: %s", e)
        return {}
    finally:
        conn.close()
    return {
        r["uuid"]: SessionRef(
            uuid=r["uuid"],
            project_encoded_name=r["project_encoded_name"],
            title=_session_title(r),
        )
        for r in rows
    }


def lookup_tickets(keys: set[str]) -> dict[str, TicketRef]:
    """Tickets karma has seen, keyed by upper-case key; GitHub keys never collide with ENG-123."""
    if not keys:
        return {}
    try:
        from db.connection import create_read_connection

        conn = create_read_connection()
    except (ImportError, sqlite3.Error):
        return {}
    try:
        marks = ",".join("?" * len(keys))
        rows = conn.execute(
            f"SELECT provider, external_key FROM tickets WHERE UPPER(external_key) IN ({marks})",
            sorted(keys),
        ).fetchall()
    except sqlite3.Error:
        return {}
    finally:
        conn.close()
    return {key.upper(): TicketRef(provider=provider, external_key=key) for provider, key in rows}


def build_works(raw: list[dict[str, Any]]) -> list[Work]:
    works = [
        Work.model_validate(item) for item in raw if isinstance(item, dict) and item.get("key")
    ]
    uuids = {w.lead_session for w in works if w.lead_session} | {
        p.session_id for w in works for p in w.peers if p.session_id
    }
    sessions = lookup_sessions(uuids)
    tickets = lookup_tickets({t.key.upper() for w in works for t in w.tickets if t.key})
    for w in works:
        w.lead_session_ref = sessions.get(w.lead_session)
        for p in w.peers:
            p.session = sessions.get(p.session_id)
        for t in w.tickets:
            t.karma_ticket = tickets.get(t.key.upper())
    # Open Works first, newest first
    open_works = sorted(
        [w for w in works if not w.closed], key=lambda w: (w.opened, w.key), reverse=True
    )
    closed_works = sorted(
        [w for w in works if w.closed], key=lambda w: (w.closed, w.key), reverse=True
    )
    return open_works + closed_works


# --------------------------------------------------------------------------
# Cache and endpoint
# --------------------------------------------------------------------------

_cache: dict[bool, tuple[float, WorksResponse]] = {}
_lock = threading.Lock()


def load_works(
    include_closed: bool, refresh: bool = False, run: Optional[Runner] = None
) -> WorksResponse:
    now = time.monotonic()
    cached = _cache.get(include_closed)
    if cached and not refresh and now - cached[0] < CACHE_SECONDS:
        return cached[1]
    # One caller runs the slow command; the others wait and take its answer
    with _lock:
        cached = _cache.get(include_closed)
        if cached and not refresh and time.monotonic() - cached[0] < CACHE_SECONDS:
            return cached[1]
        joined, why = fetch_joined(include_closed, run)
        response = WorksResponse(
            works=build_works(joined if joined is not None else read_records(include_closed)),
            source="local-agent" if joined is not None else "records",
            detail=why,
            fetched_at=datetime.now(timezone.utc).isoformat(),
        )
        _cache[include_closed] = (time.monotonic(), response)
        return response


@router.get("", response_model=WorksResponse)
def list_works(
    include_closed: bool = Query(False, alias="all", description="Include closed Works"),
    refresh: bool = Query(False, description="Skip the cache and ask local-agent again"),
) -> WorksResponse:
    """Open Works (or all, with ?all=true), joined with branches, PRs and peers when
    local-agent can print them, and linked to the sessions and tickets karma knows."""
    return load_works(include_closed=include_closed, refresh=refresh)
