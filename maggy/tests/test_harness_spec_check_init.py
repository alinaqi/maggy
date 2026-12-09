"""`harness init` spec_check opt-in question, and workers never get the ideavalidator MCP."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from harness_cli_helpers import TESTED, FakeTools, invoke, make_env
from worker_launch_helpers import profile, shipped

from maggy.harness.loader import read_layer
from maggy.worker.launch import resolve_launch
from maggy.worker.templating import ArgvValues

QUESTION = "Check specs with ideavalidator?"


def _init(tmp_path: Path, args: list[str], text: str | None = None) -> tuple[dict, str]:
    env = make_env(tmp_path, FakeTools({"claude": TESTED["claude"]}))
    result = invoke(env, ["init", *args], text=text)
    assert result.exit_code == 0, result.output
    path = env.home / ".maggy" / "harness.yaml"
    read_layer(path, personal=True)
    return yaml.safe_load(path.read_text()), result.output


def test_yes_keeps_spec_check_off_and_asks_nothing(tmp_path: Path) -> None:
    data, out = _init(tmp_path, ["--yes"])
    assert (data.get("spec_check") or {}).get("provider", "none") == "none"
    assert QUESTION not in out


def test_interview_default_is_no(tmp_path: Path) -> None:
    data, out = _init(tmp_path, [], "\n\nn\nn\n\n")
    assert QUESTION in out and "sends spec text" in out
    assert (data.get("spec_check") or {}).get("provider", "none") == "none"


def test_interview_yes_opts_in(tmp_path: Path) -> None:
    data, _ = _init(tmp_path, [], "\n\nn\nn\ny\n")
    assert data["spec_check"] == {"provider": "ideavalidator"}


def _argv(name: str) -> tuple[list[str], dict]:
    plan = resolve_launch(shipped(name), profile(), "read_only")
    return plan.argv(ArgvValues(prompt="p", workspace="/ws", permission="read_only")), plan.env


def test_claude_worker_loads_no_configured_mcp_servers() -> None:
    argv, _ = _argv("claude")
    assert "--strict-mcp-config" in argv
    assert argv[argv.index("--mcp-config") + 1] == '{"mcpServers":{}}'


def test_codex_worker_disables_the_ideavalidator_server() -> None:
    argv, _ = _argv("codex")
    assert "mcp_servers.ideavalidator.enabled=false" in argv
    assert not any("onrender" in item for item in argv)


def test_opencode_worker_disables_the_ideavalidator_server() -> None:
    _, env = _argv("opencode")
    server = json.loads(env["OPENCODE_CONFIG_CONTENT"])["mcp"]["ideavalidator"]
    assert server["enabled"] is False


def test_pi_worker_loads_no_extensions() -> None:
    argv, _ = _argv("pi")
    assert "--no-extensions" in argv
