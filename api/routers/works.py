"""
Works router: read-only view of local-agent Works.

Endpoints:
  GET /works                         each Work (a Linear parent ticket, its per-repo
                                     sub-tickets, the session leading it and one peer
                                     session per repo), with the brief, tasks, decisions
                                     and steps its record carries
  GET /works/{key}/tasks/{task_id}   the raw request and reply of one task

Works belong to local-agent (claude-communicate): it writes the records in
~/.claude/local-agents.d/works/<KEY>.json and `local-agent work --json` joins
them with branches, worktrees, PRs and peer sessions. Karma never writes
them. That command calls `gh pr list` per repo (about 6 s), so its answer is
cached; without it (an older local-agent, or none on PATH) the records are
read as they are, without the joined fields.

Sessions are matched by uuid (lead_session, peers[].session_id), never by
name, since a session can be renamed. The record's own fields are read by
services.works_record.normalize, which never raises on a bad one.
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
from typing import Any, Callable, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from config import settings
from services.works_record import normalize

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/works", tags=["works"])

CACHE_SECONDS = 120
COMMAND_TIMEOUT = 45
SESSION_CHUNK = 500


class SessionRef(BaseModel):
    """A session karma has indexed, for linking."""

    uuid: str
    project_encoded_name: Optional[str] = None
    title: Optional[str] = None


class TicketRef(BaseModel):
    """A ticket karma already knows, for linking to its page."""

    provider: str
    external_key: str


class WorkStage(BaseModel):
    """One stop on a ticket's way: where it got to, and how its time is known."""

    stage: str = ""  # branch | pr | dev | main
    at: str = ""
    at_kind: str = "reached"  # reached | first_seen | latest_commit
    # True when it is no longer on its delivery branch
    lost: bool = False


class WorkCommit(BaseModel):
    # "repo:sha:ticket", unique within a Work
    id: str = ""
    repo: str = ""
    sha: str = ""
    at: str = ""
    subject: str = ""
    ticket: str = ""
    branches: list[str] = Field(default_factory=list)
    # Set on a copy onto a delivery branch
    copied_from: str = ""
    found: str = "here"  # here | gone | rewritten | other
    raw_found: str = ""
    way: str = "none"  # output | moment | timing | none | other
    raw_way: str = ""
    # The session id, "" when there is none, and that session's name when the record gives one
    session: str = ""
    who: str = ""


class WorkSession(BaseModel):
    id: str = ""
    name: str = ""
    how: str = "other"  # lead | agent | named | took_lead | commit | other
    raw_how: str = ""
    # An agent's repo
    repo: str = ""
    replaced_at: str = ""
    reads_decisions: bool = False
    leads: bool = False
    # Copies left out
    commits: int = 0
    # How many of those are credited by timing
    timing: int = 0
    ref: Optional[SessionRef] = None


class RepoCredit(BaseModel):
    repo: str = ""
    session: str = ""
    who: str = ""
    # Copies left out
    commits: int = 0
    timing: int = 0
    last_at: str = ""


class WorkKeptBranch(BaseModel):
    """A branch the record remembers that is no longer a live branch of the ticket."""

    name: str = ""
    repo: str = ""
    pr: str = ""
    mark: str = "gone"  # gone | history | origin
    gone_at: str = ""
    stages: list[WorkStage] = Field(default_factory=list)


class DroppedTicket(BaseModel):
    key: str = ""
    repo: str = ""
    title: str = ""
    reached: str = ""


class TaskProof(BaseModel):
    """A commit the record found delivered, for a hand-back that asked for it."""

    # The id as the hand-back wrote it
    names: str = ""
    # The delivery branch it was found on
    branch: str = ""
    at: str = ""
    who: str = ""
    way: str = "none"
    session: str = ""
    raw_way: str = ""


class WorkBranch(BaseModel):
    name: str = ""
    # The registry entry the branch lives in; a linked branch can be in another repo than its ticket
    repo: str = ""
    where: str = ""
    pr: str = ""
    # True when the branch was linked to the ticket by hand rather than found by its name
    linked: bool = False
    stages: list[WorkStage] = Field(default_factory=list)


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
    # True when the Work was read but this ticket's stages are not known
    unread: bool = False
    # The furthest stage: "" | branch | pr | dev | main
    reached: str = ""
    stages: list[WorkStage] = Field(default_factory=list)
    kept_branches: list[WorkKeptBranch] = Field(default_factory=list)
    # Newest first, copies included, at most COMMITS_SHOWN; commit_count is all of them
    commits: list[WorkCommit] = Field(default_factory=list)
    commit_count: int = 0


