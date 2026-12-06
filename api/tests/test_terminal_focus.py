"""Tests for ``services.terminal_focus``.

The service shells out to OS window managers, so every test mocks
``shutil.which`` / ``subprocess.run`` / ``sys.platform`` — nothing real is
executed. Covers method selection, durable-identifier preference, honest
success reporting, best-effort fallbacks, and the never-raise contract.
"""

from __future__ import annotations

import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

_api_dir = Path(__file__).resolve().parent.parent
if str(_api_dir) not in sys.path:
    sys.path.insert(0, str(_api_dir))

from services import terminal_focus


class _FakeCompleted:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


@pytest.fixture(autouse=True)
def _clear_probe_cache():
    terminal_focus._probe_cache.clear()
    yield
    terminal_focus._probe_cache.clear()


def _fake_run_factory(
    tty="ttys006",
    comm="claude",
    tab_stdout="13387 raised",
    record=None,
    app_running=True,
    target_name="claude-karma — claude — 142×43",
    target_bounds="0,69,1728,1117",
    se_names=None,
    se_geometries=None,
    se_rc=0,
    front_ids=None,
):
    """_run stub routing ps / is-running probes / raise / verify / SE scripts."""
    window_id = tab_stdout.split()[0] if tab_stdout.split() else ""
    names = se_names if se_names is not None else (target_name,)
    # SE reports position+size; default to geometry matching target_bounds.
    x1, y1, x2, y2 = (int(v) for v in target_bounds.split(","))
    matching_geo = f"{x1},{y1},{x2 - x1},{y2 - y1}"
    geos = se_geometries if se_geometries is not None else (matching_geo,) * len(names)
    fronts = list(front_ids) if front_ids is not None else [window_id]
    state = {"verify": 0}

    def fake_run(cmd):
        if record is not None:
            record.append(cmd)
        if cmd[0] == "ps":
            if "tty=,comm=" in cmd:
                return _FakeCompleted(stdout=f"{tty} {comm}\n")
            return _FakeCompleted(stdout=f"{comm}\n")
        if cmd[0] == "osascript":
            script = cmd[-1]
            if script.endswith("is running"):
                return _FakeCompleted(stdout="true\n" if app_running else "false\n")
            if "System Events" in script:
                lines = [f"{g}|{n}" for g, n in zip(geos, names)]
                return _FakeCompleted(returncode=se_rc, stdout="\n".join(lines) + "\n")
            if "sessions of t" in script:  # iTerm2 one-shot scripts
                return _FakeCompleted(stdout=f"{tab_stdout}\n")
            if "tty of t is" in script:  # Terminal.app raise script
                return _FakeCompleted(stdout=f"{window_id}\n")
            if "front window" in script:  # Terminal.app verify script
                i = min(state["verify"], len(fronts) - 1)
                state["verify"] += 1
                return _FakeCompleted(stdout=f"{fronts[i]}\n{target_bounds}\n{target_name}\n")
        return _FakeCompleted(returncode=0)

    return fake_run


# ---------------------------------------------------------------------------
# can_focus
# ---------------------------------------------------------------------------


def test_can_focus_none_and_empty():
    assert terminal_focus.can_focus(None) is False
    assert terminal_focus.can_focus({}) is False


def test_can_focus_tmux_any_platform(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "win32")
    assert terminal_focus.can_focus({"tmux_pane": "%3"}) is True


def test_can_focus_macos_needs_term_program(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    assert terminal_focus.can_focus({"term_program": "iTerm.app"}) is True
    assert terminal_focus.can_focus({"window_id": "123"}) is False


def test_can_focus_linux_needs_window_id(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "linux")
    assert terminal_focus.can_focus({"window_id": "123"}) is True
    assert terminal_focus.can_focus({"term_program": "iTerm.app"}) is False


def test_can_focus_dead_pid_hides_button_everywhere(monkeypatch):
    # A dead (or recycled) pid means the session is over — the button is
    # withheld on every platform, tmux panes included.
    monkeypatch.setattr(terminal_focus, "pid_is_live_claude", lambda pid: False)
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    assert terminal_focus.can_focus({"term_program": "Apple_Terminal", "pid": 1234}) is False
    assert terminal_focus.can_focus({"tmux_pane": "%1", "pid": 1234}) is False
    monkeypatch.setattr(terminal_focus.sys, "platform", "linux")
    assert terminal_focus.can_focus({"window_id": "123", "pid": 1234}) is False


def test_can_focus_alive_pid(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus, "pid_is_live_claude", lambda pid: True)
    assert terminal_focus.can_focus({"term_program": "Apple_Terminal", "pid": 1234}) is True


def test_can_focus_legacy_no_pid_keeps_button(monkeypatch):
    def boom(pid):
        raise AssertionError("pid probe must not run without a pid")

    monkeypatch.setattr(terminal_focus, "pid_is_live_claude", boom)
    monkeypatch.setattr(terminal_focus.sys, "platform", "linux")
    assert terminal_focus.can_focus({"window_id": "123"}) is True


# ---------------------------------------------------------------------------
# pid liveness probes
# ---------------------------------------------------------------------------


def test_pid_alive_windows_fallback_without_ctypes_windll(monkeypatch):
    # On non-Windows hosts the ctypes probe is unavailable; never os.kill.
    def boom(pid, sig):
        raise AssertionError("os.kill must not run off POSIX")

    monkeypatch.setattr(terminal_focus.os, "kill", boom)
    monkeypatch.setattr(terminal_focus.os, "name", "nt")
    assert terminal_focus._pid_alive(1234) is True


def test_pid_is_live_claude_rejects_recycled_comm(monkeypatch):
    monkeypatch.setattr(terminal_focus, "_pid_alive", lambda pid: True)
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(comm="vim"))
    monkeypatch.setattr(terminal_focus.os, "name", "posix")
    assert terminal_focus.pid_is_live_claude(4242) is False


