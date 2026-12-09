"""The PR evidence table's Spec check row (plan B4), built by the verify stage.

From the spec-approved DECISION's `spec_check` summary, judged against the item as it is
now: the verdict with counts by severity and the model, or a gap (unavailable, stale, not
checked); `not configured` when the profile has no provider, `off (repo lock)` when a repo
lock turned it off. Findings come from the annotation of the answer the DECISION names,
`speccheck:<request_sha>:<response_sha>` (`speccheck:<request_sha>` for older DECISIONs). The
renderer secret-scans all of it like every other free-text field of the PR body.
"""

from __future__ import annotations

from maggy.runner.awg_types import annotation_data
from maggy.runner.session import Session
from maggy.runner.stages.spec_check import check_enabled, note_key
from maggy.runner.stages.spec_check_gate import current_request_sha
from maggy.runner.stages.spec_version import SPEC_APPROVED, criteria_sha, latest

NOT_CHECKED = "gap: not checked (approved without a requirements check)"
MAX_FINDINGS = 20


def spec_check_evidence(session: Session) -> tuple[str, tuple[str, ...]]:
    """(row text, finding lines) for the claimed item."""
    if not check_enabled(session.config.profile):
        return ("off (repo lock)" if session.config.spec_check_note else "not configured"), ()
    approval = latest(session.awg.decisions(session.claim.ref), SPEC_APPROVED)
    check = ((approval or {}).get("data") or {}).get("spec_check")
    if not check:
        return NOT_CHECKED, ()
    if check.get("status") == "unavailable":
        return f"gap: unavailable ({check.get('reason') or 'no reason recorded'})", ()
    if _stale(session, check):
        return "gap: stale", ()
    return _summary(check), _findings(session, note_key(check.get("request_sha"),
                                                        check.get("response_sha")))


def _stale(session: Session, check: dict) -> bool:
    criteria = session.claim.acceptance_criteria
    return (check.get("criteria_sha") != criteria_sha(criteria)
            or check.get("request_sha") != current_request_sha(session, criteria))


def _summary(check: dict) -> str:
    counts = check.get("counts") or {}
    levels = ", ".join(f"{int(counts.get(level) or 0)} {level}"
                       for level in ("blocker", "major", "minor"))
    return f"{check.get('verdict')}: {levels}; model {check.get('model') or 'unknown'}"


def _findings(session: Session, key: str) -> tuple[str, ...]:
    data = annotation_data(session.awg.annotations(session.claim.ref), key)
    found = ((data or {}).get("response") or {}).get("findings") or []
    return tuple(_line(item) for item in found[:MAX_FINDINGS] if isinstance(item, dict))


def _line(finding: dict) -> str:
    where = f"[{finding['req_id']}]" if finding.get("req_id") else "(spec)"
    question = f" Question: {finding['question']}" if finding.get("question") else ""
    return (f"{where} {finding.get('severity')} {finding.get('kind')}: "
            f"{finding.get('message')}{question}")
