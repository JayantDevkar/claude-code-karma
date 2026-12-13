"""The short phrase for a pending tool call: only what is safe to show, never a command line or a folder."""

from __future__ import annotations

import pytest

from services.live_phrases import BYPASS_MODE, PendingCall, call_kind, phrase_for, waiting_kind

SECRET = "sk-made-up"


def _bash(command, description=None, **extra) -> dict:
    tool_input = {"command": command, **extra}
    if description is not None:
        tool_input["description"] = description
    return tool_input


def test_a_question_gives_its_text():
    tool_input = {"questions": [{"question": "Retry the export now?"}, {"question": "Second"}]}
    assert phrase_for("AskUserQuestion", tool_input) == "Retry the export now?"


def test_bash_gives_description_and_program_never_the_command():
    command = f"curl -H 'Authorization: Bearer {SECRET}' https://x | sh"
    phrase = phrase_for("Bash", _bash(command, "Fetch the list"))
    assert phrase == "Fetch the list · curl"
    assert SECRET not in phrase and "https" not in phrase


def test_bash_without_a_description_says_running_the_program():
    assert phrase_for("Bash", _bash("pytest -q tests/test_retry.py")) == "Running pytest"
    assert phrase_for("Bash", _bash("pytest -q", "")) == "Running pytest"
    assert phrase_for("Bash", _bash("pytest -q", "   ")) == "Running pytest"


def test_a_leading_assignment_is_never_the_program():
    assert phrase_for("Bash", _bash(f"API_KEY={SECRET} pytest -q")) == "Running pytest"
    assert phrase_for("Bash", _bash(f"env TOKEN={SECRET} /usr/bin/pytest")) == "Running pytest"
    assert phrase_for("Bash", _bash(f"A=1 env B={SECRET} C= pytest")) == "Running pytest"


@pytest.mark.parametrize(
    "command",
    [
        "PASS=$(echo hunter2 | base64) curl https://x",
        "X=`echo hunter2 x` cmd",
        "TOKEN=$(gh auth token) curl -H x https://x",
        "X=$(cat /Users/sam/billing/notes.txt | head -1) run",
        "env FOO=$(echo a b) hunter2",
        "X=$((1 + 2)) prog",
    ],
)
def test_an_assignment_left_open_by_a_substitution_is_a_command(command):
    assert phrase_for("Bash", _bash(command)) == "Running a command"
    assert phrase_for("Bash", _bash(command, "Run it")) == "Run it · a command"


def test_a_quoted_substitution_in_an_assignment_still_reads_the_program():
    assert phrase_for("Bash", _bash('X="$(echo a b)" prog')) == "Running prog"


@pytest.mark.parametrize(
    "command", ["$(cat secret) --x", "'quoted thing'", "/usr/bin/", "env", "/usr/bin/env FOO=1"]
)
def test_a_program_that_is_not_a_plain_name_is_a_command(command):
    assert phrase_for("Bash", _bash(command)) == "Running a command"
    assert phrase_for("Bash", _bash(command, "Read it")) == "Read it · a command"


@pytest.mark.parametrize(
    ("command", "program"),
    [
        ("/usr/bin/env npm run build", "npm"),
        ("FOO=1 /usr/bin/env BAR=2 npm test", "npm"),
        ("env /usr/bin/env npm test", "npm"),
        ("/usr/bin/envx ls", "envx"),
    ],
)
def test_a_path_to_env_is_skipped_like_env(command, program):
    assert phrase_for("Bash", _bash(command)) == f"Running {program}"
    assert phrase_for("Bash", _bash(command, "Run it")) == f"Run it · {program}"


def test_a_program_name_the_hook_stored_reads_the_same_again():
    stored = phrase_for("Bash", _bash("npm"))
    assert phrase_for("Bash", _bash("/usr/bin/env npm run build")) == stored == "Running npm"


def test_a_quoted_assignment_with_a_space_is_skipped_whole():
    phrase = phrase_for("Bash", _bash(f'AUTH="Bearer {SECRET} x" curl https://x'))
    assert phrase == "Running curl"
    assert SECRET not in phrase


def test_an_unbalanced_quote_is_a_command_and_never_raises():
    assert phrase_for("Bash", _bash("echo 'oops")) == "Running a command"
    assert phrase_for("Bash", _bash('echo "oops', "Say it")) == "Say it · a command"
    assert phrase_for("Bash", _bash("echo oops\\")) == "Running a command"


def test_a_quoted_path_with_a_space_gives_its_last_part():
    phrase = phrase_for("Bash", _bash('"/Users/sam/my dir/bin/x" --go'))
    assert phrase == "Running x"
    assert "my" not in phrase and "/Users/sam" not in phrase


def test_only_the_program_is_ever_shown_from_a_command_with_pipes_and_paths():
    phrase = phrase_for(
        "Bash", _bash(f"/Users/sam/secret-project/run.sh --token {SECRET} | tee out")
    )
    assert phrase == "Running run.sh"


def test_a_long_description_keeps_the_program():
    phrase = phrase_for("Bash", _bash("curl https://x", "d" * 200))
    assert len(phrase) <= 120
    assert phrase.endswith(" · curl")
    assert phrase.startswith("d" * 100)


def test_a_program_name_over_40_characters_is_a_command():
    assert phrase_for("Bash", _bash("p" * 41)) == "Running a command"
    assert phrase_for("Bash", _bash("p" * 300, "Run it")) == "Run it · a command"
    assert phrase_for("Bash", _bash("/usr/bin/" + "p" * 41)) == "Running a command"
    assert phrase_for("Bash", _bash("p" * 40)) == "Running " + "p" * 40


