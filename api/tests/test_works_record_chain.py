"""Tests for the chain fields of one Work (services/works_record.py), read from today's record."""

import copy
import json
from pathlib import Path

from services.works_record import COMMITS_SHOWN, STAGES, _cut_and_count, normalize

FIXTURE = Path(__file__).parent / "fixtures" / "works_older.json"
LEAD = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
EXPORTER = "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee"
COLLECTOR = "cccccccc-cccc-cccc-cccc-cccccccccccc"


def raw_work() -> dict:
    return json.loads(FIXTURE.read_text())[0]


def older(**changes):
    raw = raw_work()
    for key, value in changes.items():
        if value is ...:
            del raw[key]
        else:
            raw[key] = value
    return normalize(raw)


def ticket(work: dict, key: str) -> dict:
    return next(t for t in work["tickets"] if t["key"] == key)


def test_older_output_sets_read_older():
    work, problems = older()
    assert work["read"] == "older"
    assert problems == []


def test_raw_session_ids_do_not_reach_the_model():
    assert len(raw_work()["sessions"]) == 2
    work, _ = older()
    assert work["sessions"] == []


def test_older_stage_is_one_stop_labelled_latest_commit():
    work, _ = older()
    eng_102 = ticket(work, "ENG-102")
    stage = {
        "stage": "dev",
        "at": "2026-12-06T08:00:00Z",
        "at_kind": "latest_commit",
        "lost": False,
    }
    assert eng_102["stages"] == [stage]
    assert eng_102["reached"] == "dev"
    assert eng_102["branches"][0]["stages"] == [stage]
    assert ticket(work, "ENG-101")["reached"] == "main"


def test_older_ticket_with_a_branch_and_no_reached_is_unread():
    eng_103 = ticket(older()[0], "ENG-103")
    assert eng_103["unread"] is True
    assert eng_103["stages"] == []
    assert eng_103["branches"][0]["stages"] == []


def test_older_ticket_with_no_branch_is_not_unread():
    eng_104 = ticket(older()[0], "ENG-104")
    assert eng_104["unread"] is False
    assert eng_104["reached"] == ""
    assert eng_104["stages"] == []
    assert ticket(older()[0], "ENG-102")["unread"] is False


def test_older_commits_come_from_activity_by_timing():
    commits = ticket(older()[0], "ENG-102")["commits"]
    assert [(c["sha"], c["session"], c["way"], c["found"]) for c in commits] == [
        ("2222222bbbb", LEAD, "timing", "here"),
        ("3333333cccc", EXPORTER, "timing", "here"),
        ("4444444dddd", "", "none", "here"),
    ]
    assert commits[1]["branches"] == ["sam/eng-102-export"]
    assert commits[0]["subject"] == "Write the export in one pass"
    assert (commits[1]["raw_way"], commits[1]["raw_found"]) == ("", "")


def test_older_credit_names_come_from_lead_and_peers():
    work, _ = older()
    assert [c["who"] for c in ticket(work, "ENG-102")["commits"]] == [
        "export-lead",
        "eng-100-exporter",
        "",
    ]
    assert ticket(work, "ENG-101")["commits"][0]["who"] == "eng-100-collector"


def test_older_copies_are_kept_in_lists():
    eng_102 = ticket(older()[0], "ENG-102")
    copy_onto_dev, original, _ = eng_102["commits"]
    assert copy_onto_dev["copied_from"] == "3333333cccc"
    assert original["copied_from"] == ""
    assert eng_102["commit_count"] == 3


def test_older_counts_leave_out_copies():
    work, _ = older()
    assert work["unknown_commits"] == 1
    assert work["repo_credits"] == [
        {
            "repo": "exporter",
            "session": EXPORTER,
            "who": "eng-100-exporter",
            "commits": 1,
            "timing": 1,
            "last_at": "2026-12-05T16:00:00Z",
        },
        {
            "repo": "collector",
            "session": COLLECTOR,
            "who": "eng-100-collector",
            "commits": 1,
            "timing": 1,
            "last_at": "2026-12-04T09:00:00Z",
        },
        {
            "repo": "infra",
            "session": LEAD,
            "who": "export-lead",
            "commits": 1,
            "timing": 1,
            "last_at": "2026-12-03T09:00:00Z",
        },
    ]


def test_repo_last_is_the_newest_commit_of_each_repo_copies_included():
    work, _ = older()
    assert [(c["repo"], c["sha"]) for c in work["repo_last"]] == [
        ("exporter", "2222222bbbb"),
        ("collector", "5555555eeee"),
        ("infra", "6666666ffff"),
    ]
    assert work["repo_last"][2]["ticket"] == ""


def test_older_proofs():
    work, problems = older()
    t1, t2 = work["tasks"]
    assert t1["proofs"] == [
        {
            "names": "3333333",
            "branch": "dev",
            "at": "2026-12-06T08:00:00Z",
            "who": "export-lead",
            "way": "timing",
        }
    ]
    assert "ready_done" not in raw_work()["tasks"][1]
    assert t2["proofs"] == []
    assert problems == []


def test_a_commit_with_no_sha_is_left_out_and_said():
    raw = raw_work()
    raw["activity"][2]["sha"] = ""
    work, problems = normalize(raw)
    assert problems == ["1 commit in the record has no sha"]
    eng_102 = ticket(work, "ENG-102")
    assert [c["sha"] for c in eng_102["commits"]] == ["2222222bbbb", "3333333cccc"]
    assert eng_102["commit_count"] == 2
    assert work["unknown_commits"] == 0


