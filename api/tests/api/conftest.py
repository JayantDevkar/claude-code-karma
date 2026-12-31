"""
Pytest configuration for API tests.

Sets up proper Python paths for importing the API modules.
"""

import sys
from pathlib import Path

import pytest

# Get paths
tests_dir = Path(__file__).parent
api_dir = tests_dir.parent
apps_dir = api_dir.parent
root_dir = apps_dir.parent

# Add the apps directory (so 'api' can be imported as a package)
# Add the root directory (so 'models' can be imported)
# The order matters - insert in reverse order of priority
sys.path.insert(0, str(root_dir))
sys.path.insert(0, str(apps_dir))
sys.path.insert(0, str(api_dir))


@pytest.fixture(autouse=True)
def _isolate_claude_base(tmp_path_factory, monkeypatch):
    """Point settings.claude_base at an empty dir so no API test reads the real ~/.claude."""
    from config import settings

    # No projects/ subdir, so an accidental sync_all_projects() returns early as it does on CI.
    monkeypatch.setattr(settings, "claude_base", tmp_path_factory.mktemp("claude_base"))


@pytest.fixture(autouse=True)
def _isolate_karma_base(tmp_path_factory, monkeypatch):
    """Redirect karma_base (title cache, metadata.db) to a temp dir and drop any writer connection."""
    from config import Settings
    from db import connection

    karma_dir = tmp_path_factory.mktemp("karma_base")
    monkeypatch.setattr(Settings, "karma_base", property(lambda self: karma_dir))
    connection._writer = None
    yield
    if connection._writer is not None:
        connection._writer.close()
    connection._writer = None


@pytest.fixture(autouse=True)
def _isolate_live_sessions(tmp_path_factory, monkeypatch):
    """Redirect the live-sessions directory, so a cleanup route never deletes real state files."""
    from models import live_session
    from services import live_session_store

    live_dir = tmp_path_factory.mktemp("live_sessions")
    monkeypatch.setattr(live_session, "get_live_sessions_dir", lambda: live_dir)
    monkeypatch.setattr(live_session_store, "get_live_sessions_dir", lambda: live_dir)


@pytest.fixture(autouse=True)
def _allow_the_test_client_host(monkeypatch):
    """TestClient addresses the app as "testserver"."""
    from config import settings

    monkeypatch.setattr(settings, "allowed_hosts", ["testserver"])


@pytest.fixture
def mock_claude_base(tmp_path, monkeypatch):
    """
    Fixture that redirects settings.claude_base to a temp directory.

    Creates the necessary directory structure and patches settings.
    Returns the temp .claude directory path.
    """
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir(parents=True, exist_ok=True)
    (claude_dir / "projects").mkdir(exist_ok=True)

    from config import settings

    monkeypatch.setattr(settings, "claude_base", claude_dir)

    return claude_dir
