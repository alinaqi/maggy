"""Helpers for the Spec check evidence tests: an item, its spec-approved DECISION and its
`speccheck:` annotations on a FakeAwg."""

from __future__ import annotations

from types import SimpleNamespace

from maggy.harness.schema import HarnessProfile
from maggy.harness.schema_sections import SpecCheck
from maggy.runner.awg_fake import FakeAwg
from maggy.runner.awg_types import Claim
from maggy.runner.stages.spec_check import item_request
from maggy.runner.stages.spec_version import criteria_sha
from maggy.speccheck import request_sha

CRITERIA = ["[AC1] search answers fast", "[AC2] results are paginated"]
ON = SpecCheck(provider="ideavalidator", existing_app=True)
FINDING = {"req_id": "AC1", "kind": "unclear", "severity": "major",
           "message": '"fast" has no number.', "question": "How fast, in ms?", "evidence": []}
SPEC_FINDING = {"req_id": None, "kind": "missing", "severity": "minor",
                "message": "no error states are described.", "question": None, "evidence": []}


def evidence_session(section: SpecCheck = ON, note: str = "") -> SimpleNamespace:
    awg = FakeAwg(lease_seconds=900)
    ref = awg.add_item("Search", ["maggy-runner"], CRITERIA)
    claim = Claim(ref=ref, work_id=ref, attempt_id="A1", fencing_token=1, lease_expires=0.0,
                  title="Search", acceptance_criteria=CRITERIA)
    profile = HarnessProfile().model_copy(update={"spec_check": section})
    config = SimpleNamespace(profile=profile, project="demo", spec_check_note=note)
    return SimpleNamespace(awg=awg, claim=claim, config=config)


def item_sha(session: SimpleNamespace) -> str:
    reqs = [{"id": "AC1", "text": "search answers fast"},
            {"id": "AC2", "text": "results are paginated"}]
    return request_sha(item_request(session, reqs))


def approve_check(session: SimpleNamespace, check: dict | None) -> None:
    data = {"criteria_sha": criteria_sha(CRITERIA)}
    if check is not None:
        data["spec_check"] = {"criteria_sha": criteria_sha(CRITERIA),
                              "request_sha": item_sha(session), **check}
    session.awg.nodes.append({"id": "N-1", "type": "DECISION", "key": "spec-approved",
                              "parent": session.claim.ref, "data": data})


def add_note(session: SimpleNamespace, key: str, findings: list) -> None:
    session.awg.items[session.claim.ref].annotations.append(
        {"key": key, "data": {"response": {"findings": findings}}})


def add_checked(session: SimpleNamespace, counts: dict, findings: list) -> None:
    verdict = "questions" if counts["major"] else "ok"
    approve_check(session, {"verdict": verdict, "status": "ok" if verdict == "ok" else "gap",
                           "counts": counts, "model": "m-1", "response_sha": "r2"})
    add_note(session, f"speccheck:{item_sha(session)}:r2", findings)
