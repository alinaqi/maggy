"""The spec stage after the reviewer said `ready` with the requirements check on (plan B3).

blocked/questions -> the author revises with the findings (delimited data), the reviewer
re-reviews (anything but `ready` is applied as the reviewer's verdict: the check never
overrides it) and the new draft is re-checked, up to `author_rounds`. Then:
ok -> approve; advisory -> approve, a non-ok or unavailable check recorded as a gap;
required -> WAITING_HUMAN with ONE question, or `requirements check unavailable: <reason>`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from maggy.runner.session import RunReport, Session
from maggy.runner.stages.models import SpecDraft, SpecReview
from maggy.runner.stages.spec_check import CheckRun, decision_record, run_check
from maggy.runner.stages.spec_gate import apply_verdict, approve, wait_for_human
from maggy.runner.stages.spec_version import criterion_lines, sendable_pairs
from maggy.runner.stages.spec_prompt import SpecContext, review_prompt, revision_prompt
from maggy.runner.stages.structured import ask_structured
from maggy.speccheck import CheckResult, CheckUnavailable, Finding

RANK = {"blocker": 0, "major": 1, "minor": 2}
FALLBACK = "How should this requirement change?"


@dataclass(frozen=True)
class SpecRun:
    session: Session
    shown: dict
    ctx: SpecContext
    ask: Callable[[str, str], str]  # (role, prompt) -> the worker's final text


def checked_spec(run: SpecRun, draft: SpecDraft) -> RunReport:
    """Every draft (first and revised) must be sendable intact before it is checked or approved."""
    if _unsendable(draft):
        return _refuse(run, draft)
    check = _check(run, draft)
    for _ in range(run.session.config.profile.spec_check.author_rounds):
        if check.status != "gap":
            break
        draft, review = _revise(run, draft, check.outcome)
        if review.verdict != "ready":
            return apply_verdict(run.session, (run.shown, draft, review))
        if _unsendable(draft):
            return _refuse(run, draft)
        check = _check(run, draft)
    return _conclude(run, draft, check)


def _unsendable(draft: SpecDraft) -> str | None:
    try:
        sendable_pairs(criterion_lines(draft))
    except ValueError as exc:
        return str(exc)
    return None


def _check(run: SpecRun, draft: SpecDraft) -> CheckRun:
    return run_check(run.session, sendable_pairs(criterion_lines(draft)))


def _refuse(run: SpecRun, draft: SpecDraft) -> RunReport:
    """A draft whose criteria cannot all be sent (e.g. a repeated id) is never approvable."""
    reason = f"{_unsendable(draft)}; each criterion needs its own id"
    record = {"draft": draft.model_dump(), "verdict": "spec_check", "question": reason,
              "request_sha": None}
    return wait_for_human(run.session, record, reason)


def _revise(run: SpecRun, draft: SpecDraft, result: CheckResult) -> tuple[SpecDraft, SpecReview]:
    findings = [f.model_dump(mode="json") for f in result.findings]
    prompt = revision_prompt(run.ctx, draft, findings)
    revised = ask_structured(lambda p: run.ask("author", p), prompt, SpecDraft)
    run.session.log("spec_revised", {"criteria": len(revised.acceptance_criteria)})
    review = ask_structured(lambda p: run.ask("review", p), review_prompt(run.ctx, revised),
                            SpecReview)
    run.session.log("spec_reviewed", {"verdict": review.verdict})
    return revised, review


def _conclude(run: SpecRun, draft: SpecDraft, check: CheckRun) -> RunReport:
    session = run.session
    if check.status == "ok" or session.config.profile.spec_check.mode == "advisory":
        return approve(session, run.shown, (draft, decision_record(session, check)))
    outcome = check.outcome
    if isinstance(outcome, CheckUnavailable):
        reason = f"requirements check unavailable: {outcome.reason}"
    else:
        reason = one_question(outcome.findings)
    record = {"draft": draft.model_dump(), "verdict": "spec_check", "question": reason,
              "request_sha": check.request_sha}
    return wait_for_human(session, record, reason)


def one_question(findings: list[Finding]) -> str:
    """The top-severity finding's question, else its message turned into ONE question."""
    top = sorted(findings, key=lambda f: RANK[f.severity])[0]
    question = (top.question or "").strip()
    if question.count("?") == 1:
        return question
    message = " ".join(top.message.replace("?", ".").split())
    prefix = f"{top.req_id}: " if top.req_id else ""
    return f"{prefix}{message} {FALLBACK}"
