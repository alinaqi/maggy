"""Human-readable findings for `maggy spec check`, grouped by severity."""

from __future__ import annotations

from maggy.speccheck.models import CheckResult, Finding

LEVELS = ("blocker", "major", "minor")


def render(result: CheckResult) -> str:
    lines = [f"verdict: {result.verdict} ({len(result.findings)} findings, {result.model})",
             result.summary]
    for level in LEVELS:
        group = [f for f in result.findings if f.severity == level]
        if group:
            lines += ["", level.upper()] + [line for f in group for line in _finding(f)]
    return "\n".join(lines)


def _finding(finding: Finding) -> list[str]:
    label = f"[{finding.req_id}] " if finding.req_id else ""
    lines = [f"- {label}{finding.message} ({finding.kind})"]
    if finding.question:
        lines.append(f"  question: {finding.question}")
    if finding.suggested_text:
        lines.append(f"  suggested: {finding.suggested_text}")
    lines += [f"  evidence: {e.url}" + (f" \"{e.quote}\"" if e.quote else "")
              for e in finding.evidence]
    return lines
