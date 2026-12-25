"""Tests for the chain fields of one Work (services/works_record.py), read from the kept chain or today's record."""

import copy
import json
from pathlib import Path

from services.works_record import COMMITS_SHOWN, STAGES, _cut_and_count, normalize

FIXTURE = Path(__file__).parent / "fixtures" / "works_older.json"
KEPT = Path(__file__).parent / "fixtures" / "works_kept.json"
LEAD = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
EXPORTER = "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee"
COLLECTOR = "cccccccc-cccc-cccc-cccc-cccccccccccc"


def sid(c: str) -> str:
    return f"{c * 8}-{c * 4}-{c * 4}-{c * 4}-{c * 12}"


def sha(chars: str) -> str:
    return (chars * 40)[:40]


# In record order; the ids sort differently
KEPT_LEAD, KEPT_COLLECTOR, FIRST, KEPT_EXPORTER, SPARE, MADE, NIGHT, HELPER, STRANGER = (
    sid(c) for c in "528173649"
)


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
            "session": LEAD,
            "raw_way": "",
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


# The kept chain: works_kept.json is one made-up Work in the other repo's sample shape (works_kept_sample.json)


def kept_raw() -> dict:
    return json.loads(KEPT.read_text())[0]


def kept_commit(raw: dict, chars: str, ticket_key: str = "ENG-102") -> dict:
    """The raw kept entry of one commit, found by its sha and ticket."""
    return next(
        c for c in raw["kept"]["commits"] if c["sha"] == sha(chars) and c["ticket"] == ticket_key
    )


def kept(raw: dict | None = None):
    return normalize(raw if raw is not None else kept_raw())


def stop(stage: str, at: str, at_kind: str = "reached", lost: bool = False) -> dict:
    return {"stage": stage, "at": at, "at_kind": at_kind, "lost": lost}


def test_kept_marker_sets_read():
    work, problems = kept()
    assert (work["read"], problems) == ("kept", [])
    both = kept_raw()
    both["activity"] = []
    assert kept(both)[0]["read"] == "kept"
    raw = kept_raw()
    raw["kept"]["present"] = False
    assert kept(raw)[0]["read"] == "none"
    raw["activity"] = []
    assert kept(raw)[0]["read"] == "older"
    del raw["kept"]
    work, problems = kept(raw)
    assert (work["read"], problems) == ("older", [])
    raw["kept"] = "not a chain"
    work, problems = kept(raw)
    assert (work["read"], problems) == ("older", ["the kept chain in the record could not be read"])


def test_ticket_stages_and_reached():
    work, _ = kept()
    eng_101 = ticket(work, "ENG-101")
    assert eng_101["stages"] == [
        stop("branch", "2026-12-02T10:00:00.000Z"),
        stop("pr", "2026-12-03T10:00:00.000Z"),
        stop("dev", "2026-12-04T10:00:00.000Z"),
        stop("main", "2026-12-05T10:00:00.000Z"),
    ]
    assert eng_101["reached"] == "main"
    # The record's furthest stage, though ENG-102 was on dev once
    assert ticket(work, "ENG-102")["reached"] == "pr"
    assert [t["unread"] for t in work["tickets"]] == [False] * 4
    raw = kept_raw()
    raw["tickets"][2]["stages"] = []
    raw["tickets"][2]["reached"] = None
    eng_103 = ticket(kept(raw)[0], "ENG-103")
    assert (eng_103["stages"], eng_103["reached"], eng_103["unread"]) == ([], "", False)
    assert eng_103["branches"][0]["name"] == "sam/eng-103-schedule"


def test_first_seen_and_lost_marks():
    work, _ = kept()
    eng_104 = ticket(work, "ENG-104")
    assert eng_104["stages"] == [stop("branch", "2026-12-06T14:00:00.000Z", "first_seen")]
    assert eng_104["branches"][0]["stages"] == eng_104["stages"]
    eng_102 = ticket(work, "ENG-102")
    assert eng_102["stages"][2] == stop("dev", "2026-12-05T15:00:00.000Z", lost=True)
    assert [s["lost"] for s in eng_102["branches"][0]["stages"]] == [False, False, True]


