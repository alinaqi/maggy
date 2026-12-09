"""spec_check wiring lifecycle: second apply is a no-op; a repo lock removes only Maggy's entries."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from harness_emitter_helpers import make_sources, project_scope
from harness_spec_check_helpers import MCP_FILES, ON, server_in, spec_profile

from maggy.harness.apply import apply_changes
from maggy.harness.compile import AGENTS, compile_plan, emitters_for


@pytest.fixture(autouse=True)
def _no_xdg(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)


def _apply(profile, scope, emitters) -> None:
    report = apply_changes(compile_plan(profile, scope, emitters), scope.context())
    assert not report.skipped, report.skipped


def _server(scope, agent: str) -> dict | None:
    rel, table = MCP_FILES[(agent, scope.kind)]
    path = scope.root / rel
    return server_in(path.read_text() if path.is_file() else None, path, table)


def test_second_apply_is_a_no_op(tmp_path: Path) -> None:
    scope = project_scope(tmp_path)
    emitters = emitters_for(list(AGENTS), make_sources(tmp_path))
    _apply(spec_profile(ON), scope, emitters)
    again = compile_plan(spec_profile(ON), scope, emitters)
    assert all(c.kind == "unchanged" and c.status == "ok" for c in again), [
        (c.path, c.kind, c.status) for c in again if c.kind != "unchanged"]


def test_repo_lock_off_removes_managed_entries_and_rule(tmp_path: Path) -> None:
    scope = project_scope(tmp_path)
    emitters = emitters_for(list(AGENTS), make_sources(tmp_path))
    _apply(spec_profile(ON), scope, emitters)
    assert all(_server(scope, agent) for agent in AGENTS)
    _apply(spec_profile({"provider": "none"}), scope, emitters)
    assert all(_server(scope, agent) is None for agent in AGENTS)
    assert "spec-check" not in (scope.root / "AGENTS.md").read_text()
    again = compile_plan(spec_profile({"provider": "none"}), scope, emitters)
    assert all(c.kind == "unchanged" for c in again)


def test_user_added_entry_is_left_untouched(tmp_path: Path) -> None:
    scope = project_scope(tmp_path)
    mine = {"type": "http", "url": "https://my.example/mcp"}
    mcp = scope.root / ".mcp.json"
    mcp.write_text(json.dumps({"mcpServers": {"ideavalidator": mine, "other": {"url": "x"}}}, indent=2))
    emitters = emitters_for(["claude"], make_sources(tmp_path))
    _apply(spec_profile({"provider": "none"}), scope, emitters)
    servers = json.loads(mcp.read_text())["mcpServers"]
    assert servers["ideavalidator"] == mine and servers["other"] == {"url": "x"}