class RoutineStep(BaseModel):
    """One step of a peer's routine; `on` and `since` say what a waiting step waits on."""

    name: str = ""
    state: str = ""
    count: int = 0
    at: str = ""
    on: str = ""
    since: str = ""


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
    # How many tasks the peer was sent, and how many it answered
    tasks: int = 0
    answered: int = 0
    # What the peer is doing now, and since when
    doing: str = ""
    since: str = ""
    routine: list[RoutineStep] = Field(default_factory=list)
    session: Optional[SessionRef] = None


class WorkBrief(BaseModel):
    """What is wrong now, and what will be true when the Work is done."""

    before: str = ""
    after: str = ""
    at: str = ""


class WorkFeed(BaseModel):
    """The repo a part hands its output to, and what that output is."""

    repo: str = ""
    label: str = ""


class WorkPart(BaseModel):
    repo: str = ""
    part: str = ""
    feeds: list[WorkFeed] = Field(default_factory=list)


class TaskExtra(BaseModel):
    """A labelled part of a reply that has no field of its own."""

    label: str = ""
    text: str = ""


class WorkTask(BaseModel):
    """One request from the lead to a peer and what came back; the raw texts are served apart."""

    id: str = ""
    repo: str = ""
    ticket: str = ""
    asked_by: str = ""
    asked_at: str = ""
    answered_at: str = ""
    title: str = ""
    goal: str = ""
    need: str = ""
    outcome: str = ""
    changed: str = ""
    tests: str = ""
    committed: str = ""
    not_verified: str = ""
    ready_for_you: str = ""
    # "TASK" or "ASK"
    tag: str = ""
    grounding: str = ""
    # The session that answered
    session: str = ""
    session_ref: Optional[SessionRef] = None
    extra: list[TaskExtra] = Field(default_factory=list)
    # Lines of the reply that leave a choice with the user
    open: list[str] = Field(default_factory=list)
    # True when local-agent cut the raw text it kept
    cut: bool = False
    has_text: bool = False
    proofs: list[TaskProof] = Field(default_factory=list)
    # Kept on the cached object for task_text(), left out of the JSON
    request: str = Field("", exclude=True)
    reply: str = Field("", exclude=True)


class WorkDecision(BaseModel):
    id: str = ""
    kind: str = "other"
    # The kind as recorded, when it is not one karma knows
    raw_kind: str = ""
    who: str = ""
    at: str = ""
    repo: str = ""
    ticket: str = ""
    task: str = ""
    files: list[str] = Field(default_factory=list)
    question: str = ""
    text: str = ""
    replaces: str = ""
    session: str = ""
    # True when local-agent read it from a transcript rather than being told
    derived: bool = False


class WorkStepRec(BaseModel):
    id: str = ""
    kind: str = "other"
    raw_kind: str = ""
    repo: str = ""
    ticket: str = ""
    to_repo: str = ""
    owner_kind: str = "other"
    owner_name: str = ""
    raw_owner: str = ""
    state: str = "other"
    raw_state: str = ""
    after: list[str] = Field(default_factory=list)
    text: str = ""
    evidence: str = ""
    # The last state change
    at: str = ""
    added_at: str = ""
    recipient: str = ""
    draft: str = ""
    # The command that approves the step, the record's approve_command
    command: str = ""
    # True when local-agent listed the step as one that can start now
    ready: bool = False


class DevLogEntry(BaseModel):
    at: str = ""
    repo: str = ""
    text: str = ""
    step: str = ""
    tool: str = ""


