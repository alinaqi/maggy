"""Required mode (plan B3, mode edge cases): plan and verify accept only a fresh `ok` check;
missing, non-ok or stale checks send the item back to `stage:spec` with the reason."""

from __future__ import annotations

from pathlib import Path

from maggy.speccheck import CheckUnavailable, FakeSpecChecker
from runner_plan_helpers import CRITERIA, plan
from runner_spec_helpers import draft, fenced, make_spec_rig, review
from runner_speccheck_helpers import check_rig, enable, result

REQUIRED = {"mode": "required", "author_rounds": 0}


def _approve(rig) -> None:
    rig.author.queue([fenced(draft(*CRITERIA))])
    rig.reviewer.queue([fenced(review("ready"))])
    assert rig.runner.run_once().outcome == "spec_approved"


def _refused(rig, words: str) -> None:
    rig.author.queue([fenced(plan())])
    report = rig.runner.run_once()
    item = rig.awg.items[rig.ref]
    assert report.outcome == "spec_stale" and words in report.detail
    assert "stage:spec" in item.capabilities and "stage:plan" not in item.capabilities
    assert len(rig.awg.items) == 1  # no children were planned


def test_fresh_ok_check_lets_the_plan_stage_run(tmp_path: Path) -> None:
    rig, _ = check_rig(tmp_path, (result("ok"),), REQUIRED)
    _approve(rig)
    rig.author.queue([fenced(plan())])
    assert rig.runner.run_once().outcome == "planned"


def test_missing_check_is_refused_once_required(tmp_path: Path) -> None:
    rig = make_spec_rig(tmp_path)
    _approve(rig)
    enable(rig, FakeSpecChecker(result("ok")), REQUIRED)
    _refused(rig, "spec check missing")


def test_advisory_gap_is_refused_after_switching_to_required(tmp_path: Path) -> None:
    rig, _ = check_rig(tmp_path, (CheckUnavailable("503 down"),), {"author_rounds": 0})
    _approve(rig)
    enable(rig, FakeSpecChecker(result("ok")), REQUIRED)
    _refused(rig, "not ok")


def test_changed_intent_makes_the_check_stale(tmp_path: Path) -> None:
    rig, _ = check_rig(tmp_path, (result("ok"),), REQUIRED)
    _approve(rig)
    rig.awg.items[rig.ref].description = "Let users export data as PDF."
    _refused(rig, "stale")


def test_verify_stage_refuses_a_non_ok_check_in_required_mode(tmp_path: Path) -> None:
    rig, _ = check_rig(tmp_path, (CheckUnavailable("503 down"),), {"author_rounds": 0})
    _approve(rig)
    enable(rig, FakeSpecChecker(result("ok")), REQUIRED)
    item = rig.awg.items[rig.ref]
    item.capabilities = {*(c for c in item.capabilities if not c.startswith("stage:")),
                         "stage:verify"}
    report = rig.runner.run_once()
    assert report.outcome == "spec_stale" and "not ok" in report.detail
    assert "stage:spec" in rig.awg.items[rig.ref].capabilities


def test_padded_criterion_text_keeps_the_check_fresh(tmp_path: Path) -> None:
    rig, _ = check_rig(tmp_path, (result("ok"),), REQUIRED)
    rig.author.queue([fenced(draft("  Export writes CSV ", "\tImport reads CSV\n"))])
    rig.reviewer.queue([fenced(review("ready"))])
    assert rig.runner.run_once().outcome == "spec_approved"
    rig.author.queue([fenced(plan())])
    assert rig.runner.run_once().outcome == "planned"
