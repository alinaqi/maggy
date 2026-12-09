"""spec_check: a repo lock provider:none overrides a personal required; `harness show`."""

from __future__ import annotations

from pathlib import Path

from harness_cli_helpers import TESTED, FakeTools, invoke, make_env, write_profile
from harness_helpers import repo_file, write_yaml

from maggy.harness import resolve_profile

DEFAULT_URL = "https://ideavalidator-web.onrender.com"
ON = {"provider": "ideavalidator"}


def _resolve(tmp_path: Path, personal: dict | str = "", repo: dict | None = None):
    home = write_yaml(tmp_path / "home" / "harness.yaml", personal)
    root = tmp_path / "repo"
    if repo is not None:
        write_yaml(repo_file(root), repo)
    return resolve_profile(repo_root=root, personal_path=home)


def test_repo_lock_none_overrides_personal_required(tmp_path: Path):
    repo = {"spec_check": {"provider": "none"}, "locked": ["spec_check.provider"]}
    resolved = _resolve(tmp_path, {"spec_check": {**ON, "mode": "required"}}, repo)
    assert resolved.profile.spec_check.provider == "none"
    assert resolved.provenance["spec_check.provider"] == "repo-locked"
    assert "locked off by the repo profile" in resolved.notes["spec_check"]


def test_repo_lock_of_whole_section_also_turns_it_off(tmp_path: Path):
    repo = {"spec_check": {"provider": "none"}, "locked": ["spec_check"]}
    resolved = _resolve(tmp_path, {"spec_check": {**ON, "mode": "required"}}, repo)
    assert resolved.profile.spec_check.provider == "none"
    assert "spec_check" in resolved.notes


def test_unlocked_repo_none_does_not_override_personal(tmp_path: Path):
    resolved = _resolve(tmp_path, {"spec_check": ON}, {"spec_check": {"provider": "none"}})
    assert resolved.profile.spec_check.provider == "ideavalidator"
    assert resolved.notes == {}


def test_show_displays_spec_check_with_provenance(tmp_path: Path):
    env = make_env(tmp_path, FakeTools(dict(TESTED)))
    write_profile(env, {"spec_check": {**ON, "mode": "required"}})
    repo = tmp_path / "repo"
    write_yaml(repo_file(repo), {"spec_check": {"audience": "ops"}})
    result = invoke(env, ["show", "--repo", str(repo)])
    assert result.exit_code == 0, result.output
    rows = rows_of(result.output)
    assert rows["spec_check.provider"] == ["ideavalidator", "personal"]
    assert rows["spec_check.mode"] == ["required", "personal"]
    assert rows["spec_check.audience"] == ["ops", "repo"]
    assert rows["spec_check.url"] == [DEFAULT_URL, "default"]
    assert rows["spec_check.author_rounds"] == ["1", "default"]


def test_show_prints_the_repo_lock_reason(tmp_path: Path):
    env = make_env(tmp_path, FakeTools(dict(TESTED)))
    write_profile(env, {"spec_check": {**ON, "mode": "required"}})
    repo = tmp_path / "repo"
    write_yaml(repo_file(repo), {"spec_check": {"provider": "none"},
                                 "locked": ["spec_check.provider"]})
    result = invoke(env, ["show", "--repo", str(repo)])
    assert result.exit_code == 0, result.output
    assert rows_of(result.output)["spec_check.provider"] == ["none", "repo-locked"]
    assert "note: spec_check: locked off by the repo profile" in result.output


def rows_of(output: str) -> dict[str, list[str]]:
    return {ln.split()[0]: ln.split()[1:] for ln in output.splitlines() if ln.split()}