def test_pid_is_live_claude_accepts_claude_comm(monkeypatch):
    monkeypatch.setattr(terminal_focus, "_pid_alive", lambda pid: True)
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(comm="/usr/local/bin/claude"))
    monkeypatch.setattr(terminal_focus.os, "name", "posix")
    assert terminal_focus.pid_is_live_claude(4242) is True


def test_pid_is_live_claude_caches_probe(monkeypatch):
    calls = []

    def fake_alive(pid):
        calls.append(pid)
        return False

    monkeypatch.setattr(terminal_focus, "_pid_alive", fake_alive)
    assert terminal_focus.pid_is_live_claude(7) is False
    assert terminal_focus.pid_is_live_claude(7) is False
    assert calls == [7]  # second call served from the TTL cache


def test_pid_started_at_parses_ps_lstart(monkeypatch):
    calls = []

    def fake_run(cmd):
        calls.append(cmd)
        return _FakeCompleted(stdout="Sun Dec  6 09:56:34 2026\n")

    monkeypatch.setattr(terminal_focus, "_run", fake_run)
    monkeypatch.setattr(terminal_focus.os, "name", "posix")
    started = terminal_focus.pid_started_at(4242)
    assert calls == [["ps", "-o", "lstart=", "-p", "4242"]]
    assert started == datetime(2026, 12, 6, 9, 56, 34).astimezone()
    assert started.tzinfo is not None


@pytest.mark.parametrize("stdout", ["", "\n", "not a date\n", "Sun Dec 6 2026\n"])
def test_pid_started_at_unparseable_output_is_none(monkeypatch, stdout):
    monkeypatch.setattr(terminal_focus, "_run", lambda cmd: _FakeCompleted(stdout=stdout))
    monkeypatch.setattr(terminal_focus.os, "name", "posix")
    assert terminal_focus.pid_started_at(4242) is None


def test_pid_started_at_failed_ps_is_none(monkeypatch):
    monkeypatch.setattr(terminal_focus.os, "name", "posix")
    monkeypatch.setattr(
        terminal_focus,
        "_run",
        lambda cmd: _FakeCompleted(returncode=1, stdout="Sun Dec  6 09:56:34 2026\n"),
    )
    assert terminal_focus.pid_started_at(4242) is None

    def boom(cmd):
        raise subprocess.SubprocessError("ps hung")

    monkeypatch.setattr(terminal_focus, "_run", boom)
    assert terminal_focus.pid_started_at(4242) is None


def test_pid_started_at_is_none_off_posix(monkeypatch):
    def boom(cmd):
        raise AssertionError("no ps probe off POSIX")

    monkeypatch.setattr(terminal_focus, "_run", boom)
    monkeypatch.setattr(terminal_focus.os, "name", "nt")
    assert terminal_focus.pid_started_at(4242) is None


@pytest.mark.parametrize(
    ("comm", "expected"),
    [
        ("claude", True),
        ("claude bg-spare", True),
        ("claude bg-pty-host", True),
        ("/Users/x/.local/bin/claude", True),
        ("/Applications/My Apps/claude", True),
        ("node", True),
        ("zsh", False),
        ("/usr/bin/python3", False),
        ("", False),
        ("claudette", False),
    ],
)
def test_is_claude_comm(comm, expected):
    assert terminal_focus._is_claude_comm(comm) is expected


def test_pid_is_live_claude_accepts_background_session_comm(monkeypatch):
    monkeypatch.setattr(terminal_focus, "_pid_alive", lambda pid: True)
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(comm="claude bg-spare"))
    monkeypatch.setattr(terminal_focus.os, "name", "posix")
    terminal_focus._probe_cache.clear()
    assert terminal_focus.pid_is_live_claude(4242) is True


