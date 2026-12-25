"""Branches are listed in the order the session used them."""

from __future__ import annotations

from collectors import collect_agent_data
from models.agent import Agent
from models.session import Session

from .api_error_fixtures import SESSION_ID, reply_line, user_line, write_jsonl

# Enough names that a set would rarely keep them in order
BRANCHES = ["main", "fix/export", "feat/import", "docs/notes", "chore/bump", "test/queue"]


def _lines():
    lines = [user_line("u0", None, "2026-01-10T10:00:00.000Z", "go")]
    for i, branch in enumerate([*BRANCHES, BRANCHES[0]], start=1):
        line = reply_line(f"a{i}", "u0", f"2026-01-10T10:00:{i:02d}.000Z", "ok")
        lines.append({**line, "gitBranch": branch})
    lines[0]["gitBranch"] = BRANCHES[0]
    return lines


def test_session_branches_keep_first_use_order(tmp_path):
    path = tmp_path / f"{SESSION_ID}.jsonl"
    write_jsonl(path, _lines())
    assert Session.from_path(path).get_git_branches() == BRANCHES


def test_agent_branches_keep_first_use_order(tmp_path):
    path = tmp_path / "agent-a1.jsonl"
    write_jsonl(path, _lines())
    assert list(collect_agent_data(Agent.from_path(path)).git_branches) == BRANCHES
