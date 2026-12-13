"""Unit tests for services.terminal_launch (osascript calls mocked)."""

from __future__ import annotations

import re
import shlex
import sys
from pathlib import Path

_api_dir = Path(__file__).resolve().parent.parent
if str(_api_dir) not in sys.path:
    sys.path.insert(0, str(_api_dir))

import pytest

import services.terminal_launch as tl

UUID = "aaaaaaaa-1111-2222-3333-444444444444"


def test_build_command_quotes_path():
    cmd = tl._build_command("/Users/me/my repo", UUID)
    assert cmd == f"cd '/Users/me/my repo' && claude --resume {UUID}"


def test_build_command_quotes_hostile_path():
    cmd = tl._build_command("/tmp/a'; rm -rf ~", UUID)
    # shlex.quote must neutralize the embedded quote — no bare `; rm` remains.
    assert "; rm" not in cmd.replace("'; rm", "")
    assert cmd.startswith("cd ")


def test_non_darwin_is_honest(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    result = tl.launch_resume_in_terminal("/tmp", UUID)
    assert result["launched"] is False
    assert "macOS" in result["detail"]


def test_iterm_hint_uses_iterm_when_running(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(tl, "_app_is_running", lambda target: True)
    scripts = []
    monkeypatch.setattr(tl, "_osascript", lambda script: scripts.append(script) or None)

    result = tl.launch_resume_in_terminal("/tmp/repo", UUID, term_program="iTerm.app")
    assert result["launched"] is True
    assert result["method"] == "iterm-tab"
    assert 'tell application "iTerm2"' in scripts[0]
    assert f"claude --resume {UUID}" in scripts[0]


def test_iterm_hint_falls_back_when_not_running(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(tl, "_app_is_running", lambda target: False)
    scripts = []
    monkeypatch.setattr(tl, "_osascript", lambda script: scripts.append(script) or None)

    result = tl.launch_resume_in_terminal("/tmp/repo", UUID, term_program="iTerm.app")
    assert result["launched"] is True
    assert result["method"] == "terminal-window"
    assert 'tell application "Terminal"' in scripts[0]


def test_default_is_terminal_app(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    scripts = []
    monkeypatch.setattr(tl, "_osascript", lambda script: scripts.append(script) or None)

    result = tl.launch_resume_in_terminal("/tmp/repo", UUID, term_program="Apple_Terminal")
    assert result["launched"] is True
    assert result["method"] == "terminal-window"


def test_osascript_failure_is_honest(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(tl, "_osascript", lambda script: "execution error: not allowed (-1743)")

    result = tl.launch_resume_in_terminal("/tmp/repo", UUID)
    assert result["launched"] is False
    assert "-1743" in result["detail"]


# ---------------------------------------------------------------------------
# launch_continue_in_terminal
# ---------------------------------------------------------------------------

KEY = "ENG-100"
_SCRIPT_STRING = re.compile(r'(?:write text|do script) "((?:[^"\\]|\\.)*)"')


def _typed_line(script: str) -> str:
    """The shell line a launch script types, with the AppleScript escaping undone."""
    escaped = _SCRIPT_STRING.search(script).group(1)
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "r": "\r"}.get(m.group(1), m.group(1)), escaped)


@pytest.mark.parametrize(
    "path",
    ["/Users/sam/my repo's", '/Users/sam/say "hi"\\there', "/Users/sam/a;b$(x)`y`"],
)
def test_continue_quotes_a_path_with_a_space_and_a_quote(monkeypatch, path):
    assert shlex.split(tl._build_continue_command(path, KEY)) == [
        "cd",
        path,
        "&&",
        "claude",
        "continue work for ENG-100",
    ]

    monkeypatch.setattr(sys, "platform", "darwin")
    scripts = []
    monkeypatch.setattr(tl, "_osascript", lambda script: scripts.append(script) or None)
    assert tl.launch_continue_in_terminal(path, KEY)["launched"] is True
    # What reaches the shell, after AppleScript has unescaped it, is still one folder and one prompt.
    assert shlex.split(_typed_line(scripts[0])) == [
        "cd",
        path,
        "&&",
        "claude",
        "continue work for ENG-100",
    ]


@pytest.mark.parametrize("key", ["ENG-1; rm -rf ~", "eng-1", "ENG-1\n", "ENG-12345678"])
def test_continue_refuses_a_bad_key(monkeypatch, key):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(tl, "_app_is_running", lambda target: True)
    scripts = []
    monkeypatch.setattr(tl, "_osascript", lambda script: scripts.append(script) or None)

    with pytest.raises(ValueError):
        tl.launch_continue_in_terminal("/tmp/repo", key, term_program="iTerm.app")
    assert scripts == []


def test_continue_uses_iterm_only_with_the_hint(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(tl, "_app_is_running", lambda target: True)
    scripts = []
    monkeypatch.setattr(tl, "_osascript", lambda script: scripts.append(script) or None)

    hinted = tl.launch_continue_in_terminal("/tmp/repo", KEY, term_program="iTerm.app")
    assert hinted["launched"] is True
    assert hinted["method"] == "iterm-tab"
    assert 'tell application "iTerm2"' in scripts[0]
    assert "claude 'continue work for ENG-100'" in _typed_line(scripts[0])

    for hint in (None, "Apple_Terminal"):
        plain = tl.launch_continue_in_terminal("/tmp/repo", KEY, term_program=hint)
        assert plain["launched"] is True
        assert plain["method"] == "terminal-window"
        assert 'tell application "Terminal"' in scripts[-1]

    monkeypatch.setattr(tl, "_app_is_running", lambda target: False)
    gone = tl.launch_continue_in_terminal("/tmp/repo", KEY, term_program="iTerm.app")
    assert gone["method"] == "terminal-window"


def test_continue_off_macos_is_honest(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    scripts = []
    monkeypatch.setattr(tl, "_osascript", lambda script: scripts.append(script) or None)

    result = tl.launch_continue_in_terminal("/tmp", KEY)
    assert result["launched"] is False
    assert result["method"] == "none"
    assert "macOS" in result["detail"]
    assert scripts == []


@pytest.fixture
def darwin_iterm(monkeypatch):
    """Darwin with iTerm2 running; records every osascript call and every app probe."""
    calls = {"scripts": [], "probes": []}
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(
        tl, "_app_is_running", lambda target: calls["probes"].append(target) or True
    )
    monkeypatch.setattr(tl, "_osascript", lambda script: calls["scripts"].append(script) or None)
    return calls


@pytest.mark.parametrize(
    "path",
    [
        "/x\x03; touch pwned; echo '",
        "/tmp/a\nb",
        "/tmp/a\x7fb",
        "/tmp/a\x1fb",
    ],
)
def test_continue_refuses_a_control_character_in_the_path(darwin_iterm, path):
    result = tl.launch_continue_in_terminal(path, KEY, term_program="iTerm.app")
    assert result["launched"] is False
    assert result["method"] == "none"
    assert "control character" in result["detail"]
    assert darwin_iterm == {"scripts": [], "probes": []}


def test_resume_refuses_a_control_character_in_the_path(darwin_iterm):
    result = tl.launch_resume_in_terminal("/x\x15; touch pwned", UUID, term_program="iTerm.app")
    assert result["launched"] is False
    assert result["method"] == "none"
    assert "control character" in result["detail"]
    assert darwin_iterm == {"scripts": [], "probes": []}


def test_a_path_with_a_space_and_a_quote_still_launches(darwin_iterm):
    path = "/Users/sam/my repo's"
    assert tl.launch_continue_in_terminal(path, KEY, term_program="iTerm.app")["launched"] is True
    assert tl.launch_resume_in_terminal(path, UUID, term_program="iTerm.app")["launched"] is True
    assert len(darwin_iterm["scripts"]) == 2
