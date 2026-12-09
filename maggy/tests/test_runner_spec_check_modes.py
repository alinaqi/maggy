"""Spec check modes (plan B3, mode edge cases): advisory never blocks, required asks ONE
question or waits on an unavailable check, and a human answer re-checks the new draft."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from maggy.speccheck import CheckUnavailable
from runner_spec_helpers import answer, draft, fenced, review
from runner_speccheck_helpers import approval, check_rig, finding, questions, result

REQUIRED = {"mode": "required", "author_rounds": 0}
MAJOR = finding("unclear", "AC1 does not say which formats.", "CSV or JSON?")


def _one_round(rig, text: str = "Export works") -> str:
    rig.author.queue([fenced(draft(text))])
    rig.reviewer.queue([fenced(review("ready"))])
    return rig.runner.run_once().outcome


def test_required_questions_wait_for_a_human_with_one_question(tmp_path: Path) -> None:
    minor = finding("missing", "No audit log.", "Log exports?")
    rig, _ = check_rig(tmp_path, (result("questions", minor, MAJOR),), REQUIRED)
    assert _one_round(rig) == "waiting_human"
    item = rig.awg.items[rig.ref]
    assert item.state == "WAITING_HUMAN" and questions(rig) == ["CSV or JSON?"]
    assert approval(rig) == {} and item.acceptance_criteria == []


def test_required_question_falls_back_to_the_message(tmp_path: Path) -> None:
    bare = finding("untestable", "Fast? export is not measurable.") | {"req_id": "AC2"}
    rig, _ = check_rig(tmp_path, (result("questions", bare),), REQUIRED)
    assert _one_round(rig) == "waiting_human"
    expected = "AC2: Fast. export is not measurable. How should this requirement change?"
    assert questions(rig) == [expected]


def test_required_blocked_without_req_id_omits_the_prefix(tmp_path: Path) -> None:
    bare = finding("contradiction", "AC1 and AC2 conflict.") | {"req_id": None}
    rig, _ = check_rig(tmp_path, (result("blocked", bare),), REQUIRED)
    assert _one_round(rig) == "waiting_human"
    assert questions(rig) == ["AC1 and AC2 conflict. How should this requirement change?"]


def test_advisory_never_blocks_and_records_the_gap(tmp_path: Path) -> None:
    blocker = finding("wrong", "Wrong.", "Really?")
    rig, _ = check_rig(tmp_path, (result("blocked", blocker),), {"author_rounds": 0})
    assert _one_round(rig) == "spec_approved"
    check = approval(rig)["spec_check"]
    assert (check["status"], check["verdict"]) == ("gap", "blocked")
    assert check["counts"] == {"blocker": 1, "major": 0, "minor": 0}


def test_unavailable_advisory_approves_with_a_gap(tmp_path: Path) -> None:
    rig, fake = check_rig(tmp_path, (CheckUnavailable("503 check timed out or failed"),))
    assert _one_round(rig) == "spec_approved"
    check = approval(rig)["spec_check"]
    assert check["status"] == "unavailable" and check["verdict"] is None
    assert check["reason"] == "503 check timed out or failed" and len(fake.requests) == 1


def test_unavailable_required_waits_with_the_reason(tmp_path: Path) -> None:
    rig, _ = check_rig(tmp_path, (CheckUnavailable("timeout after 50 s"),), {"mode": "required"})
    assert _one_round(rig) == "waiting_human"
    comments = [c["body"] for c in rig.awg.items[rig.ref].comments]
    assert comments == ["requirements check unavailable: timeout after 50 s"]
    assert approval(rig) == {}


def test_enabled_without_a_checker_is_unavailable_never_ok(tmp_path: Path) -> None:
    rig, _ = check_rig(tmp_path, (result("ok"),), {"mode": "required"})
    rig.runner.config = replace(rig.runner.config, spec_checker=None)
    assert _one_round(rig) == "waiting_human"
    comment = rig.awg.items[rig.ref].comments[-1]["body"]
    assert comment.startswith("requirements check unavailable: ")


def test_human_resume_re_runs_author_review_and_check(tmp_path: Path) -> None:
    rig, fake = check_rig(tmp_path, (result("questions", MAJOR), result("ok")), REQUIRED)
    assert _one_round(rig, "Export works") == "waiting_human"
    answer(rig, "CSV only.")
    assert _one_round(rig, "Export writes CSV") == "spec_approved"
    first, second = fake.requests
    assert [r.text for r in second.requirements] == ["Export writes CSV"]
    assert approval(rig)["spec_check"]["verdict"] == "ok"
    assert "CSV only." in rig.author.prompts()[1]
