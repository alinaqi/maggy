"""spec_check wiring: the remote `ideavalidator` MCP server and the spec-check rule (plan B6).

The server is the hosted service's `<url>/mcp`; agents sign in INSIDE the MCP session with its
`palgu_login` tool, so no entry carries a key, header or env var. Entries are managed keys: when
the check is off (e.g. a repo lock `spec_check.provider: none`) they are no longer emitted and
harness.lock removes Maggy's earlier entries; entries the user added are never touched.
The rule (rules/spec-check.md) is a managed `spec-check` block beside the instructions block.
"""

from __future__ import annotations

from pathlib import Path

from maggy.harness.emitters import sources as sources_mod
from maggy.harness.emitters.base import EmitterSources
from maggy.harness.schema import HarnessProfile

SERVER = "ideavalidator"
RULE = Path("rules") / "spec-check.md"
RULE_REGION = "spec-check"


def enabled(profile: HarnessProfile) -> bool:
    return profile.spec_check.provider == "ideavalidator"


def mcp_url(profile: HarnessProfile) -> str | None:
    """`<url>/mcp` when the check is on and wired into agents, else None."""
    section = profile.spec_check
    return f"{section.url.rstrip('/')}/mcp" if enabled(profile) and section.mcp else None


def rule_text(sources: EmitterSources) -> str:
    """rules/spec-check.md from the sources root, else from Maggy's own rules."""
    own = sources.root / RULE
    path = own if own.is_file() else sources_mod.sources_root(Path(sources_mod.__file__)) / RULE
    return path.read_text(encoding="utf-8").strip()


def agents_regions(sources: EmitterSources, profile: HarnessProfile) -> dict[str, str]:
    """AGENTS.md blocks: the shared instructions, then the spec-check rule when on."""
    regions = {"instructions": sources_mod.instructions_body(sources, profile)}
    if enabled(profile):
        regions[RULE_REGION] = rule_text(sources)
    return {rid: text for rid, text in regions.items() if text}


def mcp_entry(profile: HarnessProfile, table: str, shape: dict) -> dict[str, dict]:
    """{'<table>.ideavalidator': shape + url} when wired, else {} (never a key or header)."""
    url = mcp_url(profile)
    return {} if url is None else {f"{table}.{SERVER}": {**shape, "url": url}}


CLAUDE = {"type": "http"}
CODEX: dict = {}
OPENCODE = {"type": "remote", "enabled": True}
PI: dict = {}