def test_a_stage_with_no_pr():
    eng_103 = ticket(kept()[0], "ENG-103")
    assert eng_103["stages"] == [
        stop("branch", "2026-12-05T08:00:00.000Z"),
        stop("dev", "2026-12-06T09:00:00.000Z"),
    ]
    assert eng_103["branches"][0]["stages"] == eng_103["stages"]
    assert eng_103["reached"] == "dev"


def test_an_unknown_stage_word_is_left_out_and_said():
    raw = kept_raw()
    raw["tickets"][1]["stages"][1]["stage"] = "staging"
    raw["kept"]["branches"][2]["stages"][0]["at_is"] = "guessed"
    raw["tickets"][3]["reached"]["stage"] = "qa"
    work, problems = kept(raw)
    assert [s["stage"] for s in ticket(work, "ENG-102")["stages"]] == ["branch", "dev"]
    assert ticket(work, "ENG-102")["kept_branches"][0]["stages"] == []
    assert ticket(work, "ENG-104")["reached"] == ""
    assert ticket(work, "ENG-104")["stages"] == [
        stop("branch", "2026-12-06T14:00:00.000Z", "first_seen")
    ]
    assert problems == [
        "1 stage of ENG-102 in the record could not be read",
        "1 stage of the branch sam/eng-102-try in the record could not be read",
        "the furthest stage of ENG-104 in the record could not be read",
    ]


def test_live_and_kept_branches_are_apart():
    work, _ = kept()
    eng_102 = ticket(work, "ENG-102")
    assert [b["name"] for b in eng_102["branches"]] == ["sam/eng-102-write"]
    assert eng_102["kept_branches"] == [
        {
            "name": "sam/eng-102-try",
            "repo": "exporter",
            "pr": "",
            "mark": "history",
            "gone_at": "2026-12-04T10:00:00.000Z",
            "stages": [stop("branch", "2026-12-03T11:00:00.000Z")],
        }
    ]
    eng_101 = ticket(work, "ENG-101")
    assert eng_101["branches"] == []
    assert [(b["name"], b["mark"], b["pr"], b["gone_at"]) for b in eng_101["kept_branches"]] == [
        ("sam/eng-101-rollups", "gone", "PR #41 merged", "2026-12-06T10:00:00.000Z")
    ]
    assert eng_101["kept_branches"][0]["stages"] == eng_101["stages"]
    eng_104 = ticket(work, "ENG-104")
    assert [b["name"] for b in eng_104["branches"]] == ["sam/eng-104-retry"]
    assert [(b["name"], b["mark"], b["pr"]) for b in eng_104["kept_branches"]] == [
        ("sam/eng-104-limits", "origin", "PR #20 open")
    ]
    assert ticket(work, "ENG-103")["kept_branches"] == []


def test_commits_are_counted_then_cut():
    # ENG-102's entries are listed 7 2 d 0 a 5 c 9 1 b 4 8 3 6, neither oldest nor newest first
    assert [c["sha"][0] for c in kept_raw()["kept"]["commits"][:14]] == list("72d0a5c91b4836")
    work, _ = kept()
    eng_102 = ticket(work, "ENG-102")
    assert eng_102["commit_count"] == 14
    assert len(eng_102["commits"]) == COMMITS_SHOWN == 10
    assert [c["sha"] for c in eng_102["commits"]] == [sha(c) for c in "dcba987654"]
    # ENG-103 lists ef, cd, cd again and ab: four entries drawn, three distinct commits counted
    eng_103 = ticket(work, "ENG-103")
    assert (len(eng_103["commits"]), eng_103["commit_count"]) == (4, 3)
    assert eng_102["commits"][0] == {
        "id": f"exporter:{sha('d')}:ENG-102",
        "repo": "exporter",
        "sha": sha("d"),
        "at": "2026-12-06T09:00:00.000Z",
        "subject": "Write the export in one pass",
        "ticket": "ENG-102",
        "branches": ["sam/eng-102-write"],
        "copied_from": "",
        "found": "here",
        "raw_found": "",
        "way": "output",
        "raw_way": "",
        "session": KEPT_EXPORTER,
        "who": "eng-100-exporter",
    }


