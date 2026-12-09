"""Shared fixtures for the spec_check harness wiring tests (MCP + rule)."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

from harness_emitter_helpers import fixture_profile

from maggy.harness.changes import FileChange
from maggy.harness.emitters import ClaudeEmitter, CodexEmitter, OpenCodeEmitter, PiEmitter
from maggy.harness.emitters.base import Scope

URL = "https://ideavalidator-web.onrender.com/mcp"
SECRET = "palgu_sk_live_DO-NOT-LEAK-0123456789abcdef"
EMITTERS = {"claude": ClaudeEmitter, "codex": CodexEmitter, "opencode": OpenCodeEmitter, "pi": PiEmitter}
ON = {"provider": "ideavalidator"}

# (agent, scope kind) -> (config path under the scope root, dotted key of the server entry)
MCP_FILES = {
    ("claude", "user"): (".claude.json", "mcpServers"),
    ("claude", "project"): (".mcp.json", "mcpServers"),
    ("codex", "user"): (".codex/config.toml", "mcp_servers"),
    ("codex", "project"): (".codex/config.toml", "mcp_servers"),
    ("opencode", "user"): (".config/opencode/opencode.json", "mcp"),
    ("opencode", "project"): ("opencode.json", "mcp"),
    ("pi", "user"): (".pi/agent/mcp.json", "mcpServers"),
    ("pi", "project"): (".pi/mcp.json", "mcpServers"),
}
EXPECTED = {
    "claude": {"type": "http", "url": URL},
    "codex": {"url": URL},
    "opencode": {"type": "remote", "url": URL, "enabled": True},
    "pi": {"url": URL},
}
AGENTS_MD = {
    ("claude", "user"): ".claude/AGENTS.md", ("claude", "project"): "AGENTS.md",
    ("codex", "user"): ".codex/AGENTS.md", ("codex", "project"): "AGENTS.md",
    ("opencode", "user"): ".config/opencode/AGENTS.md", ("opencode", "project"): "AGENTS.md",
    ("pi", "user"): ".pi/agent/AGENTS.md", ("pi", "project"): "AGENTS.md",
}


def spec_profile(spec_check: dict | None = None, **overrides):
    """The fixture profile with AWG off (so only spec_check wiring is in play)."""
    data = {"work": {"provider": "none"}, **overrides}
    if spec_check is not None:
        data["spec_check"] = spec_check
    return fixture_profile(**data)


def parse(path: Path, text: str) -> dict:
    return tomllib.loads(text) if path.suffix == ".toml" else json.loads(text)


def server_in(text: str | None, path: Path, table: str) -> dict | None:
    """The ideavalidator entry of a config text (None when absent)."""
    if not text:
        return None
    return parse(path, text).get(table, {}).get("ideavalidator")


def change_for(changes: list[FileChange], path: Path) -> FileChange | None:
    found = [c for c in changes if c.path == path]
    return found[0] if found else None


def planned_server(changes: list[FileChange], scope: Scope, agent: str) -> dict | None:
    rel, table = MCP_FILES[(agent, scope.kind)]
    change = change_for(changes, scope.root / rel)
    return server_in(change.after if change else None, scope.root / rel, table)
