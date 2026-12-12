"""plan_approval and cron_state_capture read hook JSON (UTF-8) on a cp1252 locale."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

_hooks_dir = Path(__file__).resolve().parent.parent
if str(_hooks_dir) not in sys.path:
    sys.path.insert(0, str(_hooks_dir))

import cron_state_capture
import plan_approval

CWD = "/Users/José/Ásia"


def _cp1252_stdin(payload: dict) -> io.TextIOWrapper:
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return io.TextIOWrapper(io.BytesIO(raw), encoding="cp1252")


def test_plan_approval_reads_non_ascii_hook_input(monkeypatch, capsys):
    payload = {"tool_name": "Read", "cwd": CWD}
    monkeypatch.setattr(sys, "stdin", _cp1252_stdin(payload))
    plan_approval.main()
    assert json.loads(capsys.readouterr().out) == {"continue": True}


def test_cron_state_capture_reads_non_ascii_hook_input(monkeypatch, tmp_path):
    monkeypatch.setattr(cron_state_capture, "STATE_ROOT", tmp_path)
    monkeypatch.setattr(cron_state_capture, "ERROR_LOG", tmp_path / ".errors.log")
    payload = {"tool_name": "CronList", "session_id": "s1", "cwd": CWD}
    monkeypatch.setattr(sys, "stdin", _cp1252_stdin(payload))
    assert cron_state_capture.main() == 0
    record = json.loads((tmp_path / "s1" / "events.jsonl").read_text(encoding="utf-8"))
    assert record["cwd"] == CWD
