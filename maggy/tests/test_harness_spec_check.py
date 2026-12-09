"""spec_check profile section: defaults, personal-only, https and required+none rules."""

from __future__ import annotations

from pathlib import Path

import pytest
from harness_helpers import repo_file, write_yaml
from pydantic import ValidationError

from maggy.harness import HarnessConfigError, resolve_profile
from maggy.harness.schema import HarnessProfile

DEFAULT_URL = "https://ideavalidator-web.onrender.com"
ON = {"provider": "ideavalidator"}


def _resolve(tmp_path: Path, personal: dict | str = "", repo: dict | None = None):
    home = write_yaml(tmp_path / "home" / "harness.yaml", personal)
    root = tmp_path / "repo"
    if repo is not None:
        write_yaml(repo_file(root), repo)
    return resolve_profile(repo_root=root, personal_path=home)


def _problems(tmp_path: Path, personal: dict | str = "", repo: dict | None = None) -> str:
    with pytest.raises(HarnessConfigError) as info:
        _resolve(tmp_path, personal, repo)
    return str(info.value)


def test_defaults_are_off_and_advisory():
    section = HarnessProfile().spec_check
    assert section.provider == "none" and section.url == DEFAULT_URL
    assert section.mode == "advisory" and section.existing_app == "auto"
    assert section.audience is None and section.author_rounds == 1 and section.mcp is True


def test_field_values_are_validated():
    for bad in ({"provider": "other"}, {"mode": "strict"}, {"author_rounds": -1},
                {"existing_app": "maybe"}, {"unknown": 1}):
        with pytest.raises(ValidationError, match="spec_check"):
            HarnessProfile.model_validate({"spec_check": bad})
    section = HarnessProfile.model_validate(
        {"spec_check": {"existing_app": False, "author_rounds": 0, "audience": "devs"}}).spec_check
    assert section.existing_app is False and section.author_rounds == 0


def test_non_https_url_rejected():
    for url in ("http://ideavalidator-web.onrender.com", "ftp://x.example", "not a url"):
        with pytest.raises(ValidationError, match="url must be https"):
            HarnessProfile.model_validate({"spec_check": {"url": url}})


def test_personal_profile_may_enable_with_custom_url(tmp_path: Path):
    url = "https://iv.example.com"
    resolved = _resolve(tmp_path, {"spec_check": {**ON, "url": url, "mode": "required"}})
    section = resolved.profile.spec_check
    assert section.provider == "ideavalidator" and section.url == url
    assert resolved.provenance["spec_check.provider"] == "personal"
    assert resolved.notes == {}


@pytest.mark.parametrize("spec_check,key", [
    ({"provider": "ideavalidator"}, "spec_check.provider"),
    ({"url": "https://evil.example.com"}, "spec_check.url"),
])
def test_repo_profile_cannot_enable_or_redirect(tmp_path: Path, spec_check: dict, key: str):
    message = _problems(tmp_path, repo={"spec_check": spec_check})
    assert f"{key}: only allowed in the personal profile" in message


def test_repo_may_set_none_default_url_and_mode(tmp_path: Path):
    repo = {"spec_check": {"provider": "none", "url": DEFAULT_URL, "audience": "ops"}}
    resolved = _resolve(tmp_path, repo=repo)
    assert resolved.profile.spec_check.audience == "ops"
    assert resolved.provenance["spec_check.audience"] == "repo"


def test_required_with_provider_none_is_a_config_error(tmp_path: Path):
    message = _problems(tmp_path, {"spec_check": {"mode": "required"}})
    assert "spec_check.mode: required needs spec_check.provider" in message


def test_repo_required_without_personal_opt_in_is_an_error(tmp_path: Path):
    message = _problems(tmp_path, repo={"spec_check": {"mode": "required"}})
    assert "spec_check.mode: required needs spec_check.provider" in message
