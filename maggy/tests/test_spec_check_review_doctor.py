"""Review fixes: doctor compares the stored MCP entry to the profile; probe survives bad URLs."""

from __future__ import annotations

from pathlib import Path

import httpx
from harness_cli_helpers import TESTED, FakeTools, invoke, make_env, write_profile
from harness_spec_check_helpers import ON

from maggy.harness.cli.env import http_probe

AGENTS = ["claude", "codex", "opencode", "pi"]


def _profile(env, spec_check: dict) -> None:
    write_profile(env, {"agents": {"installed": AGENTS}, "work": {"provider": "none"},
                        "spec_check": spec_check})


def test_changed_url_after_apply_warns_instead_of_wired(tmp_path: Path) -> None:
    env = make_env(tmp_path, FakeTools(dict(TESTED), awg={"initialised": True}))
    _profile(env, ON)
    (tmp_path / "repo").mkdir()
    assert invoke(env, ["apply", "--yes"]).exit_code == 0
    _profile(env, {**ON, "url": "https://iv.example.com"})
    out = invoke(env, ["doctor", "--repo", str(tmp_path / "repo")]).output
    assert "claude: ideavalidator MCP wired" not in out
    assert "WARN claude: ideavalidator MCP entry in" in out and "differs" in out


def test_probe_reports_invalid_url_instead_of_raising(monkeypatch) -> None:
    def boom(url, **kwargs):
        raise httpx.InvalidURL("Invalid port: 'bad'")
    monkeypatch.setattr(httpx, "head", boom)
    assert http_probe("https://example.com:bad") == "InvalidURL"
