"""Spec stage + requirements check (plan B3): ok, revision rounds, reviewer independence."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from maggy.runner.stages.spec_version import criteria_sha
from maggy.speccheck import FakeSpecChecker, request_sha
from runner_spec_helpers import draft, fenced, make_spec_rig, review
from runner_speccheck_helpers import (
    approval, check_notes, check_rig, finding, questions, result,
)

BLOCKER = finding("wrong", "AC1 stores raw card numbers.", "Should we store a token instead?")


def test_ok_approves_with_spec_check_in_the_decision(tmp_path: Path) -> None:
    rig, fake = check_rig(tmp_path, (result("ok"),))
    rig.author.queue([fenced(draft("Export writes CSV"))])
    rig.reviewer.queue([fenced(review("ready"))])
    assert rig.runner.run_once().outcome == "spec_approved"
    (sent,) = fake.requests
    assert sent.intent.startswith("Export data") and "Let users export data." in sent.intent
    assert [(r.id, r.text) for r in sent.requirements] == [("AC1", "Export writes CSV")]
    assert sent.context.project == "demo" and sent.context.existing_app is True
    data = approval(rig)
    check = data["spec_check"]
    assert check["verdict"] == "ok" and check["status"] == "ok" and check["mode"] == "advisory"
    assert check["counts"] == {"blocker": 0, "major": 0, "minor": 0}
    assert check["model"] == "m-1" and check["contract"] == 1
    assert check["request_sha"] == request_sha(sent)
    assert check["criteria_sha"] == data["criteria_sha"] == criteria_sha(["[AC1] Export writes CSV"])
    assert check["url"] == "https://ideavalidator-web.onrender.com"
    (note,) = check_notes(rig)
    assert note["key"] == f"speccheck:{request_sha(sent)}:{check['response_sha']}"
    assert note["data"]["response"]["verdict"] == "ok"


def test_blocked_then_author_fix_then_ok_approves(tmp_path: Path) -> None:
    rig, fake = check_rig(tmp_path, (result("blocked", BLOCKER), result("ok")))
    rig.author.queue([fenced(draft("Store the card number")), fenced(draft("Store a token"))])
    rig.reviewer.queue([fenced(review("ready")), fenced(review("ready"))])
    assert rig.runner.run_once().outcome == "spec_approved"
    assert len(fake.requests) == 2 and len(rig.reviewer.prompts()) == 2
    revision = rig.author.prompts()[1]
    data_part = revision.split("<untrusted_ticket>", 1)[1]
    assert "AC1 stores raw card numbers." in data_part
    assert "AC1 stores raw card numbers." not in revision.split("<untrusted_ticket>", 1)[0]
    assert "Store the card number" in data_part
    assert rig.awg.items[rig.ref].acceptance_criteria == ["[AC1] Store a token"]
    assert approval(rig)["spec_check"]["verdict"] == "ok"
    assert len(check_notes(rig)) == 2


def test_revision_rounds_stop_at_author_rounds(tmp_path: Path) -> None:
    rig, fake = check_rig(tmp_path, (result("blocked", BLOCKER),), {"author_rounds": 2})
    rig.author.queue([fenced(draft(f"Draft {n}")) for n in range(5)])
    rig.reviewer.queue([fenced(review("ready")) for _ in range(5)])
    assert rig.runner.run_once().outcome == "spec_approved"
    assert len(fake.requests) == 3 and len(rig.author.prompts()) == 3
    assert approval(rig)["spec_check"]["status"] == "gap"


def test_zero_author_rounds_checks_once_without_revision(tmp_path: Path) -> None:
    rig, fake = check_rig(tmp_path, (result("blocked", BLOCKER),), {"author_rounds": 0})
    rig.author.queue([fenced(draft("Draft"))])
    rig.reviewer.queue([fenced(review("ready"))])
    assert rig.runner.run_once().outcome == "spec_approved"
    assert len(fake.requests) == 1 and len(rig.author.prompts()) == 1


def test_reviewer_needs_clarification_is_never_checked_or_overridden(tmp_path: Path) -> None:
    rig, fake = check_rig(tmp_path, (result("ok"),))
    rig.author.queue([fenced(draft("Export works"))])
    rig.reviewer.queue([fenced(review("needs_clarification", "CSV or JSON?"))])
    assert rig.runner.run_once().outcome == "waiting_human"
    assert fake.requests == [] and questions(rig) == ["CSV or JSON?"]
    assert approval(rig) == {}


def test_revision_is_re_reviewed_and_the_reviewer_verdict_applies(tmp_path: Path) -> None:
    rig, fake = check_rig(tmp_path, (result("blocked", BLOCKER), result("ok")))
    rig.author.queue([fenced(draft("Store the card number")), fenced(draft("Store a token"))])
    rig.reviewer.queue([fenced(review("ready")),
                        fenced(review("needs_clarification", "Which token vault?"))])
    assert rig.runner.run_once().outcome == "waiting_human"
    assert len(fake.requests) == 1 and questions(rig) == ["Which token vault?"]
    assert approval(rig) == {} and rig.awg.items[rig.ref].acceptance_criteria == []


def test_provider_none_never_calls_the_checker(tmp_path: Path) -> None:
    rig = make_spec_rig(tmp_path)
    fake = FakeSpecChecker(result("ok"))
    rig.runner.config = replace(rig.runner.config, spec_checker=fake)
    rig.author.queue([fenced(draft("Export works"))])
    rig.reviewer.queue([fenced(review("ready"))])
    assert rig.runner.run_once().outcome == "spec_approved"
    assert fake.requests == [] and "spec_check" not in approval(rig)


def test_same_request_with_a_new_answer_keeps_both_and_the_decision_names_the_last(
        tmp_path: Path) -> None:
    unclear = finding("unclear", "fast has no number.", "How fast, in ms?")
    rig, fake = check_rig(tmp_path, (result("questions", unclear), result("ok")))
    rig.author.queue([fenced(draft("Export is fast")), fenced(draft("Export is fast"))])
    rig.reviewer.queue([fenced(review("ready")), fenced(review("ready"))])
    assert rig.runner.run_once().outcome == "spec_approved"
    assert request_sha(fake.requests[0]) == request_sha(fake.requests[1])
    check = approval(rig)["spec_check"]
    assert check["verdict"] == "ok"
    notes = {n["key"]: n["data"]["response"]["verdict"] for n in check_notes(rig)}
    assert len(notes) == 2
    assert notes[f"speccheck:{check['request_sha']}:{check['response_sha']}"] == "ok"
