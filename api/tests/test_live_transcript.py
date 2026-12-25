"""Tool calls still pending in a session transcript, read from its tail."""

from __future__ import annotations

import builtins
import json
from pathlib import Path

import pytest

from services import live_transcript
from services.live_phrases import PendingCall
from services.live_transcript import pending_calls, pending_tool_names, subagent_transcript_path


@pytest.fixture(autouse=True)
def _clear_cache():
    live_transcript._pending_cache.clear()
    yield
    live_transcript._pending_cache.clear()


def _use(tool_id: str, name: str = "Bash") -> dict:
    return {
        "type": "assistant",
        "message": {
            "role": "assistant",
            "content": [{"type": "tool_use", "id": tool_id, "name": name, "input": {}}],
        },
    }


def _result(tool_id: str) -> dict:
    return {
        "type": "user",
        "message": {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": tool_id, "content": "ok"}],
        },
    }


def _write(path: Path, *lines: dict | str) -> Path:
    path.write_text("\n".join(x if isinstance(x, str) else json.dumps(x) for x in lines) + "\n")
    return path


def test_unanswered_tool_use_is_pending(tmp_path):
    path = _write(tmp_path / "s.jsonl", _use("t1"))
    assert pending_tool_names(str(path)) == ["Bash"]


def test_answered_tool_use_is_not_pending(tmp_path):
    path = _write(tmp_path / "s.jsonl", _use("t1"), _result("t1"))
    assert pending_tool_names(str(path)) == []


def test_parallel_calls_only_unanswered_one_is_pending(tmp_path):
    path = _write(tmp_path / "s.jsonl", _use("t1", "Bash"), _use("t2", "Read"), _result("t2"))
    assert pending_tool_names(str(path)) == ["Bash"]


def test_pending_names_keep_file_order(tmp_path):
    path = _write(tmp_path / "s.jsonl", _use("t1", "Bash"), _use("t2", "Read"))
    assert pending_tool_names(str(path)) == ["Bash", "Read"]


def test_assistant_message_split_over_lines_and_one_result_line_for_several(tmp_path):
    path = _write(
        tmp_path / "s.jsonl",
        _use("t1", "Bash"),
        _use("t2", "Read"),
        {
            "type": "user",
            "message": {
                "role": "user",
                "content": [
                    {"type": "tool_result", "tool_use_id": "t1", "content": "a"},
                    {"type": "tool_result", "tool_use_id": "t2", "content": "b"},
                ],
            },
        },
        _use("t3", "Grep"),
    )
    assert pending_tool_names(str(path)) == ["Grep"]


def test_multiple_tool_use_blocks_in_one_line(tmp_path):
    entry = _use("t1", "Bash")
    entry["message"]["content"].append(
        {"type": "tool_use", "id": "t2", "name": "Read", "input": {}}
    )
    path = _write(tmp_path / "s.jsonl", entry, _result("t1"))
    assert pending_tool_names(str(path)) == ["Read"]


def test_user_message_with_plain_string_content_is_ignored(tmp_path):
    prompt = {"type": "user", "message": {"role": "user", "content": "run the tests"}}
    path = _write(tmp_path / "s.jsonl", _use("t1"), prompt)
    assert pending_tool_names(str(path)) == ["Bash"]


def test_prefilter_hit_outside_a_content_list_is_ignored(tmp_path):
    prompt = {"type": "user", "subtype": "tool_use", "message": {"role": "user", "content": "x"}}
    path = _write(tmp_path / "s.jsonl", _use("t1"), prompt)
    assert pending_tool_names(str(path)) == ["Bash"]


def test_other_line_types_blank_and_malformed_lines_are_skipped(tmp_path):
    path = _write(
        tmp_path / "s.jsonl",
        {"type": "system", "subtype": "bridge_status"},
        "",
        '{"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t0"',
        "[1, 2, 3]",
        '"tool_use"',
        {"type": "assistant", "message": "tool_use"},
        {"type": "assistant", "message": {"content": "tool_result"}},
        {"type": "assistant", "message": {"content": ["tool_use", None, 3]}},
        _use("t1"),
    )
    assert pending_tool_names(str(path)) == ["Bash"]


