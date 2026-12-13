"""What each live session of a Work is doing or waiting on, as short phrases and nothing else."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Literal, Optional

from pydantic import BaseModel, ConfigDict

from models.live_session import LiveSessionState, SubagentState, SubagentStatus
from services.agent_registry import read_agent_meta
from services.live_phrases import MAX_PHRASE, PendingCall, stored_call_wait, waiting_kind
from services.live_transcript import pending_calls, subagent_transcript_path

logger = logging.getLogger(__name__)

FINISHED_FOR = timedelta(minutes=15)
FINISHED_SHOWN = 3
# Calls that only mean "something else is running", never what a session waits on or does
_NOT_THE_WORDS = frozenset({"agent", "shell_bg"})
_RANK = {"question": 0, "plan": 1}


class AgentActivity(BaseModel):
    model_config = ConfigDict(frozen=True)

    agent_id: str
    name: str = ""
    type: str = ""
    description: str = ""
    status: str
    started_at: str = ""
    completed_at: str = ""
    doing: str = ""


class WaitingFor(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal["question", "plan", "permission"]
    text: str = ""


class SessionActivity(BaseModel):
    model_config = ConfigDict(frozen=True)

    session_id: str
    status: str
    updated_at: str = ""
    waiting: Optional[WaitingFor] = None
    doing: str = ""
    agents: list[AgentActivity] = []


class WorkActivity(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    at: str = ""
    sessions: list[SessionActivity] = []


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _iso(moment: Optional[datetime]) -> str:
    return _aware(moment).isoformat() if moment else ""


def _words(text: Optional[str]) -> str:
    """One line of plain text, cut to a phrase's length."""
    return " ".join(text.split())[:MAX_PHRASE] if isinstance(text, str) else ""


def _calls_at(path: str | Path | None) -> list[PendingCall]:
    """Pending calls in one transcript; none when it cannot be read."""
    try:
        return list(pending_calls(path) or [])
    except Exception as e:  # a transcript must never fail the answer
        logger.debug("Could not read pending calls from %s: %s", path, e)
        return []


def _agent_paths(state: LiveSessionState, agent: SubagentState) -> Optional[tuple[Path, Path]]:
    """An agent's transcript and the meta file beside it; None when no such path can be made."""
    try:
        transcript = (
            Path(agent.transcript_path)
            if agent.transcript_path
            else subagent_transcript_path(state.transcript_path, agent.agent_id)
        )
        return transcript, transcript.with_suffix(".meta.json")
    except ValueError:  # a path with no file name, such as "/"
        return None


def _doing(calls: list[PendingCall]) -> str:
    return next((c.phrase for c in reversed(calls) if c.kind not in _NOT_THE_WORDS), "")


def _waiting(calls: list[PendingCall], permission_mode: object = None) -> WaitingFor:
    """What a waiting session is stopped on: a question, else a plan, else a permission."""
    candidates = [c for c in calls if c.kind not in _NOT_THE_WORDS]
    match = min(candidates, key=lambda c: _RANK.get(c.kind, 2), default=None)
    kind = waiting_kind(candidates, permission_mode)
    # A running tool's phrase is the words only for a permission, never for a dialog
    if match is None or (kind != "permission" and match.kind != kind):
        return WaitingFor(kind=kind)
    return WaitingFor(kind=kind, text=match.phrase)


def _waiting_on(state: LiveSessionState, calls: list[PendingCall]) -> WaitingFor:
    """The call the hook recorded when the record itself waits, else what the transcripts hold."""
    stored = stored_call_wait(state.state, state.pending_call)
    if stored:
        return WaitingFor(kind=stored[0], text=stored[1])
    return _waiting(calls, state.permission_mode)


def _shown_agents(state: LiveSessionState, now: datetime) -> list[SubagentState]:
    """Every running agent, then up to three that finished in the last quarter hour, newest first."""
    agents = list(state.subagents.values())
    running = [a for a in agents if a.status == SubagentStatus.RUNNING]
    since = now - FINISHED_FOR
    finished = [
        a
        for a in agents
        if a.status != SubagentStatus.RUNNING and a.completed_at and _aware(a.completed_at) >= since
    ]
    finished.sort(key=lambda a: _aware(a.completed_at), reverse=True)
    return running + finished[:FINISHED_SHOWN]


def _agent_activity(
    state: LiveSessionState, agent: SubagentState
) -> tuple[AgentActivity, list[PendingCall]]:
    paths = _agent_paths(state, agent)
    info = read_agent_meta(paths[1]) if paths else None
    running = agent.status == SubagentStatus.RUNNING
    calls = _calls_at(paths[0]) if paths and running else []
    shown = AgentActivity(
        agent_id=agent.agent_id,
        name=_words(info.name if info else None),
        type=_words(agent.agent_type),
        description=_words(info.description if info else None),
        status=agent.status.value,
        started_at=_iso(agent.started_at),
        completed_at=_iso(agent.completed_at),
        doing=_doing(calls),
    )
    return shown, calls


def _activity(state: LiveSessionState, status: str, now: datetime) -> SessionActivity:
    agents: list[AgentActivity] = []
    agent_calls: list[PendingCall] = []
    for agent in _shown_agents(state, now):
        shown, calls = _agent_activity(state, agent)
        agents.append(shown)
        agent_calls += calls
    own = _calls_at(state.transcript_path)
    return SessionActivity(
        session_id=state.session_id,
        status=status,
        updated_at=_iso(state.updated_at),
        waiting=_waiting_on(state, agent_calls + own) if status == "waiting" else None,
        doing=_doing(own),
        agents=agents,
    )


def _best(
    candidates: list[LiveSessionState], status_of: Callable[[LiveSessionState], str]
) -> tuple[LiveSessionState, str]:
    """Of several live files for one session, one that has not ended, then the latest."""
    scored = [(status_of(state), state) for state in candidates]
    status, state = max(scored, key=lambda s: (s[0] != "ended", _aware(s[1].updated_at)))
    return state, status


def session_activity(
    session_ids: list[str],
    states: list[LiveSessionState],
    status_of: Callable[[LiveSessionState], str],
) -> list[SessionActivity]:
    """The words for each of these sessions that has a live file, in the order given."""
    by_id: dict[str, list[LiveSessionState]] = {}
    for state in states:
        by_id.setdefault(state.session_id, []).append(state)
    now = datetime.now(timezone.utc)
    answered: list[SessionActivity] = []
    for session_id in dict.fromkeys(session_ids):
        if session_id not in by_id:
            continue
        try:
            state, status = _best(by_id[session_id], status_of)
            answered.append(_activity(state, status, now))
        except Exception as e:  # one session that cannot be read must not hide the others
            logger.warning("Could not read the activity of session %s: %s", session_id, e)
    return answered
