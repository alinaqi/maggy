"""Fakes for the `maggy spec` CLI tests: a MockTransport service, a tmp HOME, no network."""

from __future__ import annotations

import json
import subprocess
from dataclasses import replace
from pathlib import Path

import yaml
from spec_cli_service import KEY, SPEC, Service
from typer.testing import CliRunner

from maggy.harness.cli.env import ToolEnv
from maggy.speccheck.cli import SpecCliEnv, app


class FakeAwg:
    """`awg show --json -- REF` stand-in; records argv."""

    def __init__(self, shown: dict | None = None) -> None:
        self.shown = shown
        self.calls: list[list[str]] = []

    def run(self, argv: list[str]) -> subprocess.CompletedProcess:
        assert isinstance(argv, list)
        self.calls.append(argv)
        code, out = (0, json.dumps(self.shown)) if self.shown is not None else (1, "")
        return subprocess.CompletedProcess(argv, code, out, "not found")

    def which(self, name: str) -> str | None:
        return f"/fake/bin/{name}"


def make_env(tmp_path: Path, service: Service, environ: dict | None = None) -> SpecCliEnv:
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    fake = FakeAwg()
    tools = ToolEnv(run=fake.run, which=fake.which, home=home)
    env = {"PALGU_API_KEY": KEY} if environ is None else environ
    return SpecCliEnv(tools=tools, environ=env, make_checker=service.client)


def with_awg(env: SpecCliEnv, awg: FakeAwg) -> SpecCliEnv:
    return replace(env, tools=replace(env.tools, run=awg.run, which=awg.which))


def personal(env: SpecCliEnv, spec_check: dict) -> None:
    path = env.tools.home / ".maggy" / "harness.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump({"spec_check": spec_check}))


def spec_file(tmp_path: Path, text: str = SPEC) -> Path:
    path = tmp_path / "spec.md"
    path.write_text(text)
    return path


def invoke(env: SpecCliEnv, args: list[str], text: str | None = None):
    return CliRunner().invoke(app, args, obj=env, input=text, catch_exceptions=False)


def check(env: SpecCliEnv, repo: Path, args: list[str]):
    """`spec check ARGS --repo REPO` (a tmp repo, never the real working tree)."""
    return invoke(env, ["check", *args, "--repo", str(repo)])
