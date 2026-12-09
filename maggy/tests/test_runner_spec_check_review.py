"""Review fixes: duplicate criterion ids are never approvable; STOP is checked before sending."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from runner_spec_helpers import draft, fenced, make_spec_rig, review
from runner_speccheck_helpers import approval, check_rig, result

from maggy.harness.schema import HarnessProfile
from maggy.harness.schema_sections import SpecCheck
from maggy.runner.session import Stopped
from maggy.runner.stages.spec_check import run_check
from maggy.runner.stages.spec_check_gate import current_request_sha
from maggy.speccheck import FakeSpecChecker


def _session(checker, verify):
    section = SpecCheck(provider="ideavalidator", existing_app=True)
    profile = HarnessProfile.model_validate({"work": {"provider": "none"}}).model_copy(
        update={"spec_check": section})
    return SimpleNamespace(claim=SimpleNamespace(title="T", description="D"), verify=verify,
                           config=SimpleNamespace(profile=profile, project="p",
                                                  spec_checker=checker),
                           log=lambda *a, **k: None)


def _duplicate_draft() -> dict:
    spec = draft("Store raw card numbers", "Store payment tokens")
    spec["acceptance_criteria"][1]["id"] = "AC1"
    return spec


def test_duplicate_criterion_ids_are_not_approved_even_when_advisory(tmp_path: Path) -> None:
    rig, fake = check_rig(tmp_path, (result("ok"),))
    rig.author.queue([fenced(_duplicate_draft())])
    rig.reviewer.queue([fenced(review("ready"))])
    report = rig.runner.run_once()
    assert report.outcome == "waiting_human" and "AC1" in report.detail
    assert fake.requests == [] and approval(rig) == {}


def test_freshness_rebuild_rejects_duplicate_ids() -> None:
    session = _session(None, lambda: None)
    assert current_request_sha(session, ["[AC1] one", "[AC2] two"]) is not None
    assert current_request_sha(session, ["[AC1] one", "[AC1] two"]) is None


def test_stop_is_verified_before_the_request_is_sent() -> None:
    def stopped() -> None:
        raise Stopped("STOP file present")
    fake = FakeSpecChecker(result("ok"))
    with pytest.raises(Stopped):
        run_check(_session(fake, stopped), [{"id": "AC1", "text": "t"}])
    assert fake.requests == []
