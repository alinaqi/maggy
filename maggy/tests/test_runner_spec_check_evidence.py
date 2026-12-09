"""Which Spec check row the verify stage puts in the PR body (plan B4): the spec-approved
DECISION's `spec_check` summary, judged against the item as it is now, the profile and a
repo lock; findings come from the `speccheck:<request_sha>` annotation."""

from __future__ import annotations

from types import SimpleNamespace

from maggy.harness.schema import HarnessProfile
from maggy.harness.schema_sections import SpecCheck
from maggy.runner.awg_fake import FakeAwg
from maggy.runner.awg_types import Claim
from maggy.runner.stages.spec_check import item_request
from maggy.runner.stages.spec_check_evidence import spec_check_evidence
from maggy.runner.stages.spec_version import criteria_sha
from maggy.speccheck import request_sha

CRITERIA = ["[AC1] search answers fast", "[AC2] results are paginated"]
ON = SpecCheck(provider="ideavalidator", existing_app=True)
FINDING = {"req_id": "AC1", "kind": "unclear", "severity": "major",
           "message": '"fast" has no number.', "question": "How fast, in ms?", "evidence": []}
SPEC_FINDING = {"req_id": None, "kind": "missing", "severity": "minor",
                "message": "no error states are described.", "question": None, "evidence": []}


def _session(section: SpecCheck = ON, note: str = "") -> SimpleNamespace:
    awg = FakeAwg(lease_seconds=900)
    ref = awg.add_item("Search", ["maggy-runner"], CRITERIA)
    claim = Claim(ref=ref, work_id=ref, attempt_id="A1", fencing_token=1, lease_expires=0.0,
                  title="Search", acceptance_criteria=CRITERIA)
    profile = HarnessProfile().model_copy(update={"spec_check": section})
    config = SimpleNamespace(profile=profile, project="demo", spec_check_note=note)
    return SimpleNamespace(awg=awg, claim=claim, config=config)


def _sha(session: SimpleNamespace) -> str:
    reqs = [{"id": "AC1", "text": "search answers fast"},
            {"id": "AC2", "text": "results are paginated"}]
    return request_sha(item_request(session, reqs))


def _approve(session: SimpleNamespace, check: dict | None) -> None:
    data = {"criteria_sha": criteria_sha(CRITERIA)}
    if check is not None:
        data["spec_check"] = {"criteria_sha": criteria_sha(CRITERIA),
                              "request_sha": _sha(session), **check}
    session.awg.nodes.append({"id": "N-1", "type": "DECISION", "key": "spec-approved",
                              "parent": session.claim.ref, "data": data})


def _checked(session: SimpleNamespace, counts: dict, findings: list) -> None:
    verdict = "questions" if counts["major"] else "ok"
    _approve(session, {"verdict": verdict, "status": "ok" if verdict == "ok" else "gap",
                       "counts": counts, "model": "m-1"})
    session.awg.items[session.claim.ref].annotations.append(
        {"key": f"speccheck:{_sha(session)}", "data": {"response": {"findings": findings}}})


def test_ok_verdict_shows_counts_and_model() -> None:
    session = _session()
    _checked(session, {"blocker": 0, "major": 0, "minor": 0}, [])
    assert spec_check_evidence(session) == ("ok: 0 blocker, 0 major, 0 minor; model m-1", ())


def test_questions_verdict_lists_the_findings() -> None:
    session = _session()
    _checked(session, {"blocker": 0, "major": 1, "minor": 1}, [FINDING, SPEC_FINDING])
    cell, findings = spec_check_evidence(session)
    assert cell == "questions: 0 blocker, 1 major, 1 minor; model m-1"
    assert findings == ('[AC1] major unclear: "fast" has no number. Question: How fast, in ms?',
                        "(spec) minor missing: no error states are described.")


def test_unavailable_check_is_a_gap_with_its_reason() -> None:
    session = _session()
    _approve(session, {"verdict": None, "status": "unavailable", "reason": "HTTP 503"})
    assert spec_check_evidence(session) == ("gap: unavailable (HTTP 503)", ())


def test_changed_intent_makes_the_check_stale() -> None:
    session = _session()
    _checked(session, {"blocker": 0, "major": 0, "minor": 0}, [])
    session.claim = session.claim.model_copy(update={"title": "Search, now with filters"})
    assert spec_check_evidence(session) == ("gap: stale", ())


def test_approval_without_a_check_is_a_gap() -> None:
    session = _session()
    _approve(session, None)
    cell, _ = spec_check_evidence(session)
    assert cell == "gap: not checked (approved without a requirements check)"


def test_provider_none_is_not_configured_and_a_repo_lock_says_off() -> None:
    assert spec_check_evidence(_session(SpecCheck())) == ("not configured", ())
    locked = _session(SpecCheck(), note="locked off by the repo profile")
    assert spec_check_evidence(locked) == ("off (repo lock)", ())

