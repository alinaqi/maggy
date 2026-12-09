"""Which Spec check row the verify stage puts in the PR body (plan B4): the spec-approved
DECISION's `spec_check` summary, judged against the item as it is now, the profile and a
repo lock; findings come from the `speccheck:<request_sha>:<response_sha>` annotation."""

from __future__ import annotations

from maggy.harness.schema_sections import SpecCheck
from maggy.runner.stages.spec_check_evidence import spec_check_evidence
from runner_spec_check_evidence_helpers import (
    FINDING, SPEC_FINDING, add_checked, approve_check, evidence_session,
)


def test_ok_verdict_shows_counts_and_model() -> None:
    session = evidence_session()
    add_checked(session, {"blocker": 0, "major": 0, "minor": 0}, [])
    assert spec_check_evidence(session) == ("ok: 0 blocker, 0 major, 0 minor; model m-1", ())


def test_questions_verdict_lists_the_findings() -> None:
    session = evidence_session()
    add_checked(session, {"blocker": 0, "major": 1, "minor": 1}, [FINDING, SPEC_FINDING])
    cell, findings = spec_check_evidence(session)
    assert cell == "questions: 0 blocker, 1 major, 1 minor; model m-1"
    assert findings == ('[AC1] major unclear: "fast" has no number. Question: How fast, in ms?',
                        "(spec) minor missing: no error states are described.")


def test_unavailable_check_is_a_gap_with_its_reason() -> None:
    session = evidence_session()
    approve_check(session, {"verdict": None, "status": "unavailable", "reason": "HTTP 503"})
    assert spec_check_evidence(session) == ("gap: unavailable (HTTP 503)", ())


def test_changed_intent_makes_the_check_stale() -> None:
    session = evidence_session()
    add_checked(session, {"blocker": 0, "major": 0, "minor": 0}, [])
    session.claim = session.claim.model_copy(update={"title": "Search, now with filters"})
    assert spec_check_evidence(session) == ("gap: stale", ())


def test_approval_without_a_check_is_a_gap() -> None:
    session = evidence_session()
    approve_check(session, None)
    cell, _ = spec_check_evidence(session)
    assert cell == "gap: not checked (approved without a requirements check)"


def test_provider_none_is_not_configured_and_a_repo_lock_says_off() -> None:
    assert spec_check_evidence(evidence_session(SpecCheck())) == ("not configured", ())
    locked = evidence_session(SpecCheck(), note="locked off by the repo profile")
    assert spec_check_evidence(locked) == ("off (repo lock)", ())