# ---------------------------------------------------------------------------
# focus_terminal — no info / never raises
# ---------------------------------------------------------------------------


def test_focus_terminal_none_returns_unfocused():
    result = terminal_focus.focus_terminal(None)
    assert result["focused"] is False
    assert result["method"] == "none"


def test_focus_terminal_no_method_available(monkeypatch):
    # Platform with no window_id/term_program and no tmux pane → nothing to do.
    monkeypatch.setattr(terminal_focus.sys, "platform", "linux")
    result = terminal_focus.focus_terminal({"term_program": "iTerm.app"})
    assert result["focused"] is False
    assert result["method"] == "none"


# ---------------------------------------------------------------------------
# tmux
# ---------------------------------------------------------------------------


def _tmux_run_factory(
    record,
    session_name="main",
    attached=None,
    all_clients=None,
    pane_ok=True,
    switch_ok=True,
    gui_tab_stdout="42 raised",
):
    gui_window_id = gui_tab_stdout.split()[0] if gui_tab_stdout.split() else ""

    def fake_run(cmd):
        record.append(cmd)
        if cmd[0] == "osascript":
            script = cmd[-1]
            if script.endswith("is running"):
                return _FakeCompleted(stdout="true\n")
            if "System Events" in script:
                return _FakeCompleted(stdout="tmux window\n")
            if "sessions of t" in script:
                return _FakeCompleted(stdout=f"{gui_tab_stdout}\n")
            if "tty of t is" in script:
                return _FakeCompleted(stdout=f"{gui_window_id}\n")
            if "front window" in script:
                return _FakeCompleted(stdout=f"{gui_window_id}\ntmux window\n")
            return _FakeCompleted()
        if cmd[0] != "tmux":
            return _FakeCompleted()
        sub = cmd[1]
        if sub in ("select-window", "select-pane"):
            return _FakeCompleted(
                returncode=0 if pane_ok else 1,
                stderr="" if pane_ok else "can't find pane",
            )
        if sub == "display-message":
            return _FakeCompleted(stdout=f"{session_name}\n")
        if sub == "list-clients":
            rows = (attached or []) if "-t" in cmd else (all_clients or [])
            return _FakeCompleted(stdout="".join(f"{t}\t{a}\n" for t, a in rows))
        if sub == "switch-client":
            return _FakeCompleted(returncode=0 if switch_ok else 1)
        return _FakeCompleted()

    return fake_run


def test_focus_tmux_attached_client_success(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "win32")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/tmux")
    calls = []
    monkeypatch.setattr(
        terminal_focus, "_run", _tmux_run_factory(calls, attached=[("/dev/ttys009", 100)])
    )

    result = terminal_focus.focus_terminal({"tmux_pane": "%3"})
    assert result["focused"] is True
    assert result["method"] == "tmux"
    assert "client_tty" not in result  # internal key must not leak to the API
    # A client already shows the session — no client stealing.
    assert not any(c[0] == "tmux" and c[1] == "switch-client" for c in calls)


def test_focus_tmux_switches_client_from_other_session(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "win32")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/tmux")
    calls = []
    monkeypatch.setattr(
        terminal_focus,
        "_run",
        _tmux_run_factory(calls, attached=[], all_clients=[("/dev/ttys009", 100)]),
    )

    result = terminal_focus.focus_terminal({"tmux_pane": "%3"})
    assert result["focused"] is True
    switch = next(c for c in calls if c[0] == "tmux" and c[1] == "switch-client")
    # The target client is named explicitly — from the API process there is
    # no "current client" for tmux to infer.
    assert "-c" in switch and "/dev/ttys009" in switch


def test_focus_tmux_detached_is_honest(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "win32")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/tmux")
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _tmux_run_factory(calls))

    result = terminal_focus.focus_terminal({"tmux_pane": "%3"})
    assert result["focused"] is False
    assert "tmux attach -t main" in result["detail"]


def test_focus_tmux_dead_pane_is_honest(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "win32")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/tmux")
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _tmux_run_factory(calls, pane_ok=False))

    result = terminal_focus.focus_terminal({"tmux_pane": "%3"})
    assert result["focused"] is False
    assert "can't find pane" in result["detail"]


def test_focus_tmux_raises_hosting_gui_window_on_macos(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: f"/usr/bin/{name}")
    calls = []
    monkeypatch.setattr(
        terminal_focus, "_run", _tmux_run_factory(calls, attached=[("/dev/ttys009", 100)])
    )

    result = terminal_focus.focus_terminal({"tmux_pane": "%3"})
    assert result["focused"] is True
    assert result["method"] == "tmux+gui"
    # The GUI raise matches the CLIENT's tty, not the pane's pty.
    gui_scripts = [c[-1] for c in calls if c[0] == "osascript" and "tty of" in c[-1]]
    assert any("/dev/ttys009" in s for s in gui_scripts)