def test_non_utf8_line_is_skipped(tmp_path):
    path = tmp_path / "s.jsonl"
    path.write_bytes(b'{"type":"tool_use","x":"\xff\xfe"}\n' + json.dumps(_use("t1")).encode())
    assert pending_tool_names(str(path)) == ["Bash"]


def test_api_request_blob_tool_use_is_ignored(tmp_path):
    blob = {"type": "api-request-blob", "message": _use("t9", "Edit")["message"]}
    path = _write(tmp_path / "s.jsonl", blob)
    assert pending_tool_names(str(path)) == []


@pytest.mark.parametrize("line_type", ["system", "progress", "summary", "attachment"])
def test_only_assistant_and_user_lines_count(tmp_path, line_type):
    use = {"type": line_type, "message": _use("t9", "Edit")["message"]}
    path = _write(
        tmp_path / "s.jsonl",
        use,
        _use("t1"),
        {"type": line_type, "message": _result("t1")["message"]},
    )
    assert pending_tool_names(str(path)) == ["Bash"]


def test_api_request_blob_tool_result_does_not_clear_a_real_pending_call(tmp_path):
    blob = {"type": "api-request-blob", "message": _result("t1")["message"]}
    path = _write(tmp_path / "s.jsonl", _use("t1"), blob)
    assert pending_tool_names(str(path)) == ["Bash"]


def test_tool_use_without_id_is_ignored(tmp_path):
    no_id = {
        "type": "assistant",
        "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {}}]},
    }
    empty_id = _use("", "Read")
    path = _write(tmp_path / "s.jsonl", no_id, empty_id)
    assert pending_tool_names(str(path)) == []


def test_tool_use_without_name_is_pending_with_empty_name(tmp_path):
    nameless = {
        "type": "assistant",
        "message": {"content": [{"type": "tool_use", "id": "t1", "input": {}}]},
    }
    path = _write(tmp_path / "s.jsonl", nameless)
    assert pending_tool_names(str(path)) == [""]


def test_tool_result_without_matching_tool_use_is_a_no_op(tmp_path):
    path = _write(tmp_path / "s.jsonl", _result("ghost"), _use("t1"))
    assert pending_tool_names(str(path)) == ["Bash"]


def test_tool_result_with_unhashable_id_is_skipped(tmp_path):
    odd = {
        "type": "user",
        "message": {"content": [{"type": "tool_result", "tool_use_id": ["x"], "content": ""}]},
    }
    path = _write(tmp_path / "s.jsonl", _use("t1"), odd)
    assert pending_tool_names(str(path)) == ["Bash"]


def test_missing_empty_and_none_path_return_none(tmp_path):
    assert pending_tool_names(str(tmp_path / "nope.jsonl")) is None
    assert pending_tool_names("") is None
    assert pending_tool_names(None) is None


def test_unreadable_path_returns_none(tmp_path):
    assert pending_tool_names(str(tmp_path)) is None


def test_empty_file_has_nothing_pending(tmp_path):
    path = tmp_path / "s.jsonl"
    path.write_text("")
    assert pending_tool_names(str(path)) == []


def test_tail_window_finds_pending_call_near_the_end(tmp_path, monkeypatch):
    early = json.dumps(_use("t0", "Edit"))
    filler = [json.dumps({"type": "system", "pad": "x" * 200}) for _ in range(20)]
    path = _write(tmp_path / "s.jsonl", early, *filler, _use("t1", "Bash"))
    monkeypatch.setattr(live_transcript, "TAIL_BYTES", 1000)
    assert pending_tool_names(str(path)) == ["Bash"]


def test_tail_window_truncated_first_line_does_not_break_parsing(tmp_path, monkeypatch):
    big = json.dumps({"type": "assistant", "message": {"content": ["x" * 3000]}})
    path = _write(tmp_path / "s.jsonl", big, _use("t1", "Bash"))
    monkeypatch.setattr(live_transcript, "TAIL_BYTES", 600)
    assert pending_tool_names(str(path)) == ["Bash"]


