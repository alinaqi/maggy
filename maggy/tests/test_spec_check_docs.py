"""docs/spec-check.md (plan B8): the user guide exists, covers what a user must know, is
linked from the README docs table and the runner guide, and names real CLI commands."""

from __future__ import annotations

import re
from pathlib import Path

from typer.testing import CliRunner

from maggy.cli import app

ROOT = Path(__file__).resolve().parents[2]
GUIDE = ROOT / "docs" / "spec-check.md"
TOPICS = ("provider: ideavalidator", "advisory", "required", "maggy spec check",
          "maggy spec login", "maggy spec logout", "palgu_login", "check_requirements",
          "PALGU_API_KEY", "~/.maggy/tokens/palgu.token", "0600", "provider: none",
          "author_rounds", "existing_app", "MAGGY_LIVE_SPECCHECK", "Privacy",
          "harness doctor", "harness init")


def test_the_guide_covers_opt_in_modes_cli_mcp_and_privacy() -> None:
    text = GUIDE.read_text(encoding="utf-8")
    missing = [topic for topic in TOPICS if topic not in text]
    assert not missing, f"docs/spec-check.md does not cover: {missing}"


def test_the_guide_is_linked_from_the_readme_and_the_runner_guide() -> None:
    assert "docs/spec-check.md" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert "spec-check.md" in (ROOT / "docs" / "runner.md").read_text(encoding="utf-8")


def test_every_spec_command_in_the_guide_exists() -> None:
    commands = set(re.findall(r"maggy spec (\w+)", GUIDE.read_text(encoding="utf-8")))
    assert commands >= {"check", "login", "logout"}
    for command in sorted(commands):
        done = CliRunner().invoke(app, ["spec", command, "--help"])
        assert done.exit_code == 0, f"maggy spec {command}: {done.output}"