def test_focus_tmux_missing_binary(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "win32")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: None)
    result = terminal_focus.focus_terminal({"tmux_pane": "%3"})
    assert result["focused"] is False
    assert "not found" in result["detail"]


def test_focus_tmux_subprocess_error_is_caught(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "win32")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/tmux")

    def boom(cmd):
        raise subprocess.TimeoutExpired(cmd, 5)

    monkeypatch.setattr(terminal_focus, "_run", boom)
    result = terminal_focus.focus_terminal({"tmux_pane": "%3"})
    assert result["focused"] is False  # never raises


# ---------------------------------------------------------------------------
# macOS — app activation fallback (guarded)
# ---------------------------------------------------------------------------


def test_focus_macos_maps_app_name(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/osascript")
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(record=calls))

    result = terminal_focus.focus_terminal({"term_program": "iTerm.app"})
    assert result["focused"] is True
    assert result["method"] == "osascript"
    # iTerm.app maps to "iTerm"
    assert any('tell application "iTerm" to activate' in c[-1] for c in calls)


def test_focus_macos_unknown_program_uses_raw_name(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/osascript")
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(record=calls))

    terminal_focus.focus_terminal({"term_program": "SomeNewTerm"})
    assert any('tell application "SomeNewTerm" to activate' in c[-1] for c in calls)


def test_focus_macos_prefers_bundle_id(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/osascript")
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(record=calls))

    # Cursor sets TERM_PROGRAM=vscode; the bundle id must win so real VS Code
    # is never targeted.
    result = terminal_focus.focus_terminal(
        {"term_program": "vscode", "bundle_id": "com.todesktop.cursor"}
    )
    assert result["focused"] is True
    assert any('tell application id "com.todesktop.cursor" to activate' in c[-1] for c in calls)
    assert not any('application "Code"' in c[-1] for c in calls)


def test_focus_macos_never_launches_a_quit_app(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/osascript")
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(record=calls, app_running=False))

    result = terminal_focus.focus_terminal({"term_program": "WezTerm"})
    assert result["focused"] is False
    assert "not running" in result["detail"]
    # `tell ... to activate` launches non-running apps; it must never be sent.
    assert not any("to activate" in c[-1] for c in calls if c[0] == "osascript")


def test_focus_macos_escapes_applescript_injection(monkeypatch):
    # A quote in TERM_PROGRAM must not break out of the AppleScript string.
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/osascript")
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(record=calls))

    terminal_focus.focus_terminal({"term_program": 'Evil" \n do shell script "id'})
    activate = [c[-1] for c in calls if c[0] == "osascript" and "to activate" in c[-1]]
    assert activate == ['tell application "Evil\\" \\n do shell script \\"id" to activate']


def test_applescript_str_escapes_control_characters():
    assert terminal_focus._applescript_str('a"b\\c\nd\re') == 'a\\"b\\\\c\\nd\\re'


# ---------------------------------------------------------------------------
# Linux
# ---------------------------------------------------------------------------


def test_focus_linux_prefers_xdotool(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "linux")
    monkeypatch.setattr(
        terminal_focus.shutil,
        "which",
        lambda name: "/usr/bin/xdotool" if name == "xdotool" else None,
    )

    captured = {}

    def fake_run(cmd):
        captured["cmd"] = cmd
        return _FakeCompleted(returncode=0)

    monkeypatch.setattr(terminal_focus, "_run", fake_run)
    result = terminal_focus.focus_terminal({"window_id": "44040199"})
    assert result["focused"] is True
    assert result["method"] == "xdotool"
    assert captured["cmd"] == ["xdotool", "windowactivate", "44040199"]


def test_focus_linux_falls_back_to_wmctrl_with_hex(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "linux")
    monkeypatch.setattr(
        terminal_focus.shutil, "which", lambda name: "/usr/bin/wmctrl" if name == "wmctrl" else None
    )

    captured = {}

    def fake_run(cmd):
        captured["cmd"] = cmd
        return _FakeCompleted(returncode=0)

    monkeypatch.setattr(terminal_focus, "_run", fake_run)
    result = terminal_focus.focus_terminal({"window_id": "44040199"})
    assert result["focused"] is True
    assert result["method"] == "wmctrl"
    # decimal converted to hex
    assert captured["cmd"] == ["wmctrl", "-i", "-a", hex(44040199)]


def test_focus_linux_no_tools(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "linux")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: None)
    result = terminal_focus.focus_terminal({"window_id": "123"})
    assert result["focused"] is False


