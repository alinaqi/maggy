"""`maggy harness doctor` spec_check rows: state, key file, url, probe, MCP wiring, repo lock."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from harness_cli_helpers import TESTED, FakeTools, invoke, make_env, write_profile
from harness_helpers import repo_file, write_yaml
from harness_spec_check_helpers import ON, SECRET

AGENTS = ["claude", "codex", "opencode", "pi"]
LOCK = {"spec_check": {"provider": "none"}, "locked": ["spec_check.provider"]}


@pytest.fixture(autouse=True)
def _no_xdg(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)


def _env(tmp_path: Path, spec_check: dict | None = None):
    env = make_env(tmp_path, FakeTools(dict(TESTED), awg={"initialised": True}))
    write_profile(env, {"agents": {"installed": AGENTS}, "work": {"provider": "none"},
                        "spec_check": spec_check or {}})
    (tmp_path / "repo").mkdir(exist_ok=True)
    return env


def _key(env, mode: int = 0o600) -> Path:
    path = env.home / ".maggy" / "tokens" / "palgu.token"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(SECRET)
    path.chmod(mode)
    return path


def _doctor(env, tmp_path: Path, *extra: str):
    return invoke(env, ["doctor", "--repo", str(tmp_path / "repo"), *extra])


def test_off_by_default_says_opt_in(tmp_path: Path) -> None:
    result = _doctor(_env(tmp_path), tmp_path)
    assert result.exit_code == 0, result.output
    assert "spec_check: off (opt-in" in result.output
    assert "ideavalidator MCP" not in result.output


def test_enabled_and_wired_reports_every_row(tmp_path: Path) -> None:
    env = _env(tmp_path, ON)
    path = _key(env)
    assert invoke(env, ["apply", "--yes"]).exit_code == 0
    result = _doctor(env, tmp_path)
    out = result.output
    assert result.exit_code == 0, out
    assert "spec_check: on (provider ideavalidator, mode advisory)" in out
    assert f"spec_check: Palgu key file {path} (0600)" in out
    assert "spec_check: url https, host ideavalidator-web.onrender.com (default)" in out
    assert "spec_check: reachability not probed (offline; pass --probe)" in out
    for agent in AGENTS:
        assert f"{agent}: ideavalidator MCP wired" in out
    assert SECRET not in out


def test_missing_key_warns_and_loose_key_errors(tmp_path: Path) -> None:
    env = _env(tmp_path, ON)
    assert "WARN spec_check: no Palgu key file" in _doctor(env, tmp_path).output
    _key(env, 0o644)
    result = _doctor(env, tmp_path)
    assert result.exit_code == 1
    assert "ERROR spec_check: Palgu key file" in result.output and "0600" in result.output


def test_not_wired_and_other_host_warn(tmp_path: Path) -> None:
    env = _env(tmp_path, {**ON, "url": "https://iv.example.com"})
    _key(env)
    out = _doctor(env, tmp_path).output
    assert "WARN spec_check: url host iv.example.com is not the default" in out
    assert "WARN claude: ideavalidator MCP not wired" in out


def test_probe_checks_health_and_reports_failure(tmp_path: Path) -> None:
    env = _env(tmp_path, ON)
    _key(env)
    seen: list[str] = []
    env.probe = lambda url: seen.append(url) or None
    assert "spec_check: https://ideavalidator-web.onrender.com reachable" in _doctor(env, tmp_path, "--probe").output
    assert seen == ["https://ideavalidator-web.onrender.com/health"]
    env.probe = lambda url: "connect timeout"
    assert "WARN spec_check: not reachable" in _doctor(env, tmp_path, "--probe").output


def test_repo_lock_is_reported_with_user_added_entry(tmp_path: Path) -> None:
    env = _env(tmp_path, {**ON, "mode": "required"})
    write_yaml(repo_file(tmp_path / "repo"), LOCK)
    mcp = tmp_path / "repo" / ".mcp.json"
    mcp.write_text(json.dumps({"mcpServers": {"ideavalidator": {"type": "http", "url": "x"}}}))
    out = _doctor(env, tmp_path).output
    assert "spec_check: off: locked off by the repo profile" in out
    assert f"WARN claude: user-added ideavalidator MCP entry in {mcp}" in out

