"""The PR evidence table's Spec check row (plan B4): one golden PR body per state, and the
row and its findings go through the PR-body secret scan like every other free-text field."""

from __future__ import annotations

from pathlib import Path

import pytest

from maggy.runner.pr_evidence.models import CriterionRow, EvidenceRecord
from maggy.runner.pr_evidence.render import render_record
from pr_evidence_helpers import LEAK, SHA

GOLDEN = Path(__file__).parent / "golden" / "pr_evidence"
ROW = CriterionRow("AC1", "passed", ("functional",), ("unit",), (), "test_ac1 passed")
FINDINGS = ('[AC1] major unclear: "fast" has no number. Question: How fast, in ms?',
            "(spec) minor missing: no error states are described.")
STATES = {
    "ok": ("ok: 0 blocker, 0 major, 0 minor; model m-1", ()),
    "questions": ("questions: 0 blocker, 1 major, 1 minor; model m-1", FINDINGS),
    "unavailable": ("gap: unavailable (HTTP 503 from the service)", ()),
    "stale": ("gap: stale", ()),
    "missing": ("gap: not checked (approved without a requirements check)", ()),
    "not_configured": ("not configured", ()),
    "off_lock": ("off (repo lock)", ()),
}


def _record(cell: str, findings: tuple[str, ...] = ()) -> EvidenceRecord:
    return EvidenceRecord("AWG-42", "7", SHA, (ROW,),
                          release_impact="No high-risk paths in the plan.",
                          spec_check=cell, spec_findings=findings)


@pytest.mark.parametrize("state", sorted(STATES))
def test_each_spec_check_state_matches_its_golden_body(state: str) -> None:
    cell, findings = STATES[state]
    body = render_record(_record(cell, findings), {})
    assert body == (GOLDEN / f"spec_check_{state}.md").read_text()


def test_no_spec_check_row_when_the_record_has_none() -> None:
    body = render_record(EvidenceRecord("AWG-42", "7", SHA, (ROW,)), {})
    assert "Spec check" not in body


def test_unavailable_reason_and_findings_pass_the_secret_scan() -> None:
    record = _record(f"gap: unavailable (echoed {LEAK})", (f"[AC1] major unclear: {LEAK}",))
    body = render_record(record, {})
    assert LEAK not in body
    assert body.count("withheld: secret scan") == 2
    assert "| Spec check | - | - | - | (withheld: secret scan" in body


def test_runner_env_secrets_in_findings_are_withheld() -> None:
    record = _record("questions: 0 blocker, 1 major, 0 minor; model m-1",
                     ("[AC1] major unclear: uses hunter2-plain-words",))
    body = render_record(record, {"PALGU_API_KEY": "hunter2-plain-words"})
    assert "hunter2" not in body and "### Spec check findings" in body


def test_pipes_in_the_cell_are_escaped() -> None:
    body = render_record(_record("gap: unavailable (a | b)"), {})
    assert "| gap: unavailable (a \\| b) |" in body
