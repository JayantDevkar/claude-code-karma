"""Tests for the lead's questions, the handover, the assumptions, the flags and a check's claim (services/works_record.py)."""

import json
import sys
from pathlib import Path

import pytest

from routers.works import Work
from services.works_record import WORK_KEY_RE, normalize

KEPT = Path(__file__).parent.parent / "fixtures" / "works_kept.json"
UNREAD = {"sort": "", "text": "", "to": "", "draft": "", "pick": "", "pick_why": "", "first_at": ""}


def raw_work() -> dict:
    return json.loads(KEPT.read_text())[0]


def step(work: dict, step_id: str) -> dict:
    return next(s for s in work["steps"] if s["id"] == step_id)


def test_every_line_unreadable_still_serves_four_numbers():
    raw = raw_work()
    raw["reports"]["needs_you"]["lines"] = ["a", 5, None, [1]]
    work, problems = normalize(raw)
    assert work["asks"]["lines"] == [{"n": n, "read": False, **UNREAD} for n in (1, 2, 3, 4)]
    assert problems == ["4 lines of the lead's questions in the record could not be read"]


def test_lines_that_are_no_list_are_said():
    raw = raw_work()
    raw["reports"]["needs_you"]["lines"] = "x"
    work, problems = normalize(raw)
    assert work["asks"]["lines"] == []
    assert problems == ["the lines of the lead's questions in the record could not be read"]


def test_reports_of_the_wrong_type_is_said():
    raw = raw_work()
    raw["title"] = "Nightly export"
    raw["reports"] = "x"
    work, problems = normalize(raw)
    assert (work["asks"], work["assumptions"]) == (None, [])
    assert problems == ["the reports in the record could not be read"]
    built = Work.model_validate({**work, "problems": problems})
    assert (built.key, built.title) == ("ENG-100", "Nightly export")


def test_handover_is_served_whole():
    raw = raw_work()
    expected = json.loads(json.dumps(raw["handover"]))
    # Parts no page draws are not served
    raw["handover"].update({"stood": ["a"], "since": "2026-12-01T00:00:00.000Z", "joined": []})
    work, problems = normalize(raw)
    assert work["handover"] == expected
    assert expected["present"] and expected["wrapped"] and expected["went_on"]
    assert expected["newer"]["next"] and len(expected["next"]) == 2 and len(expected["rules"]) == 2
    assert problems == []


def test_a_part_of_the_handover_that_cannot_be_read_is_left_out_and_said():
    raw = raw_work()
    raw["handover"]["newer"] = "x"
    raw["handover"]["rules"][1] = 7
    raw["handover"]["next"] = ["Open the pull request", 3]
    work, problems = normalize(raw)
    handover = work["handover"]
    assert handover["newer"] is None
    assert handover["rules"] == raw["handover"]["rules"][:1]
    assert handover["next"] == []
    assert handover["at"] == raw["handover"]["at"]
    assert sorted(problems) == [
        "1 field of the handover in the record could not be read",
        "1 rule of the handover in the record could not be read",
        "the newer plan of the handover in the record could not be read",
    ]


@pytest.mark.parametrize("word", ["weird", ""])
def test_an_unknown_assumption_state_is_other(word):
    raw = raw_work()
    raw["reports"]["assumptions"][0]["state"] = word
    work, problems = normalize(raw)
    assert (work["assumptions"][0]["state"], work["assumptions"][0]["raw_state"]) == ("other", word)
    assert problems == []


def test_a_bad_assumption_is_left_out_and_said():
    raw = raw_work()
    found = raw["reports"]["assumptions"]
    found[0] = "x"
    found[1]["text"] = 5
    work, problems = normalize(raw)
    assert work["assumptions"] == [{**found[2], "raw_state": ""}]
    assert problems == ["2 assumptions in the record could not be read"]


def test_a_bad_claim_keeps_the_step():
    raw = raw_work()
    raw["steps"][0]["claim"] = "x"
    work, problems = normalize(raw)
    claimed = step(work, "s1")
    assert (claimed["claim_how"], claimed["claim_by"], claimed["claim_at"]) == ("", "", "")
    assert (claimed["id"], claimed["state"], claimed["text"]) == (
        "s1",
        "claimed",
        raw["steps"][0]["text"],
    )
    assert problems == ["the claim of step s1 in the record could not be read"]


def test_flags_absent_is_none_and_present_is_read():
    raw = raw_work()
    work, problems = normalize(raw)
    assert work["flags"] is None
    assert problems == []
    raw["flags"] = {
        "lines": [{"kind": "stale", "text": "No commit for nine days"}, "x"],
        "not_read": ["the billing diary"],
    }
    work, problems = normalize(raw)
    assert work["flags"] == {
        "lines": [{"kind": "stale", "text": "No commit for nine days"}],
        "not_read": ["the billing diary"],
    }
    assert problems == ["1 flag in the record could not be read"]
    raw["flags"] = [1]
    work, problems = normalize(raw)
    assert work["flags"] is None
    assert problems == ["the flags in the record could not be read"]
    assert Work.model_validate({**work, "problems": problems}).flags is None


def test_records_mode_serves_none_and_empty():
    raw = raw_work()
    raw["flags"] = {"lines": [], "not_read": []}
    work, problems = normalize(raw, read_chain=False)
    assert (work["asks"], work["handover"], work["assumptions"], work["flags"]) == (
        None,
        None,
        [],
        None,
    )
    assert problems == []
    built = Work.model_validate({**work, "problems": problems})
    assert (built.asks, built.handover, built.assumptions, built.flags) == (None, None, [], None)


def test_work_key_rule():
    for good in ("ENG-100", "E-1", "A1B2C3D4E5-9999999"):
        assert WORK_KEY_RE.fullmatch(good)
    for bad in ("eng-1", "ENG-1\n", "ENG-1; x", "", "1ENG-1", "ABCDEFGHIJK-1", "ENG-12345678"):
        assert not WORK_KEY_RE.fullmatch(bad)


def test_a_record_cannot_set_what_karma_looks_up(tmp_path, monkeypatch):
    from routers import works

    raw = {
        **raw_work(),
        "lead_state": "not running",
        "lead_cwd": 5,
        "can_continue": "yes",
        "continue_why": 7,
    }
    work, problems = normalize(raw)
    assert not {"lead_cwd", "can_continue", "continue_why"} & work.keys()

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(works, "lead_folder", lambda session_id: str(tmp_path))
    served = works.build_works([raw])[0]
    # The full Work, not the bare one a failed validation leaves
    assert served.problems == problems
    assert len(served.steps) == len(raw["steps"])
    assert (served.lead_cwd, served.can_continue, served.continue_why) == (str(tmp_path), True, "")