def test_focus_linux_dead_pid_refuses_recycled_window_id(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "linux")
    monkeypatch.setattr(terminal_focus, "pid_is_live_claude", lambda pid: False)

    def boom(cmd):
        raise AssertionError("no window manager tool may run for a dead session")

    monkeypatch.setattr(terminal_focus, "_run", boom)
    result = terminal_focus.focus_terminal({"window_id": "123", "pid": 4242})
    assert result["focused"] is False
    assert "recycled" in result["detail"]


# ---------------------------------------------------------------------------
# macOS exact-tab focus (stored identifiers > pid → tty)
# ---------------------------------------------------------------------------


def test_tty_for_pid_parses_ps(monkeypatch):
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory())
    assert terminal_focus._tty_for_pid(91314) == "/dev/ttys006"


def test_tty_for_pid_no_controlling_tty(monkeypatch):
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(tty="??"))
    assert terminal_focus._tty_for_pid(91314) is None


def test_tty_for_pid_dead_process(monkeypatch):
    def boom(cmd):
        raise subprocess.SubprocessError("no such process")

    monkeypatch.setattr(terminal_focus, "_run", boom)
    assert terminal_focus._tty_for_pid(99999) is None


def test_tty_for_pid_accepts_background_session_comm(monkeypatch):
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(comm="claude bg-spare"))
    assert terminal_focus._tty_for_pid(91314) == "/dev/ttys006"


def test_tty_for_pid_recycled_pid_rejected(monkeypatch):
    # The pid now belongs to some other process → its tty must not be trusted.
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(comm="vim"))
    assert terminal_focus._tty_for_pid(91314) is None


def test_focus_macos_exact_tab_via_stored_tty(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/osascript")
    monkeypatch.setattr(terminal_focus, "pid_is_live_claude", lambda pid: True)
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(record=calls))

    result = terminal_focus.focus_terminal(
        {"term_program": "Apple_Terminal", "pid": 91314, "tty": "/dev/ttys006"}
    )
    assert result["focused"] is True
    assert result["method"] == "osascript-tab"
    assert "/dev/ttys006" in result["detail"]
    assert "13387" in result["detail"]
    tab_script = next(c[-1] for c in calls if c[0] == "osascript" and "tty of" in c[-1])
    assert '"Terminal"' in tab_script
    assert '"/dev/ttys006"' in tab_script
    # Stored tty wins — no click-time pid → tty lookup at all.
    assert not any(c[0] == "ps" for c in calls)


def test_focus_macos_stored_tty_beats_recycled_pids_tty(monkeypatch):
    # Pid recycled onto another claude on ttys999: the stored tty from
    # capture time must be matched, not the impostor's.
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/osascript")
    monkeypatch.setattr(terminal_focus, "pid_is_live_claude", lambda pid: True)
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(tty="ttys999", record=calls))

    terminal_focus.focus_terminal(
        {"term_program": "Apple_Terminal", "pid": 91314, "tty": "/dev/ttys006"}
    )
    tab_script = next(c[-1] for c in calls if c[0] == "osascript" and "tty of" in c[-1])
    assert '"/dev/ttys006"' in tab_script
    assert "ttys999" not in tab_script


def test_focus_macos_legacy_state_falls_back_to_pid_tty(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/osascript")
    monkeypatch.setattr(terminal_focus, "pid_is_live_claude", lambda pid: True)
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(record=calls))

    result = terminal_focus.focus_terminal({"term_program": "Apple_Terminal", "pid": 91314})
    assert result["focused"] is True
    assert result["method"] == "osascript-tab"
    assert any(c[0] == "ps" for c in calls)


def test_focus_macos_iterm_by_session_id_first(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/osascript")
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(record=calls))

    result = terminal_focus.focus_terminal(
        {
            "term_program": "iTerm.app",
            "pid": 91314,
            "tty": "/dev/ttys006",
            "iterm_session_id": "w0t2p0:44BF03B0-AAAA-BBBB-CCCC-DDDDEEEEFFFF",
        }
    )
    assert result["focused"] is True
    assert result["method"] == "osascript-tab"
    id_script = next(c[-1] for c in calls if c[0] == "osascript" and "id of s is" in c[-1])
    # The UUID part after the colon is matched against the session's id.
    assert '"44BF03B0-AAAA-BBBB-CCCC-DDDDEEEEFFFF"' in id_script
    # The durable id matched — the tty script never runs.
    assert not any("tty of" in c[-1] for c in calls if c[0] == "osascript")


