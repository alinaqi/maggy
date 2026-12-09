"""spec_check wiring per agent: remote `ideavalidator` MCP + the spec-check rule, no key anywhere."""

from __future__ import annotations

from pathlib import Path

import pytest
from harness_emitter_helpers import make_sources, project_scope, user_scope
from harness_spec_check_helpers import (
    AGENTS_MD, EMITTERS, EXPECTED, ON, SECRET, change_for, planned_server, spec_profile,
)

CASES = [(agent, scope) for agent in EMITTERS for scope in (user_scope, project_scope)]


@pytest.fixture(autouse=True)
def _no_xdg(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)


def _plan(tmp_path: Path, agent: str, wiring: tuple):
    make_scope, profile = wiring
    scope = make_scope(tmp_path)
    return scope, EMITTERS[agent](make_sources(tmp_path)).plan(profile, scope)


@pytest.mark.parametrize(("agent", "make_scope"), CASES)
def test_enabled_adds_remote_mcp_server_without_key(tmp_path: Path, agent, make_scope) -> None:
    scope, changes = _plan(tmp_path, agent, (make_scope, spec_profile(ON)))
    assert planned_server(changes, scope, agent) == EXPECTED[agent]


@pytest.mark.parametrize(("agent", "make_scope"), CASES)
def test_enabled_adds_the_spec_check_rule_block(tmp_path: Path, agent, make_scope) -> None:
    profile = spec_profile(ON, instructions={"include": []})
    scope, changes = _plan(tmp_path, agent, (make_scope, profile))
    text = change_for(changes, scope.root / AGENTS_MD[(agent, scope.kind)]).after
    assert "<!-- maggy:begin spec-check -->" in text
    for phrase in ("check_requirements", "palgu_login", "maggy spec check", "ONE question"):
        assert phrase in text


def test_claude_imports_agents_md_when_only_the_rule_is_emitted(tmp_path: Path) -> None:
    profile = spec_profile(ON, instructions={"include": []})
    scope, changes = _plan(tmp_path, "claude", (project_scope, profile))
    assert "@AGENTS.md" in change_for(changes, scope.root / "CLAUDE.md").after


@pytest.mark.parametrize(("agent", "make_scope"), CASES)
def test_disabled_emits_neither_server_nor_rule(tmp_path: Path, agent, make_scope) -> None:
    scope, changes = _plan(tmp_path, agent, (make_scope, spec_profile()))
    assert planned_server(changes, scope, agent) is None
    assert not any("ideavalidator" in (c.after or "") or "spec-check" in (c.after or "") for c in changes)


@pytest.mark.parametrize("agent", list(EMITTERS))
def test_mcp_false_keeps_the_rule_but_no_server(tmp_path: Path, agent) -> None:
    profile = spec_profile({**ON, "mcp": False})
    scope, changes = _plan(tmp_path, agent, (user_scope, profile))
    assert planned_server(changes, scope, agent) is None
    assert "maggy:begin spec-check" in change_for(changes, scope.root / AGENTS_MD[(agent, "user")]).after


@pytest.mark.parametrize("agent", list(EMITTERS))
def test_custom_url_gets_mcp_path(tmp_path: Path, agent) -> None:
    profile = spec_profile({**ON, "url": "https://iv.example.com/"})
    scope, changes = _plan(tmp_path, agent, (user_scope, profile))
    assert planned_server(changes, scope, agent)["url"] == "https://iv.example.com/mcp"


@pytest.mark.parametrize("case", CASES)
def test_no_palgu_key_in_any_emitted_file(tmp_path: Path, monkeypatch, case) -> None:
    agent, make_scope = case
    monkeypatch.setenv("PALGU_API_KEY", SECRET)
    token = tmp_path / "home" / ".maggy" / "tokens" / "palgu.token"
    token.parent.mkdir(parents=True)
    token.write_text(SECRET)
    scope, changes = _plan(tmp_path, agent, (make_scope, spec_profile(ON)))
    for change in changes:
        text = change.after or ""
        assert SECRET not in text and "PALGU_API_KEY" not in text and "palgu.token" not in text
    server = planned_server(changes, scope, agent)
    assert not {"headers", "env", "bearer_token_env_var", "http_headers"} & set(server)