def test_tail_window_drops_the_partial_line_even_when_it_embeds_a_tool_use(tmp_path, monkeypatch):
    straddling = json.dumps(_use("t0", "Edit")) + " " * 2000
    path = _write(tmp_path / "s.jsonl", straddling, _use("t1", "Bash"))
    size = path.stat().st_size
    monkeypatch.setattr(live_transcript, "TAIL_BYTES", size - 50)
    assert pending_tool_names(str(path)) == ["Bash"]


def test_tail_window_does_not_see_an_early_pending_call(tmp_path, monkeypatch):
    pad = [json.dumps({"type": "system", "pad": "x" * 200}) for _ in range(20)]
    path = _write(tmp_path / "s.jsonl", _use("t0", "Edit"), *pad)
    monkeypatch.setattr(live_transcript, "TAIL_BYTES", 1000)
    assert pending_tool_names(str(path)) == []
    monkeypatch.setattr(live_transcript, "TAIL_BYTES", 1_000_000)
    live_transcript._pending_cache.clear()
    assert pending_tool_names(str(path)) == ["Edit"]


def test_unchanged_file_is_not_reopened(tmp_path, monkeypatch):
    path = _write(tmp_path / "s.jsonl", _use("t1"))
    opened: list = []
    real_open = builtins.open

    def counting_open(file, *args, **kwargs):
        if str(file) == str(path):
            opened.append(file)
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", counting_open)
    assert pending_tool_names(str(path)) == ["Bash"]
    assert pending_tool_names(str(path)) == ["Bash"]
    assert len(opened) == 1


def test_cached_result_is_a_copy(tmp_path):
    path = _write(tmp_path / "s.jsonl", _use("t1"))
    pending_tool_names(str(path)).append("junk")
    assert pending_tool_names(str(path)) == ["Bash"]


def test_appended_result_invalidates_the_cache(tmp_path):
    path = _write(tmp_path / "s.jsonl", _use("t1"))
    assert pending_tool_names(str(path)) == ["Bash"]
    with open(path, "a") as f:
        f.write(json.dumps(_result("t1")) + "\n")
    assert pending_tool_names(str(path)) == []


def test_subagent_transcript_path():
    assert subagent_transcript_path("/p/proj/abc.jsonl", "a1") == Path(
        "/p/proj/abc/subagents/agent-a1.jsonl"
    )


def _use_with(tool_id: str, name: str, tool_input) -> dict:
    return {
        "type": "assistant",
        "message": {
            "content": [{"type": "tool_use", "id": tool_id, "name": name, "input": tool_input}]
        },
    }


def test_pending_calls_are_the_calls_with_no_result(tmp_path):
    read = _use_with("t1", "Read", {"file_path": "/Users/sam/billing/retry.py"})
    run = _use_with(
        "t2",
        "Bash",
        {"command": "pytest -q tests/test_retry.py", "description": "Run the retry tests"},
    )
    path = _write(tmp_path / "s.jsonl", read, run, _result("t1"))
    assert pending_calls(str(path)) == [
        PendingCall(name="Bash", kind="tool", phrase="Run the retry tests · pytest")
    ]


def test_a_missing_transcript_gives_none(tmp_path):
    assert pending_calls(str(tmp_path / "nope.jsonl")) is None
    assert pending_calls(str(tmp_path)) is None
    assert pending_calls("") is None
    assert pending_calls(None) is None


def test_a_half_written_last_line_is_skipped(tmp_path):
    path = tmp_path / "s.jsonl"
    done = json.dumps(_use_with("t1", "Read", {"file_path": "/Users/sam/export-api/main.py"}))
    half = '{"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t2", "name": "Bash", "input": {"comm'
    path.write_text(done + "\n" + half)
    assert pending_calls(str(path)) == [
        PendingCall(name="Read", kind="tool", phrase="Reading main.py")
    ]


def test_the_cache_never_holds_a_tool_input(tmp_path):
    secret = "sk-made-up"
    call = _use_with(
        "t1", "Bash", {"command": f"API_KEY={secret} curl https://x", "description": "Fetch"}
    )
    path = _write(tmp_path / "s.jsonl", call)
    assert pending_calls(str(path)) == [
        PendingCall(name="Bash", kind="tool", phrase="Fetch · curl")
    ]
    entry = live_transcript._pending_cache.get(str(path))
    assert secret not in repr(entry)
    assert all(isinstance(c, PendingCall) for c in entry[2])