def test_copies_are_listed_and_not_counted_for_sessions():
    work, _ = kept()
    copy_onto_dev = ticket(work, "ENG-102")["commits"][1]
    assert (copy_onto_dev["sha"], copy_onto_dev["copied_from"], copy_onto_dev["branches"]) == (
        sha("c"),
        sha("7"),
        ["dev"],
    )
    assert (copy_onto_dev["session"], copy_onto_dev["who"]) == (NIGHT, "export-night")
    night = next(s for s in work["sessions"] if s["id"] == NIGHT)
    # b (timing), ab (timing) and ef, counted once though ENG-103 and ENG-104 both list it; the copy c is left out
    assert (night["commits"], night["timing"]) == (3, 2)


def test_commit_ids_are_unique():
    work, _ = kept()
    assert [c["id"] for c in ticket(work, "ENG-103")["commits"]] == [
        f"exporter:{sha('ef')}:ENG-103",
        f"exporter:{sha('cd')}:ENG-103",
        f"exporter:{sha('cd')}:ENG-103#2",
        f"exporter:{sha('ab')}:ENG-103",
    ]
    assert [c["id"] for c in ticket(work, "ENG-104")["commits"]] == [
        f"exporter:{sha('12')}:ENG-104",
        f"exporter:{sha('ef')}:ENG-104",
    ]
    every = [c["id"] for t in work["tickets"] for c in t["commits"]]
    assert len(every) == len(set(every)) == 18


def test_credit_words():
    commits = {c["sha"]: c for c in ticket(kept()[0], "ENG-102")["commits"]}
    assert {
        chars: (commits[sha(chars)]["way"], commits[sha(chars)]["raw_way"]) for chars in "d6b89"
    } == {
        "d": ("output", ""),
        "6": ("moment", ""),
        "b": ("timing", ""),
        "8": ("none", ""),
        "9": ("other", "pairing"),
    }
    assert (commits[sha("8")]["session"], commits[sha("8")]["who"]) == ("", "")


def test_found_words():
    raw = kept_raw()
    kept_commit(raw, "d")["found"] = "stashed"
    work, problems = kept(raw)
    commits = {c["sha"]: c for c in ticket(work, "ENG-102")["commits"]}
    assert {
        chars: (commits[sha(chars)]["found"], commits[sha(chars)]["raw_found"]) for chars in "754d"
    } == {
        "7": ("here", ""),
        "5": ("rewritten", ""),
        "4": ("gone", ""),
        "d": ("other", "stashed"),
    }
    assert problems == []


def test_sessions_in_record_order():
    work, _ = kept()
    assert [
        (
            s["id"],
            s["name"],
            s["how"],
            s["raw_how"],
            s["repo"],
            s["reads_decisions"],
            s["replaced_at"],
        )
        for s in work["sessions"]
    ] == [
        (KEPT_LEAD, "export-lead", "lead", "", "", True, ""),
        (KEPT_COLLECTOR, "eng-100-collector", "agent", "", "collector", True, ""),
        (
            FIRST,
            "eng-100-exporter-first",
            "agent",
            "",
            "exporter",
            False,
            "2026-12-03T08:00:00.000Z",
        ),
        (KEPT_EXPORTER, "eng-100-exporter", "agent", "", "exporter", True, ""),
        (SPARE, "sam-spare", "named", "", "exporter", False, ""),
        (MADE, "", "commit", "", "exporter", False, ""),
        (NIGHT, "export-night", "took_lead", "", "", False, ""),
        (HELPER, "sam-infra", "other", "borrowed", "infra", False, ""),
    ]
    ids = [s["id"] for s in work["sessions"]]
    assert ids != sorted(ids)
    assert [s["id"] for s in work["sessions"] if s["leads"]] == [NIGHT]