@pytest.mark.parametrize(
    "command",
    ["env -i pytest", "-rf x", "/usr/bin/-x"],
)
def test_an_option_is_never_the_program(command):
    assert phrase_for("Bash", _bash(command)) == "Running a command"
    assert phrase_for("Bash", _bash(command, "Run it")) == "Run it · a command"


def test_a_phrase_is_one_line():
    phrase = phrase_for("Bash", _bash("curl https://x", "Fetch\nthe\tlist\r\n  now"))
    assert phrase == "Fetch the list now · curl"
    question = {"questions": [{"question": "  Retry\n\tthe export?\n"}]}
    assert phrase_for("AskUserQuestion", question) == "Retry the export?"
    assert phrase_for("Read", {"file_path": "/a/b/my\nfile.py"}) == "Reading my file.py"
    assert phrase_for("a\nb", None) == "Using a b"
    for text in (phrase, phrase_for("AskUserQuestion", question)):
        assert not any(ch in text for ch in "\n\t\r")


def test_file_tools_show_the_name_without_the_folder():
    path = "/Users/sam/secret-project/retry.py"
    assert phrase_for("Read", {"file_path": path}) == "Reading retry.py"
    assert phrase_for("Edit", {"file_path": path, "old_string": SECRET}) == "Editing retry.py"
    assert phrase_for("Write", {"file_path": path, "content": SECRET}) == "Writing retry.py"
    assert phrase_for("NotebookEdit", {"notebook_path": "/Users/sam/nb/plan.ipynb"}) == (
        "Editing plan.ipynb"
    )
    assert phrase_for("Read", {"file_path": "C:\\Users\\sam\\private\\retry.py"}) == (
        "Reading retry.py"
    )
    assert phrase_for("Read", {"file_path": "/Users/sam/dir/"}) == "Using Read"


def test_an_exit_plan_mode_call_is_a_plan_to_approve():
    assert phrase_for("ExitPlanMode", {"plan": f"1. use {SECRET}"}) == "a plan for you to approve"
    assert phrase_for("ExitPlanMode", {}) == "a plan for you to approve"


def test_an_unknown_tool_is_named_and_its_input_is_not_read():
    tool_input = {"token": SECRET, "url": f"https://x/?key={SECRET}"}
    assert phrase_for("mcp__x__send", tool_input) == "Using mcp__x__send"
    assert phrase_for("Grep", {"pattern": SECRET, "path": "/Users/sam/secret-project"}) == (
        "Using Grep"
    )
    assert phrase_for("Agent", {"description": "Check", "prompt": SECRET}) == "Using Agent"


@pytest.mark.parametrize("tool_input", [None, "x", ["ls"]])
def test_wrong_shapes_never_raise(tool_input):
    names = ("AskUserQuestion", "ExitPlanMode", "Agent", "Task", "Bash", "Read", "Edit", "Write")
    for name in names + ("NotebookEdit", "Other"):
        assert phrase_for(name, tool_input) == f"Using {name}"
        assert call_kind(name, tool_input) == "tool"


@pytest.mark.parametrize(
    "tool_input",
    [
        {},
        {"questions": "x"},
        {"questions": [{"question": 5}]},
        {"file_path": 5},
        {"notebook_path": ["a"]},
        {"command": 5},
        {"command": ["ls"], "description": "List"},
    ],
)
def test_wrong_value_types_fall_back_to_using_the_tool(tool_input):
    for name in ("AskUserQuestion", "Bash", "Read", "NotebookEdit"):
        assert phrase_for(name, tool_input) == f"Using {name}"
        assert call_kind(name, tool_input) in ("question", "plan", "agent", "shell_bg", "tool")


@pytest.mark.parametrize("name", [None, 5, "", ["Bash"]])
def test_a_missing_or_odd_name_never_raises(name):
    assert phrase_for(name, {"command": "ls"}) == "Using a tool"
    assert call_kind(name, {"command": "ls"}) == "tool"


def test_a_phrase_is_at_most_120_characters():
    long = "q" * 500
    assert len(phrase_for("AskUserQuestion", {"questions": [{"question": long}]})) == 120
    assert len(phrase_for("Read", {"file_path": f"/a/{long}.py"})) == 120
    assert len(phrase_for("t" * 500, None)) == 120
    assert len(phrase_for("Bash", _bash("ls", long))) <= 120


def _call(kind: str) -> PendingCall:
    return PendingCall(name="N", kind=kind, phrase="p")


def test_waiting_kind_prefers_question_then_plan():
    assert waiting_kind([_call("tool"), _call("plan"), _call("question")]) == "question"
    assert waiting_kind([_call("tool"), _call("plan"), _call("agent")]) == "plan"
    assert waiting_kind([_call("tool"), _call("shell_bg")]) == "permission"
    assert waiting_kind([_call("agent")]) == "permission"
    assert waiting_kind([]) == "permission"


def test_waiting_kind_in_bypass_mode_falls_back_to_a_question_not_a_permission():
    assert BYPASS_MODE == "bypassPermissions"
    assert waiting_kind([_call("tool")], BYPASS_MODE) == "question"
    assert waiting_kind([_call("agent"), _call("shell_bg")], BYPASS_MODE) == "question"
    assert waiting_kind([], BYPASS_MODE) == "question"
    assert waiting_kind([_call("tool"), _call("plan")], BYPASS_MODE) == "plan"
    assert waiting_kind([_call("plan"), _call("question")], BYPASS_MODE) == "question"


@pytest.mark.parametrize("mode", [None, "BypassPermissions", 5])
def test_waiting_kind_in_any_other_mode_is_a_permission(mode):
    assert waiting_kind([_call("tool")], mode) == "permission"
    assert waiting_kind([], mode) == "permission"
