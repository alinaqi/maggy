"""The PR findings are those of the answer the spec-approved DECISION names: AWG keeps the
first annotation for a key, so each answer has its own `speccheck:<request_sha>:<response_sha>`."""

from __future__ import annotations

from maggy.runner.stages.spec_check_evidence import spec_check_evidence
from runner_spec_check_evidence_helpers import (
    FINDING, SPEC_FINDING, add_checked, add_note, approve_check, evidence_session, item_sha,
)


def test_findings_come_from_the_answer_the_decision_names() -> None:
    session = evidence_session()
    add_note(session, f"speccheck:{item_sha(session)}:r1", [FINDING])
    add_note(session, f"speccheck:{item_sha(session)}", [FINDING])
    add_checked(session, {"blocker": 0, "major": 0, "minor": 1}, [SPEC_FINDING])
    _, findings = spec_check_evidence(session)
    assert findings == ("(spec) minor missing: no error states are described.",)


def test_a_decision_without_response_sha_reads_the_request_keyed_note() -> None:
    session = evidence_session()
    approve_check(session, {"verdict": "questions", "status": "gap", "model": "m-1",
                           "counts": {"blocker": 0, "major": 1, "minor": 0}})
    add_note(session, f"speccheck:{item_sha(session)}", [FINDING])
    _, findings = spec_check_evidence(session)
    assert findings == ('[AC1] major unclear: "fast" has no number. Question: How fast, in ms?',)