def test_lead_reads_decisions_follows_the_leading_session():
    assert kept()[0]["lead_reads_decisions"] is False
    raw = kept_raw()
    sessions = raw["kept"]["sessions"]
    sessions[0]["leads"], sessions[6]["leads"] = True, False
    assert kept(raw)[0]["lead_reads_decisions"] is True
    sessions[0]["leads"] = False
    assert kept(raw)[0]["lead_reads_decisions"] is None


def test_unknown_commits_and_repo_credits():
    work, _ = kept()
    # 8 and cd have no session; the second cd entry is the same commit
    assert work["unknown_commits"] == 2
    assert [
        (r["repo"], r["session"], r["who"], r["commits"], r["timing"], r["last_at"])
        for r in work["repo_credits"]
    ] == [
        ("collector", KEPT_COLLECTOR, "eng-100-collector", 3, 0, "2026-12-07T10:00:00.000Z"),
        ("exporter", STRANGER, "", 1, 0, "2026-12-06T14:00:00.000Z"),
        ("exporter", KEPT_EXPORTER, "eng-100-exporter", 6, 0, "2026-12-06T09:00:00.000Z"),
        # ef (once, newest), b and ab (both timing); the copy c is left out
        ("exporter", NIGHT, "export-night", 3, 2, "2026-12-06T08:00:00.000Z"),
        ("exporter", MADE, "", 1, 0, "2026-12-05T09:00:00.000Z"),
        ("exporter", SPARE, "sam-spare", 1, 0, "2026-12-04T14:00:00.000Z"),
        ("infra", HELPER, "sam-infra", 1, 0, "2026-12-03T13:00:00.000Z"),
        ("exporter", FIRST, "eng-100-exporter-first", 3, 1, "2026-12-02T15:00:00.000Z"),
    ]
    assert [(s["commits"], s["timing"]) for s in work["sessions"]] == [
        (0, 0),
        (3, 0),
        (3, 1),
        (6, 0),
        (1, 0),
        (1, 0),
        (3, 2),
        (1, 0),
    ]


def test_repo_last():
    work, _ = kept()
    assert [(c["repo"], c["sha"], c["ticket"]) for c in work["repo_last"]] == [
        ("collector", sha("34"), ""),
        ("exporter", sha("12"), "ENG-104"),
        ("infra", sha("56"), ""),
    ]


def test_dropped_tickets():
    work, _ = kept()
    assert work["dropped"] == [
        {"key": "ENG-105", "repo": "infra", "title": "Raise job memory", "reached": ""}
    ]
    assert "ENG-105" not in [t["key"] for t in work["tickets"]]


def test_proofs_take_credit_from_the_kept_commit():
    raw = kept_raw()
    done = raw["tasks"][0]["ready_done"]
    # The entry's own session is not what credits it
    done[0]["session"] = KEPT_LEAD
    done.append({**done[0], "names": "fefefef", "sha": sha("fe"), "at": "2026-12-06T12:00:00.000Z"})
    work, problems = kept(raw)
    t1, t2 = work["tasks"]
    assert t1["proofs"] == [
        {
            "names": "7777777",
            "branch": "dev",
            "at": "2026-12-05T15:00:00.000Z",
            "who": "export-night",
            "way": "output",
            "session": NIGHT,
            "raw_way": "",
        },
        {
            "names": "fefefef",
            "branch": "dev",
            "at": "2026-12-06T12:00:00.000Z",
            "who": "",
            "way": "none",
            "session": "",
            "raw_way": "",
        },
    ]
    assert t2["proofs"] == []
    assert problems == []


def test_a_proof_carries_the_session_and_raw_way_of_its_commit():
    raw = kept_raw()
    done = raw["tasks"][0]["ready_done"]
    # a by a listed session with no name; 9 by a way the record words its own way
    done[:] = [
        {**done[0], "names": "aaaaaaa", "sha": sha("a")},
        {**done[0], "names": "9999999", "sha": sha("9")},
    ]
    work, problems = kept(raw)
    assert [
        (p["session"], p["who"], p["way"], p["raw_way"]) for p in work["tasks"][0]["proofs"]
    ] == [
        (MADE, "", "output", ""),
        (SPARE, "sam-spare", "other", "pairing"),
    ]
    assert problems == []


