"""spec_checker_for: the runner's checker from the profile and the Palgu key source."""

from __future__ import annotations

import os
from pathlib import Path

from maggy.harness.loader import ResolvedProfile
from maggy.harness.schema import HarnessProfile
from maggy.harness.schema_sections import SpecCheck
from maggy.runner.cli_setup import spec_check_setup
from maggy.speccheck import CheckUnavailable, IdeaValidatorClient, palgu_token_path
from maggy.speccheck.factory import spec_checker_for
from speccheck_helpers import KEY, sample_request

ON = SpecCheck(provider="ideavalidator")


def test_provider_none_has_no_checker(tmp_path: Path) -> None:
    assert spec_checker_for(SpecCheck(), {"PALGU_API_KEY": KEY}, tmp_path) is None


def test_env_key_builds_the_client_without_showing_the_key(tmp_path: Path) -> None:
    checker = spec_checker_for(ON, {"PALGU_API_KEY": KEY}, tmp_path)
    assert isinstance(checker, IdeaValidatorClient) and KEY not in repr(checker)


def test_missing_key_is_unavailable_never_ok(tmp_path: Path) -> None:
    checker = spec_checker_for(ON, {}, tmp_path)
    outcome = checker.check(sample_request())
    assert isinstance(outcome, CheckUnavailable) and "Palgu key" in outcome.reason


def test_loose_token_file_is_unavailable(tmp_path: Path) -> None:
    path = palgu_token_path(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text(KEY)
    os.chmod(path, 0o644)
    outcome = spec_checker_for(ON, {}, tmp_path).check(sample_request())
    assert isinstance(outcome, CheckUnavailable) and "0600" in outcome.reason
    assert KEY not in outcome.reason


def test_runner_setup_carries_the_repo_lock_note(tmp_path: Path) -> None:
    resolved = ResolvedProfile(HarnessProfile(), {}, {"spec_check": "locked off"})
    setup = spec_check_setup(resolved, {}, tmp_path)
    assert setup == {"spec_checker": None, "spec_check_note": "locked off"}
