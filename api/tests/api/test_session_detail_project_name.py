"""
Tests for project_display_name in GET /sessions/{uuid}.
"""

import json
import threading

import pytest
from fastapi.testclient import TestClient

from db import indexer
from db.connection import get_writer_db
from main import app

SESSION_UUID = "project-name-session-uuid"
PROJECT_DIR = "-Users-test-myproject"


@pytest.fixture
def client():
    return TestClient(app)


def _write_session(claude_base, cwds: list[str]) -> None:
    project_dir = claude_base / "projects" / PROJECT_DIR
    project_dir.mkdir(parents=True)
    lines = [
        {
            "type": "user",
            "uuid": f"msg-{i}",
            "timestamp": f"2024-01-01T10:0{i}:00Z",
            "cwd": cwd,
            "message": {"role": "user", "content": "hello"},
        }
        for i, cwd in enumerate(cwds)
    ]
    (project_dir / f"{SESSION_UUID}.jsonl").write_text(
        "".join(json.dumps(line) + "\n" for line in lines)
    )


def _display_name(client) -> str:
    response = client.get(f"/sessions/{SESSION_UUID}")
    assert response.status_code == 200
    return response.json()["project_display_name"]


def test_uses_project_folder_when_session_started_elsewhere(client, mock_claude_base):
    _write_session(mock_claude_base, ["/Users/test/other", "/Users/test/myproject"])

    assert _display_name(client) == "myproject"


def test_uses_indexed_project_path(client, mock_claude_base, monkeypatch):
    # Every cwd is a sub folder, so only the index knows the project folder
    _write_session(mock_claude_base, ["/Users/test/myproject/daily_debrief"])
    monkeypatch.setattr(indexer, "_ready", threading.Event())
    conn = get_writer_db()
    indexer.sync_all_projects(conn)
    conn.execute(
        "UPDATE sessions SET project_path = ? WHERE uuid = ?",
        ("/Users/test/myproject", SESSION_UUID),
    )
    conn.commit()

    assert _display_name(client) == "myproject"
