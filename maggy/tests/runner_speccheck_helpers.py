"""Spec-check rigs: the spec-stage rig with `spec_check` enabled and a scripted checker."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from maggy.harness.schema_sections import SpecCheck
from maggy.runner.stages.spec_version import SPEC_APPROVED
from maggy.speccheck import CheckResult, FakeSpecChecker
from runner_spec_helpers import SpecRig, make_spec_rig

SEVERITY = {"wrong": "blocker", "contradiction": "blocker", "unclear": "major",
            "untestable": "major", "missing": "minor"}


def finding(kind: str, message: str, question: str | None = None) -> dict:
    """A contract-v1 finding on AC1; override req_id with `| {"req_id": ...}`."""
    return {"req_id": "AC1", "kind": kind, "severity": SEVERITY[kind], "message": message,
            "question": question, "evidence": []}


def result(verdict: str, *findings: dict) -> CheckResult:
    return CheckResult.model_validate({"verdict": verdict, "findings": list(findings),
                                       "summary": "s", "model": "m-1", "duration_ms": 900,
                                       "contract": 1})


def enable(rig: SpecRig, checker: object, settings: dict | None = None) -> None:
    """Turn the check on (provider ideavalidator) with `settings` and inject `checker`."""
    section = SpecCheck(provider="ideavalidator", **(settings or {}))
    profile = rig.runner.config.profile.model_copy(update={"spec_check": section})
    rig.runner.config = replace(rig.runner.config, profile=profile, spec_checker=checker)


def check_rig(tmp_path: Path, outcomes: tuple, settings: dict | None = None
              ) -> tuple[SpecRig, FakeSpecChecker]:
    rig = make_spec_rig(tmp_path)
    fake = FakeSpecChecker(*outcomes)
    enable(rig, fake, settings)
    return rig, fake


def approval(rig: SpecRig) -> dict:
    found = [n for n in rig.awg.nodes if n["type"] == "DECISION" and n["key"] == SPEC_APPROVED]
    return found[-1]["data"] if found else {}


def questions(rig: SpecRig) -> list[str]:
    return [c["body"] for c in rig.awg.items[rig.ref].comments if "?" in c["body"]]


def check_notes(rig: SpecRig) -> list[dict]:
    return [a for a in rig.awg.items[rig.ref].annotations if a["key"].startswith("speccheck:")]
