"""Only the Karma dashboard may write or delete agents and skills."""

import pytest
from fastapi.testclient import TestClient

from main import app

DASHBOARD = "http://localhost:5180"
GOOD = {"origin": DASHBOARD, "x-karma-dashboard": "1"}
WRITE_AGENT = ("POST", "/agents/helper", {"json": {"content": "new"}})
DELETE_AGENT = ("DELETE", "/agents/helper", {})
WRITE_SKILL = ("POST", "/skills/content", {"json": {"path": "tidy/SKILL.md", "content": "new"}})
DELETE_SKILL = ("DELETE", "/skills/content", {"params": {"path": "tidy/SKILL.md"}})


@pytest.fixture
def files(mock_claude_base):
    agent = mock_claude_base / "agents" / "helper.md"
    skill = mock_claude_base / "skills" / "tidy" / "SKILL.md"
    for path in (agent, skill):
        path.parent.mkdir(parents=True)
        path.write_text("old")
    return {"agent": agent, "skill": skill}


@pytest.mark.parametrize("operation", [WRITE_AGENT, DELETE_AGENT, WRITE_SKILL, DELETE_SKILL])
@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"x-karma-dashboard": "1"},
        {"origin": "http://localhost:3000", "x-karma-dashboard": "1"},
        {"origin": DASHBOARD},
    ],
)
def test_another_caller_changes_nothing(files, operation, headers):
    method, url, kwargs = operation
    response = TestClient(app).request(method, url, headers=headers, **kwargs)
    assert response.status_code == 403
    assert [path.read_text() for path in files.values()] == ["old", "old"]


def test_the_dashboard_may_write_and_delete(files):
    client = TestClient(app, headers=GOOD)
    for write, delete, path in (
        (WRITE_AGENT, DELETE_AGENT, files["agent"]),
        (WRITE_SKILL, DELETE_SKILL, files["skill"]),
    ):
        method, url, kwargs = write
        assert client.request(method, url, **kwargs).is_success
        assert path.read_text() == "new"
        method, url, kwargs = delete
        assert client.request(method, url, **kwargs).status_code == 204
        assert not path.exists()