class TaskText(BaseModel):
    request: str = ""
    reply: str = ""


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
    brief: Optional[WorkBrief] = None
    parts: list[WorkPart] = Field(default_factory=list)
    tasks: list[WorkTask] = Field(default_factory=list)
    decisions: list[WorkDecision] = Field(default_factory=list)
    steps: list[WorkStepRec] = Field(default_factory=list)
    dev_log: list[DevLogEntry] = Field(default_factory=list)
    # False when local-agent did not say which steps are next, so no step is marked ready
    next_known: bool = False
    # What in the record could not be read
    problems: list[str] = Field(default_factory=list)
    lead_session_ref: Optional[SessionRef] = None
    # How much of the chain was read: kept (the record keeps it), older (today's record) or none
    read: str = "none"
    sessions: list[WorkSession] = Field(default_factory=list)
    unknown_commits: int = 0
    repo_credits: list[RepoCredit] = Field(default_factory=list)
    dropped: list[DroppedTicket] = Field(default_factory=list)
    # The newest commit of each repo, copies included
    repo_last: list[WorkCommit] = Field(default_factory=list)
    lead_busy: bool = False
    # None when the record does not say
    lead_reads_decisions: Optional[bool] = None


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
        ids = sorted(uuids)
        rows = []
        for start in range(0, len(ids), SESSION_CHUNK):
            chunk = ids[start : start + SESSION_CHUNK]
            marks = ",".join("?" * len(chunk))
            rows += cur.execute(
                "SELECT uuid, project_encoded_name, session_titles, session_name, initial_prompt "
                f"FROM sessions WHERE uuid IN ({marks})",
                chunk,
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


def _read_work(item: dict[str, Any], joined: bool) -> Work:
    """One Work from its record; one that cannot be read still shows, with a problem line."""
    try:
        record, problems = normalize(item, read_chain=joined)
        return Work.model_validate({**record, "problems": problems})
    except Exception as e:
        logger.warning("Works: could not read the record of %s: %s", item.get("key"), e)
        kept = {
            name: item[name]
            for name in ("closed", "opened", "lead")
            if isinstance(item.get(name), str)
        }
        url = item.get("url")
        if isinstance(url, str) and url.startswith(("http://", "https://")):
            kept["url"] = url
        own = item.get("problems")
        if not (isinstance(own, list) and all(isinstance(p, str) for p in own)):
            own = []
        return Work(
            key=str(item["key"]),
            title=str(item.get("title") or ""),
            problems=[*own, "this Work's record could not be read"],
            **kept,
        )


def build_works(raw: list[dict[str, Any]], joined: bool = True) -> list[Work]:
    # Without local-agent's joined view the chain is not read, so none of it is served
    works = [_read_work(item, joined) for item in raw if isinstance(item, dict) and item.get("key")]
    uuids = (
        {w.lead_session for w in works if w.lead_session}
        | {p.session_id for w in works for p in w.peers if p.session_id}
        | {t.session for w in works for t in w.tasks if t.session}
        | {s.id for w in works for s in w.sessions if s.id}
    )
    sessions = lookup_sessions(uuids)
    tickets = lookup_tickets({t.key.upper() for w in works for t in w.tickets if t.key})
    for w in works:
        w.lead_session_ref = sessions.get(w.lead_session)
        for p in w.peers:
            p.session = sessions.get(p.session_id)
        for s in w.sessions:
            s.ref = sessions.get(s.id)
        for task in w.tasks:
            task.session_ref = sessions.get(task.session)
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

# The wall-clock time each answer was asked for, with the answer
_cache: dict[bool, tuple[float, WorksResponse]] = {}
_lock = threading.Lock()


def _newest_record_time() -> float:
    """The latest change time of any record file, or 0 when there are none."""
    newest = 0.0
    folder = works_dir()
    if not folder.is_dir():
        return newest
    for path in folder.glob("*.json"):
        try:
            newest = max(newest, path.stat().st_mtime)
        except OSError:
            continue
    return newest


def _fresh(cached: tuple[float, WorksResponse]) -> bool:
    """An answer is stale when it is older than CACHE_SECONDS or a record changed after it."""
    asked_at = cached[0]
    return time.time() - asked_at < CACHE_SECONDS and _newest_record_time() <= asked_at


def load_works(
    include_closed: bool, refresh: bool = False, run: Optional[Runner] = None
) -> WorksResponse:
    cached = _cache.get(include_closed)
    if cached and not refresh and _fresh(cached):
        return cached[1]
    # One caller runs the slow command; the others wait and take its answer
    with _lock:
        cached = _cache.get(include_closed)
        if cached and not refresh and _fresh(cached):
            return cached[1]
        # Stamped before the slow command: a record written while it runs makes the answer stale
        asked_at = time.time()
        joined, why = fetch_joined(include_closed, run)
        response = WorksResponse(
            works=build_works(
                joined if joined is not None else read_records(include_closed),
                joined=joined is not None,
            ),
            source="local-agent" if joined is not None else "records",
            detail=why,
            fetched_at=datetime.now(timezone.utc).isoformat(),
        )
        _cache[include_closed] = (asked_at, response)
        return response


def task_text(key: str, task_id: str, run: Optional[Runner] = None) -> Optional[TaskText]:
    """The raw request and reply of one task, or None when the task or its text is not there."""
    for include_closed in (False, True):
        work = next((w for w in load_works(include_closed, run=run).works if w.key == key), None)
        if work:
            task = next((t for t in work.tasks if t.id == task_id), None)
            if task and task.has_text:
                return TaskText(request=task.request, reply=task.reply)
            return None
    return None


@router.get("", response_model=WorksResponse)
def list_works(
    include_closed: bool = Query(False, alias="all", description="Include closed Works"),
    refresh: bool = Query(False, description="Skip the cache and ask local-agent again"),
) -> WorksResponse:
    """Open Works (or all, with ?all=true), joined with branches, PRs and peers when
    local-agent can print them, and linked to the sessions and tickets karma knows."""
    return load_works(include_closed=include_closed, refresh=refresh)


@router.get("/{key}/tasks/{task_id}", response_model=TaskText)
def get_task_text(key: str, task_id: str) -> TaskText:
    """The raw request and reply of one task; the list leaves them out to stay small."""
    text = task_text(key, task_id)
    if text is None:
        raise HTTPException(status_code=404, detail="No text recorded for that task")
    return text