def test_repeated_commit_ids_get_a_suffix():
    raw = raw_work()
    raw["activity"].insert(1, copy.deepcopy(raw["activity"][0]))
    ids = [c["id"] for c in ticket(normalize(raw)[0], "ENG-102")["commits"]]
    assert ids[:2] == ["exporter:2222222bbbb:ENG-102", "exporter:2222222bbbb:ENG-102#2"]
    assert len(set(ids)) == len(ids) == 4


def test_lead_busy():
    assert older()[0]["lead_busy"] is True
    assert older(lead_state="idle")[0]["lead_busy"] is False
    assert older(lead_state=...)[0]["lead_busy"] is False


def test_commits_are_cut_to_the_newest_ten_and_all_are_counted():
    raw = raw_work()
    raw["activity"] = [
        {
            "repo": "collector",
            "at": f"2026-12-04T{hour:02d}:00:00Z",
            "sha": f"{hour:07d}",
            "branch": "sam/eng-101-rollups",
            "subject": f"Step {hour}",
            "ticket": "ENG-101",
            "picked_from": "",
            "session": "",
        }
        for hour in range(12)
    ]
    eng_101 = ticket(normalize(raw)[0], "ENG-101")
    assert COMMITS_SHOWN == 10
    assert eng_101["commit_count"] == 12
    assert [c["subject"] for c in eng_101["commits"]] == [f"Step {h}" for h in range(11, 1, -1)]


def test_without_activity_nothing_is_read():
    work, problems = older(activity=...)
    assert work["read"] == "none"
    assert problems == []
    assert ticket(work, "ENG-103").get("unread", False) is False
    assert not any(t.get("stages") or t.get("commits") for t in work["tickets"])
    assert not work.get("repo_credits") and not work.get("repo_last")
    assert work["sessions"] == []


def test_a_stage_with_no_known_name_is_left_out_and_said():
    raw = raw_work()
    raw["tickets"][1]["reached"] = {"stage": "", "sha": "2222222bbbb", "at": "2026-12-06T08:00:00Z"}
    raw["tickets"][1]["branches"][0]["reached"] = {"stage": "staging", "at": "2026-12-06T08:00:00Z"}
    work, problems = normalize(raw)
    eng_102 = ticket(work, "ENG-102")
    assert (eng_102["stages"], eng_102["reached"], eng_102["unread"]) == ([], "", True)
    assert eng_102["branches"][0]["stages"] == []
    assert problems == [
        "1 stage of ENG-102 in the record could not be read",
        "1 stage of the branch sam/eng-102-export in the record could not be read",
    ]


def test_a_bad_reached_does_not_drop_the_ticket():
    raw = raw_work()
    raw["tickets"][1]["reached"] = "dev"
    work, problems = normalize(raw)
    assert [t["key"] for t in work["tickets"]] == ["ENG-101", "ENG-102", "ENG-103", "ENG-104"]
    assert ticket(work, "ENG-102")["unread"] is True
    assert problems == ["1 stage of ENG-102 in the record could not be read"]


def test_a_bad_activity_entry_is_said_and_the_rest_are_read():
    raw = raw_work()
    raw["activity"][3] = "a stray line"
    raw["activity"][1]["subject"] = 7
    work, problems = normalize(raw)
    assert problems == [
        "1 commit in the record could not be read",
        "1 field of the commits in the record could not be read",
    ]
    assert [c["sha"] for c in ticket(work, "ENG-102")["commits"]] == [
        "2222222bbbb",
        "3333333cccc",
        "4444444dddd",
    ]
    assert ticket(work, "ENG-101")["commit_count"] == 0


def test_a_bad_ready_done_is_said_and_the_task_stays():
    raw = raw_work()
    raw["tasks"][0]["ready_done"] = [{"names": "3333333", "sha": "", "branch": "dev"}, "stray"]
    work, problems = normalize(raw)
    assert work["tasks"][0]["proofs"] == []
    assert problems == ["2 delivered commits of t1 in the record could not be read"]


def test_cut_and_count_works_from_any_list_of_commits():
    def commit(sha, at, session="", way="none", copied_from="", repo="exporter", ticket=""):
        return {
            "repo": repo,
            "sha": sha,
            "at": at,
            "ticket": ticket,
            "session": session,
            "way": way,
            "who": "Sam" if session else "",
            "copied_from": copied_from,
        }

    work = {
        "tickets": [{"key": "ENG-102"}, {"key": "ENG-103"}],
        "sessions": [{"id": "s1"}, {"id": "s2"}],
    }
    commits = [
        commit("a1", "2026-12-01", "s1", "output", ticket="ENG-102"),
        commit("b2", "2026-12-03", "s1", "timing", ticket="ENG-102"),
        commit("c3", "2026-12-04", "s1", "timing", copied_from="a1", ticket="ENG-102"),
        commit("d4", "2026-12-02", "s9", "timing", ticket="ENG-103"),
        commit("e5", "2026-12-02"),
        commit("", "2026-12-05", "s2"),
    ]
    problems: list[str] = []
    _cut_and_count(work, commits, problems)
    assert problems == ["1 commit in the record has no sha"]
    assert [(s["id"], s["commits"], s["timing"]) for s in work["sessions"]] == [
        ("s1", 2, 1),
        ("s2", 0, 0),
    ]
    assert work["unknown_commits"] == 1
    assert [
        (r["session"], r["commits"], r["timing"], r["last_at"]) for r in work["repo_credits"]
    ] == [
        ("s1", 2, 1, "2026-12-03"),
        ("s9", 1, 1, "2026-12-02"),
    ]
    assert [c["sha"] for c in work["tickets"][0]["commits"]] == ["c3", "b2", "a1"]
    assert work["tickets"][0]["commit_count"] == 3
    assert [c["sha"] for c in work["repo_last"]] == ["c3"]


def test_the_stages_are_the_four_the_page_knows():
    assert STAGES == ("branch", "pr", "dev", "main")