def test_focus_macos_iterm_id_miss_falls_back_to_tty(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/osascript")
    calls = []

    def fake_run(cmd):
        calls.append(cmd)
        script = cmd[-1]
        if cmd[0] == "osascript":
            if script.endswith("is running"):
                return _FakeCompleted(stdout="true\n")
            if "id of s is" in script:
                return _FakeCompleted(stdout="\n")  # tab was closed / id unknown
            if "tty of" in script:
                return _FakeCompleted(stdout="7 raised\n")
        return _FakeCompleted()

    monkeypatch.setattr(terminal_focus, "_run", fake_run)
    result = terminal_focus.focus_terminal(
        {
            "term_program": "iTerm.app",
            "tty": "/dev/ttys006",
            "iterm_session_id": "w0t2p0:DEAD",
        }
    )
    assert result["focused"] is True
    assert any("tty of" in c[-1] for c in calls if c[0] == "osascript")


def test_focus_macos_iterm_tty_script_targets_iterm2(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/osascript")
    monkeypatch.setattr(terminal_focus, "pid_is_live_claude", lambda pid: True)
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(record=calls))

    result = terminal_focus.focus_terminal({"term_program": "iTerm.app", "pid": 91314})
    assert result["method"] == "osascript-tab"
    tab_script = next(c[-1] for c in calls if c[0] == "osascript" and "tty of" in c[-1])
    assert '"iTerm2"' in tab_script
    assert "sessions of t" in tab_script


def test_focus_macos_tab_not_found_alive_pid_falls_back_to_activate(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/osascript")
    monkeypatch.setattr(terminal_focus, "pid_is_live_claude", lambda pid: True)
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(tab_stdout="", record=calls))

    result = terminal_focus.focus_terminal({"term_program": "Apple_Terminal", "pid": 91314})
    assert result["focused"] is True
    assert result["method"] == "osascript"
    assert any("to activate" in c[-1] for c in calls if c[0] == "osascript")


def test_focus_macos_unsupported_app_skips_tab_script(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/osascript")
    monkeypatch.setattr(terminal_focus, "pid_is_live_claude", lambda pid: True)
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(record=calls))

    result = terminal_focus.focus_terminal({"term_program": "WezTerm", "pid": 91314})
    assert result["method"] == "osascript"
    assert not any("tty of" in c[-1] for c in calls if c[0] == "osascript")


def test_focus_macos_no_pid_keeps_activate_behavior(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/osascript")
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(record=calls))

    result = terminal_focus.focus_terminal({"term_program": "Apple_Terminal"})
    assert result["method"] == "osascript"
    assert not any(c[0] == "ps" for c in calls)


# ---------------------------------------------------------------------------
# Window raise truthfulness + dead-session lifecycle
# ---------------------------------------------------------------------------


def _macos_tab_env(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/osascript")
    monkeypatch.setattr(terminal_focus, "pid_is_live_claude", lambda pid: True)
    monkeypatch.setattr(terminal_focus.time, "sleep", lambda s: None)


_APPLE_TERM = {"term_program": "Apple_Terminal", "pid": 91314, "tty": "/dev/ttys006"}


def test_terminal_app_raise_script_has_no_miniaturize_or_inline_verify():
    # Terminal.app's window-order reads are stale within the mutating script
    # (both false negatives and false positives were measured live), and the
    # miniaturize cycle restores windows to the BACK of the z-order — burying
    # the window it just raised. The raise script must only select + raise.
    script = terminal_focus._MAC_TAB_SCRIPTS["Apple_Terminal"]
    assert "set index of window id matchedId to 1" in script
    assert script.index("set index") < script.index("activate")
    assert "miniaturized" not in script
    assert "front window" not in script


def test_terminal_app_verify_runs_in_separate_osascript(monkeypatch):
    _macos_tab_env(monkeypatch)
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(record=calls))

    result = terminal_focus.focus_terminal(_APPLE_TERM)
    assert result["focused"] is True
    assert result["method"] == "osascript-tab"
    assert "/dev/ttys006" in result["detail"]
    assert "13387" in result["detail"]
    scripts = [c[-1] for c in calls if c[0] == "osascript"]
    raises = [s for s in scripts if "set index" in s]
    verifies = [s for s in scripts if "front window" in s]
    assert raises and verifies
    # Fresh-process verification: no script both mutates order and reads it.
    assert all("front window" not in s for s in raises)
    assert all("set index" not in s for s in verifies)


def test_terminal_app_raise_retries_after_stale_front(monkeypatch):
    _macos_tab_env(monkeypatch)
    calls = []
    monkeypatch.setattr(
        terminal_focus,
        "_run",
        _fake_run_factory(record=calls, front_ids=["999", "999", "13387"]),
    )

    result = terminal_focus.focus_terminal(_APPLE_TERM)
    assert result["focused"] is True
    raises = [c[-1] for c in calls if c[0] == "osascript" and "set index" in c[-1]]
    assert len(raises) == 3


def test_terminal_app_raise_gives_up_honestly_after_retries(monkeypatch):
    _macos_tab_env(monkeypatch)
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(record=calls, front_ids=["999"]))

    result = terminal_focus.focus_terminal(_APPLE_TERM)
    assert result["focused"] is False
    assert result["method"] == "osascript-tab"
    assert "could not be raised" in result["detail"]
    raises = [c[-1] for c in calls if c[0] == "osascript" and "set index" in c[-1]]
    assert len(raises) == 3
    # Honest failure — never a blind app activation of some other window.
    assert not any("to activate" in c[-1] for c in calls if c[0] == "osascript")


