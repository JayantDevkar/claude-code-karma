"""The one door for child processes: what may run, where it is found, and how it is stopped."""

import os
import subprocess
import threading
import time
from pathlib import Path

import pytest

from services import factory_cli
from services.factory_cli import GH_FIELDS

BOARD = ["board", "--json"]


def _script(folder: Path, name: str, body: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)
    return path


def _gone(pid: int, within: float = 2.0) -> bool:
    end = time.monotonic() + within
    while time.monotonic() < end:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.02)
    return False


def test_find_bin_falls_back_to_install_dirs(tmp_path, monkeypatch):
    exe = _script(tmp_path / ".local" / "bin", "factory", "exit 0")
    monkeypatch.setattr(factory_cli.shutil, "which", lambda name: None)
    monkeypatch.setattr(factory_cli.Path, "home", lambda: tmp_path)
    assert factory_cli.find_bin("factory") == str(exe)
    assert factory_cli.find_bin("zqx-no-such-tool") is None


def test_child_env_drops_session_and_adds_path(tmp_path, monkeypatch):
    exe = _script(tmp_path / "bin", "factory", "exit 0")
    monkeypatch.setattr(
        factory_cli.shutil, "which", lambda name: str(exe) if name == "factory" else None
    )
    monkeypatch.setattr(factory_cli.Path, "home", lambda: tmp_path)
    for name in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_PID"):
        monkeypatch.setenv(name, "zqx")
    env = factory_cli.child_env()
    assert not {"CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_PID"} & env.keys()
    assert env["GH_PROMPT_DISABLED"] == "1"
    assert env["PATH"].split(os.pathsep)[0] == str(exe.parent)


@pytest.mark.parametrize(
    "cmd",
    [
        ["/x/factory", "board", "--json"],
        ["/x/factory", "diary", "--json", "--", "ZQX-104"],
        ["/x/factory", "manager", "--find"],
        ["/x/gh", "pr", "view", "7", "-R", "acme/zqx-app", "--json", GH_FIELDS],
    ],
)
def test_the_four_shapes_are_allowed(cmd):
    assert factory_cli.allowed(cmd)


@pytest.mark.parametrize(
    "args",
    [
        ["work", "--json"],
        ["board", "--json", "--write"],
        ["diary", "--json", "ZQX-104"],
        ["diary", "--json", "--", "-x"],
        ["diary", "--json", "--", "ZQX"],
        ["diary", "--json", "--", "ZQX-104 --write"],
        ["diary", "--json", "--", "../ZQX-104"],
        ["diary", "--json", "--", "ZQX-104\n"],
        ["diary", "--json", "--", "ZQX-104", "ZQX-105"],
        ["manager", "--wait"],
    ],
)
def test_factory_shapes_that_are_not_allowed(args):
    assert not factory_cli.allowed(["/x/factory", *args])


@pytest.mark.parametrize(
    "args",
    [
        ["pr", "view", "7", "-R", "-X", "--json", GH_FIELDS],
        ["pr", "view", "-7", "-R", "acme/zqx-app", "--json", GH_FIELDS],
        ["pr", "view", "7", "-R", "acme/zqx-app", "--json", "state"],
        ["pr", "view", "7", "-R", "acme/zqx-app", "--json", f"{GH_FIELDS},body"],
        ["pr", "view", "7", "-R", "acme/zqx app", "--json", GH_FIELDS],
        ["pr", "view", "7", "-R", "acme/zqx-app ", "--json", GH_FIELDS],
        ["pr", "merge", "7"],
        ["api", "user"],
    ],
)
def test_gh_shapes_that_are_not_allowed(args):
    assert not factory_cli.allowed(["/x/gh", *args])


def test_a_shape_belongs_to_one_binary():
    assert not factory_cli.allowed(["/x/gh", *BOARD])
    view = ["pr", "view", "7", "-R", "acme/zqx-app", "--json", GH_FIELDS]
    assert factory_cli.allowed(["/x/gh", *view])
    assert not factory_cli.allowed(["/x/factory", *view])
    assert not factory_cli.allowed([])


def test_run_raises_for_a_command_that_is_not_allowed():
    with pytest.raises(ValueError):
        factory_cli.run(["/x/factory", "work", "--json"], 1)


def test_run_kills_the_whole_group_on_the_limit(tmp_path):
    pidfile = tmp_path / "child.pid"
    body = f"[ $# -eq 0 ] && exit 0\nsleep 30 &\necho $! > '{pidfile}'\nsleep 30"
    exe = _script(tmp_path, "factory", body)
    subprocess.run([str(exe)], check=True)  # macOS checks a new script on its first start
    ran = factory_cli.run([str(exe), *BOARD], 1)
    assert not ran.ok
    assert ran.why == "took over 1 s"
    assert ran.took < 5
    assert _gone(int(pidfile.read_text()))


def test_kill_children_stops_a_running_child(tmp_path):
    pidfile = tmp_path / "child.pid"
    exe = _script(tmp_path, "factory", f"sleep 30 &\necho $! > '{pidfile}'\nwait")
    results = []
    thread = threading.Thread(
        target=lambda: results.append(factory_cli.run([str(exe), *BOARD], 20))
    )
    thread.start()
    end = time.monotonic() + 5
    while not (pidfile.exists() and pidfile.read_text().strip()) and time.monotonic() < end:
        time.sleep(0.02)
    factory_cli.kill_children()
    thread.join(5)
    assert not thread.is_alive()
    assert not results[0].ok
    assert _gone(int(pidfile.read_text()))


def test_run_missing_binary_is_not_installed(tmp_path):
    ran = factory_cli.run([str(tmp_path / "factory"), *BOARD], 1)
    assert (ran.ok, ran.why) == (False, "not installed")


def test_run_non_zero_exit_keeps_code_and_out(tmp_path):
    exe = _script(tmp_path, "factory", "echo zqx-out\nexit 7")
    ran = factory_cli.run([str(exe), *BOARD], 5)
    assert (ran.ok, ran.code, ran.out, ran.why) == (False, 7, "zqx-out\n", "exited 7")


def test_run_good_exit(tmp_path):
    exe = _script(tmp_path, "factory", "echo zqx-out")
    ran = factory_cli.run([str(exe), *BOARD], 5)
    assert (ran.ok, ran.code, ran.out, ran.why) == (True, 0, "zqx-out\n", "")


def test_run_reads_utf_8_whatever_the_locale_and_replaces_what_is_not(tmp_path, monkeypatch):
    real, given = factory_cli.subprocess.Popen, []

    def spy(*args, **kwargs):
        given.append(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(factory_cli.subprocess, "Popen", spy)
    exe = _script(tmp_path, "factory", "printf 'caf\\303\\251 \\377'")
    assert factory_cli.run([str(exe), *BOARD], 5).out == "café \ufffd"
    assert (given[0]["encoding"], given[0]["errors"]) == ("utf-8", "replace")


def test_run_never_raises_on_oserror(monkeypatch):
    def boom(*args, **kwargs):
        raise OSError("zqx")

    monkeypatch.setattr(factory_cli.subprocess, "Popen", boom)
    ran = factory_cli.run(["/x/factory", *BOARD], 1)
    assert (ran.ok, ran.why) == (False, "could not run")
