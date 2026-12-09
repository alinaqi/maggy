"""Second review round: every draft that reaches the check or approval is sendable intact."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError
from runner_spec_helpers import draft, fenced, review
from runner_speccheck_helpers import approval, check_rig, finding, result
from speccheck_helpers import KEY, URL, responder, sample_request

from maggy.runner.stages.models import Criterion
from maggy.runner.stages.spec_version import sendable_pairs
from maggy.speccheck import CheckUnavailable, IdeaValidatorClient


def _duplicate_draft() -> dict:
    spec = draft("Store raw card numbers", "Store payment tokens")
    spec["acceptance_criteria"][1]["id"] = "AC1"
    return spec


def test_revised_draft_with_duplicate_ids_is_not_approved_in_advisory(tmp_path: Path) -> None:
    unclear = finding("unclear", "AC1 is vague", "Which cards?")
    rig, fake = check_rig(tmp_path, (result("questions", unclear), result("ok")))
    rig.author.queue([fenced(draft("one", "two")), fenced(_duplicate_draft())])
    rig.reviewer.queue([fenced(review("ready")), fenced(review("ready"))])
    report = rig.runner.run_once()
    assert report.outcome == "waiting_human" and "AC1" in report.detail
    assert len(fake.requests) == 1 and approval(rig) == {}


@pytest.mark.parametrize("bad", ["]AC1", "AC 1", "[AC1", "", "A" * 21, "AC1\n"])
def test_criterion_ids_must_survive_the_stored_line_format(bad: str) -> None:
    with pytest.raises(ValidationError):
        Criterion(id=bad, text="t", kind="functional", testable=True)


@pytest.mark.parametrize("good", ["AC1", "R-1", "ac_2", "V.3"])
def test_ordinary_criterion_ids_are_accepted(good: str) -> None:
    assert Criterion(id=good, text="t", kind="functional", testable=True).id == good


def test_unmatched_stored_line_is_not_silently_dropped() -> None:
    assert sendable_pairs(["[AC1] one", "[AC2] two"]) == [
        {"id": "AC1", "text": "one"}, {"id": "AC2", "text": "two"}]
    with pytest.raises(ValueError, match="not a stored criterion"):
        sendable_pairs(["[]AC1] one", "[AC2] two"])


def test_lone_surrogate_in_a_200_body_is_unavailable() -> None:
    raw = ('{"verdict":"ok","findings":[],"summary":"\\ud800","model":"m",'
           '"duration_ms":1,"contract":1}')
    outcome = IdeaValidatorClient(URL, KEY, transport=responder(200, raw)).check(sample_request())
    assert isinstance(outcome, CheckUnavailable) and "malformed" in outcome.reason


def test_over_limit_criterion_is_refused_not_approved_in_advisory(tmp_path: Path) -> None:
    rig, fake = check_rig(tmp_path, (result("ok"),))
    rig.author.queue([fenced(draft("x" * 4001, "two"))])
    rig.reviewer.queue([fenced(review("ready"))])
    report = rig.runner.run_once()
    assert report.outcome == "waiting_human" and "AC1" in report.detail
    assert "own id" not in report.detail  # the ids are fine; only the length is wrong
    assert fake.requests == [] and approval(rig) == {}


def test_too_many_criteria_are_not_sendable() -> None:
    with pytest.raises(ValueError, match="at most 200"):
        sendable_pairs([f"[AC{i}] t" for i in range(201)])


def test_lone_surrogate_in_a_402_message_is_replaced() -> None:
    outcome = IdeaValidatorClient(URL, KEY, transport=responder(402, '{"error":"no \\ud800 credit"}')
                                  ).check(sample_request())
    assert isinstance(outcome, CheckUnavailable)
    outcome.reason.encode("utf-8")  # must not raise: the reason goes into awg argv
    assert "credit" in outcome.reason