def test_a_commit_with_no_credit_credits_nobody():
    raw = kept_raw()
    del kept_commit(raw, "d")["credit"]
    kept_commit(raw, "6")["credit"] = None
    kept_commit(raw, "b")["credit"] = "lead"
    work, problems = kept(raw)
    commits = {c["sha"]: c for c in ticket(work, "ENG-102")["commits"]}
    for chars in "d6b":
        commit = commits[sha(chars)]
        assert (commit["way"], commit["raw_way"], commit["session"], commit["who"]) == (
            "none",
            "",
            "",
            "",
        )
    # an object with a way the record words its own way stays as written
    assert (commits[sha("9")]["way"], commits[sha("9")]["raw_way"]) == ("other", "pairing")
    assert problems == ["1 field of the commits in the record could not be read"]


def test_a_live_branch_with_no_repo_matches_on_its_tickets_repo():
    before = ticket(kept()[0], "ENG-102")
    raw = kept_raw()
    assert raw["tickets"][1]["key"] == "ENG-102"
    raw["tickets"][1]["branches"][0]["repo"] = ""
    work, problems = kept(raw)
    eng_102 = ticket(work, "ENG-102")
    assert eng_102["branches"][0]["stages"] == before["branches"][0]["stages"] != []
    assert [b["name"] for b in eng_102["kept_branches"]] == ["sam/eng-102-try"]
    assert problems == []


def test_a_dropped_ticket_with_no_key_does_not_silence_a_ticketless_branch():
    raw = kept_raw()
    raw["kept"]["dropped_tickets"].append({"key": "", "repo": "infra", "title": "No key"})
    template = raw["kept"]["branches"][2]
    raw["kept"]["branches"].append({**template, "ticket": "", "name": "sam/no-ticket"})
    _, problems = kept(raw)
    assert problems == ["1 kept branch in the record names a ticket that is not in this Work"]


def test_a_bad_kept_entry_is_said_and_the_ticket_stays():
    raw = kept_raw()
    chain = raw["kept"]
    chain["branches"].append("a stray line")
    chain["branches"][0]["pr"] = {"number": "41", "state": "merged"}
    raw["tickets"][1]["stages"].append("late")
    kept_commit(raw, "0")["credit"] = "lead"
    kept_commit(raw, "4")["subject"] = 5
    chain["commits"].insert(0, 7)
    chain["dropped_tickets"].append(None)
    work, problems = kept(raw)
    assert [t["key"] for t in work["tickets"]] == ["ENG-101", "ENG-102", "ENG-103", "ENG-104"]
    assert [s["stage"] for s in ticket(work, "ENG-102")["stages"]] == ["branch", "pr", "dev"]
    assert ticket(work, "ENG-101")["kept_branches"][0]["pr"] == ""
    assert ticket(work, "ENG-102")["commit_count"] == 14
    # 8 and cd as before, and 0 now that its credit cannot be read
    assert work["unknown_commits"] == 3
    assert len(work["dropped"]) == 1
    assert problems == [
        "1 dropped ticket in the record could not be read",
        "1 kept branch in the record could not be read",
        "1 field of the kept branches in the record could not be read",
        "1 stage of ENG-102 in the record could not be read",
        "1 commit in the record could not be read",
        "2 fields of the commits in the record could not be read",
    ]


def test_tickets_keep_their_own_branches_and_stages_past_bad_entries():
    before = kept()[0]["tickets"]
    raw = kept_raw()
    raw["tickets"].insert(0, "not a ticket")
    twin = copy.deepcopy(raw["tickets"][3])
    twin["stages"] = [
        {
            "stage": "main",
            "at": "2026-12-07T09:00:00.000Z",
            "sha": sha("0"),
            "at_is": "reached",
            "left_at": "",
        }
    ]
    twin["branches"][0]["name"] = "sam/eng-103-twin"
    raw["tickets"].append(twin)
    stray = {**raw["kept"]["branches"][2], "ticket": "ENG-199", "name": "sam/eng-199-elsewhere"}
    raw["kept"]["branches"].append(stray)
    work, problems = kept(raw)
    assert [t["key"] for t in work["tickets"]] == ["ENG-101", "ENG-102", "ENG-103", "ENG-104"]
    for mine, theirs in zip(work["tickets"], before):
        for field in ("stages", "reached", "branches", "kept_branches", "commit_count"):
            assert mine[field] == theirs[field], (mine["key"], field)
    assert problems == [
        "1 ticket in the record could not be read",
        "1 ticket in the record repeats an id",
        "1 kept branch in the record names a ticket that is not in this Work",
    ]


