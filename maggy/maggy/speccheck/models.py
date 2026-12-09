"""Contract-v1 models of ideavalidator's requirements check (ADR 0014, pipeline/reqcheck.py).

Requests are strict (unknown fields rejected, the service's limits enforced before sending).
Responses ignore unknown fields but must say `contract: 1`, use the known enums and keep the
fixed kind -> severity mapping and the verdict the findings imply: anything else is malformed,
so a response that does not prove the check ran is never read as `ok`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

MAX_INTENT, MAX_REQS, MAX_TEXT = 4000, 200, 4000
Kind = Literal["wrong", "contradiction", "unclear", "untestable", "missing", "scope_creep",
               "off_icp", "unsupported_claim"]
Severity = Literal["blocker", "major", "minor"]
Verdict = Literal["ok", "questions", "blocked"]
SEVERITY_OF = {"wrong": "blocker", "contradiction": "blocker", "unclear": "major",
               "untestable": "major"}
_Text = Annotated[str, StringConstraints(strip_whitespace=False, min_length=1,
                                         max_length=MAX_TEXT, pattern=r"\S")]


class _Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class _Lenient(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore", frozen=True)


class Requirement(_Strict):
    id: Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]
    text: _Text


class CheckContext(_Strict):
    project: str | None = None
    audience: str | None = None
    existing_app: bool | None = None


class CheckRequest(_Strict):
    intent: Annotated[str, StringConstraints(min_length=1, max_length=MAX_INTENT, pattern=r"\S")]
    requirements: list[Requirement] = Field(min_length=1, max_length=MAX_REQS)
    context: CheckContext = Field(default_factory=CheckContext)
    depth: Literal["quick"] = "quick"

    @model_validator(mode="after")
    def _unique_ids(self) -> CheckRequest:
        ids = [req.id for req in self.requirements]
        if len(set(ids)) != len(ids):
            raise ValueError("requirement ids must be unique")
        return self


class Evidence(_Lenient):
    url: str
    quote: str = ""


class Finding(_Lenient):
    req_id: str | None = None
    kind: Kind
    severity: Severity
    message: str
    question: str | None = None
    suggested_text: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)

    @model_validator(mode="after")
    def _fixed_severity(self) -> Finding:
        if SEVERITY_OF.get(self.kind, "minor") != self.severity:
            raise ValueError(f"kind {self.kind} must have severity {SEVERITY_OF.get(self.kind)}")
        return self


def implied_verdict(findings: list[Finding]) -> str:
    severities = {item.severity for item in findings}
    return "blocked" if "blocker" in severities else "questions" if "major" in severities else "ok"


class CheckResult(_Lenient):
    verdict: Verdict
    findings: list[Finding]
    summary: str
    model: str
    duration_ms: int
    contract: Literal[1]

    @model_validator(mode="after")
    def _consistent(self) -> CheckResult:
        if implied_verdict(self.findings) != self.verdict:
            raise ValueError("verdict does not match the findings' severities")
        return self


@dataclass(frozen=True)
class CheckUnavailable:
    """The check did not run (or its answer could not be trusted); never an `ok`."""

    reason: str
