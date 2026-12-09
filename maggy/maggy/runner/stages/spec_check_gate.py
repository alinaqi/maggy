"""Which spec the plan and verify stages may work from (RFC §2.4 + plan B3, mode edge cases).

The approved criteria must still match. In required mode the spec-approved DECISION must also
carry a fresh `ok` requirements check: its criteria_sha and request_sha must match the item as
it is now (any change to criteria, intent or context makes it stale). Anything else is a
reason to send the item back to `stage:spec`.
"""

from __future__ import annotations

from maggy.runner.session import Session
from maggy.runner.stages.spec_check import check_enabled, item_request
from maggy.runner.stages.spec_version import criteria_sha, criterion_ids, spec_is_current
from maggy.speccheck import request_sha

STALE = "acceptance criteria changed since spec approval; back to the spec stage"


def spec_refusal(session: Session, approval: dict | None) -> str | None:
    """Why the item must go back to the spec stage, or None when it may proceed."""
    criteria = session.claim.acceptance_criteria
    if not spec_is_current(approval, criteria):
        return STALE
    profile = session.config.profile
    if not check_enabled(profile) or profile.spec_check.mode != "required":
        return None
    return _check_refusal(session, ((approval or {}).get("data") or {}).get("spec_check"))


def _check_refusal(session: Session, check: dict | None) -> str | None:
    if not check:
        return "required spec check missing; back to the spec stage"
    if check.get("verdict") != "ok" or check.get("status") != "ok":
        verdict = check.get("verdict") or check.get("status")
        return f"required spec check is not ok ({verdict}); back to the spec stage"
    criteria = session.claim.acceptance_criteria
    if check.get("criteria_sha") != criteria_sha(criteria) or (
            check.get("request_sha") != current_request_sha(session, criteria)):
        return "required spec check is stale (spec or context changed); back to the spec stage"
    return None


def current_request_sha(session: Session, criteria: list[str]) -> str | None:
    """The request sha of the item as it is now, or None when no request can be built."""
    requirements = [{"id": cid, "text": text} for cid, text in criterion_ids(criteria).items()]
    try:
        return request_sha(item_request(session, requirements))
    except ValueError:
        return None