def test_a_session_with_no_id_is_left_out_and_said():
    raw = kept_raw()
    sessions = raw["kept"]["sessions"]
    sessions.insert(2, {"id": "", "name": "ghost", "repo": "exporter", "how": "agent"})
    sessions.append(copy.deepcopy(sessions[0]))
    work, problems = kept(raw)
    assert [s["name"] for s in work["sessions"]] == [s["name"] for s in kept()[0]["sessions"]]
    assert len(work["sessions"]) == 8
    assert problems == [
        "1 session in the record could not be read",
        "1 session in the record repeats an id",
    ]


def test_a_kept_branch_that_does_not_say_how_it_counts_is_left_out_and_said():
    before = kept()[0]
    raw = kept_raw()
    branches = {b["name"]: b for b in raw["kept"]["branches"]}
    del branches["sam/eng-102-try"]["counts"]
    branches["sam/eng-104-limits"]["in_repo"] = "yes"
    # A live branch takes its stages from its kept entry whatever the two flags say
    del branches["sam/eng-102-write"]["counts"], branches["sam/eng-102-write"]["in_repo"]
    work, problems = kept(raw)
    assert ticket(work, "ENG-102")["kept_branches"] == []
    assert ticket(work, "ENG-104")["kept_branches"] == []
    assert ticket(work, "ENG-102")["branches"] == ticket(before, "ENG-102")["branches"]
    assert ticket(work, "ENG-101")["kept_branches"] == ticket(before, "ENG-101")["kept_branches"]
    assert problems == [
        "the branch sam/eng-102-try in the record could not be read",
        "the branch sam/eng-104-limits in the record could not be read",
    ]


def test_a_session_that_does_not_say_whether_it_reads_decisions():
    raw = kept_raw()
    sessions = raw["kept"]["sessions"]
    del sessions[0]["decisions_read"]
    work, problems = kept(raw)
    lead = next(s for s in work["sessions"] if s["id"] == KEPT_LEAD)
    assert (len(work["sessions"]), lead["reads_decisions"]) == (8, False)
    assert (work["lead_reads_decisions"], problems) == (False, [])
    for missing in (..., "yes"):
        raw = kept_raw()
        night = raw["kept"]["sessions"][6]
        if missing is ...:
            del night["decisions_read"]
        else:
            night["decisions_read"] = missing
        work, problems = kept(raw)
        night = next(s for s in work["sessions"] if s["id"] == NIGHT)
        # Still listed with its credit; whether the lead reads decisions is not said
        assert (night["leads"], night["commits"], night["reads_decisions"]) == (True, 3, False)
        assert work["lead_reads_decisions"] is None
        assert problems == ["the record does not say whether the lead's decisions are read"]


def test_a_dropped_tickets_branch_is_left_out_without_a_line():
    raw = kept_raw()
    template = raw["kept"]["branches"][2]
    raw["kept"]["branches"] += [
        {**template, "ticket": "ENG-105", "name": "sam/eng-105-memory", "repo": "infra"},
        {**template, "ticket": "ENG-199", "name": "sam/eng-199-elsewhere"},
    ]
    work, problems = kept(raw)
    names = [b["name"] for t in work["tickets"] for b in t["branches"] + t["kept_branches"]]
    assert "sam/eng-105-memory" not in names and "sam/eng-199-elsewhere" not in names
    assert [d["key"] for d in work["dropped"]] == ["ENG-105"]
    assert problems == ["1 kept branch in the record names a ticket that is not in this Work"]