def test_terminal_app_cross_space_window_reported_honestly(monkeypatch):
    # z-order top but invisible: System Events (current Space only) can't see
    # the window — activate won't switch Spaces, so the user sees nothing.
    _macos_tab_env(monkeypatch)
    calls = []
    monkeypatch.setattr(
        terminal_focus,
        "_run",
        _fake_run_factory(record=calls, se_names=("some other window — zsh — 80×24",)),
    )

    result = terminal_focus.focus_terminal(_APPLE_TERM)
    assert result["focused"] is False
    assert result["method"] == "osascript-tab"
    assert "another desktop" in result["detail"]
    # Retrying can't move a window across Spaces — one attempt only.
    raises = [c[-1] for c in calls if c[0] == "osascript" and "set index" in c[-1]]
    assert len(raises) == 1


def test_terminal_app_se_unavailable_trusts_zorder(monkeypatch):
    # No Accessibility permission → Space visibility unknown → trust z-order.
    _macos_tab_env(monkeypatch)
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(se_rc=1))

    result = terminal_focus.focus_terminal(_APPLE_TERM)
    assert result["focused"] is True


def test_terminal_app_space_probe_requires_matching_geometry(monkeypatch):
    # Titles are not unique — every uncustomized idle tab is "-zsh — 80×24".
    # A same-titled window at a DIFFERENT position/size on the current Space
    # must not fake visibility for a target sitting on another Space
    # (review finding: title-only matching produced false focused=true).
    _macos_tab_env(monkeypatch)
    monkeypatch.setattr(
        terminal_focus,
        "_run",
        _fake_run_factory(
            target_name="-zsh — 80×24",
            target_bounds="0,69,1728,1117",
            se_names=("-zsh — 80×24",),
            se_geometries=("100,200,800,600",),
        ),
    )

    result = terminal_focus.focus_terminal(_APPLE_TERM)
    assert result["focused"] is False
    assert "another desktop" in result["detail"]


def test_terminal_app_space_probe_ignores_phantom_windows(monkeypatch):
    # System Events lists phantom AXUnknown windows (empty title, menu-bar
    # sized) for Terminal; they must never satisfy the visibility probe.
    _macos_tab_env(monkeypatch)
    monkeypatch.setattr(
        terminal_focus,
        "_run",
        _fake_run_factory(
            se_names=("", "some other session — 80×24"),
            se_geometries=("0,0,1728,33", "100,200,800,600"),
        ),
    )

    result = terminal_focus.focus_terminal(_APPLE_TERM)
    assert result["focused"] is False
    assert "another desktop" in result["detail"]


def test_terminal_app_name_match_ignores_unstable_glyphs(monkeypatch):
    # Titles embed an animated spinner + unicode dashes; the Space-visibility
    # name match must survive the glyph ticking between the two reads.
    _macos_tab_env(monkeypatch)
    monkeypatch.setattr(
        terminal_focus,
        "_run",
        _fake_run_factory(
            target_name="claude-karma — ⠐ Debug session — 142×43",
            se_names=("claude-karma — ⠋ Debug session — 142×43",),
        ),
    )

    result = terminal_focus.focus_terminal(_APPLE_TERM)
    assert result["focused"] is True


def test_terminal_app_sleeps_between_raise_and_verify(monkeypatch):
    # The settle delay IS the churn fix — without it the first verify reads
    # mid-reorder state (measured: raises land on attempt 3, ~0.45s in).
    # Deleting the sleep must not pass silently.
    _macos_tab_env(monkeypatch)
    sleeps = []
    monkeypatch.setattr(terminal_focus.time, "sleep", sleeps.append)
    monkeypatch.setattr(
        terminal_focus,
        "_run",
        _fake_run_factory(front_ids=["999", "999", "13387"]),
    )

    result = terminal_focus.focus_terminal(_APPLE_TERM)
    assert result["focused"] is True
    # One settle before each of the three verifies, wired to the constant.
    assert sleeps == [terminal_focus._RAISE_SETTLE_SECONDS] * 3


def test_terminal_app_truncated_verify_output_trusts_zorder(monkeypatch):
    # Verify output missing the bounds/name lines → visibility unknown →
    # trust the z-order match rather than inventing a cross-Space failure.
    _macos_tab_env(monkeypatch)

    def fake_run(cmd):
        script = cmd[-1]
        if script.endswith("is running"):
            return _FakeCompleted(stdout="true\n")
        if "tty of t is" in script:
            return _FakeCompleted(stdout="13387\n")
        if "front window" in script:
            return _FakeCompleted(stdout="13387\n")  # front id only
        return _FakeCompleted()

    monkeypatch.setattr(terminal_focus, "_run", fake_run)
    result = terminal_focus.focus_terminal(_APPLE_TERM)
    assert result["focused"] is True
    assert result["method"] == "osascript-tab"


