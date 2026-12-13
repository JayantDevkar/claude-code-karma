"""Tool calls still running in a live session, read from the tail of its transcript.

A long tool call or foreground subagent writes no hook event between its start
and its PostToolUse, so the hook state alone can't tell working from idle. Claude
Code appends an ``assistant`` line holding a ``tool_use`` block when a call is
issued and a ``user`` line holding the matching ``tool_result`` block when it
finishes; a ``tool_use`` without a later ``tool_result`` is still running.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from models.bounded_cache import BoundedCache, BoundedCacheConfig
from services.live_phrases import PendingCall, call_kind, phrase_for

logger = logging.getLogger(__name__)

# A pending call sits near the end; parallel results before it can be large
TAIL_BYTES = 1_000_000

# transcript path -> (st_mtime_ns, st_size, pending calls)
_pending_cache: BoundedCache[tuple[int, int, list[PendingCall]]] = BoundedCache(
    BoundedCacheConfig(max_size=200, ttl_seconds=3600)
)


def _scan_pending(path: Path, size: int) -> list[PendingCall]:
    """tool_use blocks in the last TAIL_BYTES of ``path`` with no later tool_result, as phrases."""
    pending: dict[str, tuple[str, Any]] = {}
    with open(path, "rb") as f:
        if size > TAIL_BYTES:
            f.seek(size - TAIL_BYTES)
            f.readline()
        for line in f:
            if b'"tool_use"' not in line and b'"tool_result"' not in line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if not isinstance(entry, dict) or entry.get("type") not in ("assistant", "user"):
                continue
            message = entry.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            if not isinstance(content, list):
                continue
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    tool_id = block.get("id")
                    if tool_id and isinstance(tool_id, str):
                        name = block.get("name")
                        pending[tool_id] = (
                            name if isinstance(name, str) else "",
                            block.get("input"),
                        )
                elif block.get("type") == "tool_result":
                    tool_id = block.get("tool_use_id")
                    if isinstance(tool_id, str):
                        pending.pop(tool_id, None)
    return [
        PendingCall(
            name=name, kind=call_kind(name, tool_input), phrase=phrase_for(name, tool_input)
        )
        for name, tool_input in pending.values()
    ]


def pending_calls(transcript_path: str | Path | None) -> list[PendingCall] | None:
    """Tool calls issued but not yet answered, in file order, each with a short safe phrase.

    Looks only at the last TAIL_BYTES of the transcript. Returns None when the
    file is missing or unreadable, and [] when it is readable with nothing pending.
    """
    if not transcript_path:
        return None
    path = Path(transcript_path)
    try:
        st = path.stat()
    except OSError:
        return None
    cached = _pending_cache.get(str(path))
    if cached is not None and cached[:2] == (st.st_mtime_ns, st.st_size):
        return list(cached[2])
    try:
        calls = _scan_pending(path, st.st_size)
    except OSError as e:
        logger.debug("Could not read transcript %s: %s", path, e)
        return None
    _pending_cache[str(path)] = (st.st_mtime_ns, st.st_size, calls)
    return list(calls)


def pending_tool_names(transcript_path: str | Path | None) -> list[str] | None:
    """Names of tool calls issued but not yet answered, in file order (None when unreadable)."""
    calls = pending_calls(transcript_path)
    return None if calls is None else [call.name for call in calls]


def subagent_transcript_path(transcript_path: str, agent_id: str) -> Path:
    """Transcript of subagent ``agent_id`` for the session whose transcript is ``transcript_path``."""
    return Path(transcript_path).with_suffix("") / "subagents" / f"agent-{agent_id}.jsonl"
