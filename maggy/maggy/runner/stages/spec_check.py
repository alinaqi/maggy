"""The requirements check as the spec stage runs it (plan B3), in the trusted runner process.

The request is rebuilt the same way from the item at every stage (intent = title + body,
requirements = criteria, context = project/audience/existing_app), so its sha binds the check
to exactly what was approved. A check that ran is annotated under
`speccheck:<request_sha>:<response_sha>` (idempotent, full response, no key): AWG keeps the
first record for a key, and the service is not deterministic, so a re-check of the same request
that answers differently gets its own key. The summary, with both shas, goes into the
spec-approved DECISION.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from maggy.harness.schema import HarnessProfile
from maggy.runner.publish_git import default_base
from maggy.runner.session import Session
from maggy.speccheck import (
    CheckRequest, CheckResult, CheckUnavailable, build_request, request_sha, response_sha,
)
from maggy.speccheck.models import MAX_INTENT
from maggy.worker.git_ops import GitError, run_git

NOT_CONFIGURED = "no spec checker configured"


@dataclass(frozen=True)
class CheckRun:
    request_sha: str | None
    outcome: CheckResult | CheckUnavailable

    @property
    def status(self) -> str:
        if isinstance(self.outcome, CheckUnavailable):
            return "unavailable"
        return "ok" if self.outcome.verdict == "ok" else "gap"

    @property
    def response_sha(self) -> str | None:
        if isinstance(self.outcome, CheckUnavailable):
            return None
        return response_sha(self.outcome.model_dump(mode="json"))


def note_key(request: str | None, response: str | None) -> str:
    """The annotation key of one answer; a DECISION from before response_sha used the request."""
    return f"speccheck:{request}:{response}" if response else f"speccheck:{request}"


def check_enabled(profile: HarnessProfile) -> bool:
    return profile.spec_check.provider == "ideavalidator"


def item_request(session: Session, requirements: Sequence[Mapping]) -> CheckRequest:
    """The contract-v1 request for the claimed item; ValueError when it breaks the limits."""
    claim, config = session.claim, session.config
    section = config.profile.spec_check
    intent = "\n\n".join(p for p in (claim.title.strip(), claim.description.strip()) if p)
    context = {"project": config.project, "audience": section.audience,
               "existing_app": existing_app(session)}
    return build_request(intent[:MAX_INTENT], requirements, context)


def existing_app(session: Session) -> bool:
    """`auto`: the repo's default branch (origin's, else local) has commits."""
    setting = session.config.profile.spec_check.existing_app
    if setting != "auto":
        return bool(setting)
    repo, base = session.config.repo, default_base(session.config.repo)
    for ref in (f"origin/{base}", base, "HEAD"):
        try:
            run_git(repo, ["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"])
            return True
        except GitError:
            continue
    return False


def run_check(session: Session, requirements: Sequence[Mapping]) -> CheckRun:
    """Build, send and record one check; a request that cannot be built is unavailable."""
    try:
        request = item_request(session, requirements)
    except ValueError as exc:
        return CheckRun(None, CheckUnavailable(f"request rejected locally: {exc}"[:300]))
    session.verify()  # STOP and the live fence, before a request that may spend credit
    checker = session.config.spec_checker
    outcome = checker.check(request) if checker else CheckUnavailable(NOT_CONFIGURED)
    run = CheckRun(request_sha(request), outcome)
    _record(session, request, run)
    return run


def _record(session: Session, request: CheckRequest, run: CheckRun) -> None:
    if isinstance(run.outcome, CheckUnavailable):
        session.log("spec_check_unavailable", {"reason": run.outcome.reason})
        return
    session.verify()
    session.awg.annotate(session.claim, note_key(run.request_sha, run.response_sha),
                         {"request_sha": run.request_sha, "url": _url(session),
                          "request": request.model_dump(mode="json"),
                          "response": run.outcome.model_dump(mode="json")})
    session.log("spec_checked", {"verdict": run.outcome.verdict, "request_sha": run.request_sha,
                                 "findings": len(run.outcome.findings)})


def decision_record(session: Session, run: CheckRun) -> dict:
    """The `spec_check` entry of the spec-approved DECISION (criteria_sha added on approval)."""
    result = run.outcome if isinstance(run.outcome, CheckResult) else None
    counts = {level: sum(f.severity == level for f in (result.findings if result else []))
              for level in ("blocker", "major", "minor")}
    record = {"verdict": result.verdict if result else None, "counts": counts,
              "model": result.model if result else None,
              "contract": result.contract if result else None,
              "request_sha": run.request_sha, "response_sha": run.response_sha,
              "url": _url(session),
              "mode": session.config.profile.spec_check.mode, "status": run.status}
    if isinstance(run.outcome, CheckUnavailable):
        record["reason"] = run.outcome.reason
    return record


def _url(session: Session) -> str:
    return session.config.profile.spec_check.url