def test_terminal_app_verify_error_retries_then_fails_honestly(monkeypatch):
    # The window closing between raise and verify makes the verify script
    # error (returncode != 0); that must count as "not raised" and retry,
    # ending in the honest failure — never a claimed success.
    _macos_tab_env(monkeypatch)
    calls = []

    def fake_run(cmd):
        calls.append(cmd)
        script = cmd[-1]
        if script.endswith("is running"):
            return _FakeCompleted(stdout="true\n")
        if "tty of t is" in script:
            return _FakeCompleted(stdout="13387\n")
        if "front window" in script:
            return _FakeCompleted(returncode=1, stderr="Invalid index. (-1719)")
        return _FakeCompleted()

    monkeypatch.setattr(terminal_focus, "_run", fake_run)
    result = terminal_focus.focus_terminal(_APPLE_TERM)
    assert result["focused"] is False
    assert "could not be raised" in result["detail"]
    raises = [c[-1] for c in calls if c[0] == "osascript" and "set index" in c[-1]]
    assert len(raises) == 3


def test_terminal_app_midloop_raise_error_falls_back_to_activate(monkeypatch):
    # A raise-script SubprocessError mid-retry (Terminal briefly wedged)
    # abandons the exact-tab path for the guarded app-activation fallback —
    # it must neither crash nor claim an osascript-tab success.
    _macos_tab_env(monkeypatch)
    calls = []
    state = {"raises": 0}

    def fake_run(cmd):
        calls.append(cmd)
        script = cmd[-1]
        if script.endswith("is running"):
            return _FakeCompleted(stdout="true\n")
        if "tty of t is" in script:
            state["raises"] += 1
            if state["raises"] == 2:
                raise subprocess.TimeoutExpired(cmd, 5)
            return _FakeCompleted(stdout="13387\n")
        if "front window" in script:
            return _FakeCompleted(stdout="999\n0,69,1728,1117\nother\n")
        return _FakeCompleted()

    monkeypatch.setattr(terminal_focus, "_run", fake_run)
    result = terminal_focus.focus_terminal(_APPLE_TERM)
    assert result["method"] == "osascript"
    assert any("to activate" in c[-1] for c in calls if c[0] == "osascript")


def test_focus_macos_dead_pid_fails_instead_of_wrong_window(monkeypatch):
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/osascript")
    monkeypatch.setattr(terminal_focus, "pid_is_live_claude", lambda pid: False)
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(record=calls))

    result = terminal_focus.focus_terminal({"term_program": "Apple_Terminal", "pid": 424242})
    assert result["focused"] is False
    assert "Could not locate" in result["detail"]
    # No blind app activation of an arbitrary window.
    assert not any("to activate" in c[-1] for c in calls if c[0] == "osascript")


def test_focus_macos_dead_pid_refuses_stored_tty_match(monkeypatch):
    # tty devices are recycled once their tab closes — after the process
    # dies, a stored tty may already belong to a stranger's tab, so it must
    # not be matched (honest failure beats raising the wrong window).
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/osascript")
    monkeypatch.setattr(terminal_focus, "pid_is_live_claude", lambda pid: False)
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(record=calls))

    result = terminal_focus.focus_terminal(
        {"term_program": "Apple_Terminal", "pid": 424242, "tty": "/dev/ttys006"}
    )
    assert result["focused"] is False
    assert not any("tty of" in c[-1] for c in calls if c[0] == "osascript")


def test_focus_macos_dead_pid_still_matches_iterm_session_id(monkeypatch):
    # iTerm session UUIDs are never recycled — unlike a tty, the id match
    # stays safe after the process dies (click racing the session's death).
    monkeypatch.setattr(terminal_focus.sys, "platform", "darwin")
    monkeypatch.setattr(terminal_focus.shutil, "which", lambda name: "/usr/bin/osascript")
    monkeypatch.setattr(terminal_focus, "pid_is_live_claude", lambda pid: False)
    calls = []
    monkeypatch.setattr(terminal_focus, "_run", _fake_run_factory(record=calls))

    result = terminal_focus.focus_terminal(
        {
            "term_program": "iTerm.app",
            "pid": 424242,
            "tty": "/dev/ttys006",
            "iterm_session_id": "w0t2p0:44BF03B0-AAAA-BBBB-CCCC-DDDDEEEEFFFF",
        }
    )
    assert result["focused"] is True
    assert result["method"] == "osascript-tab"
    assert any("id of s is" in c[-1] for c in calls if c[0] == "osascript")
