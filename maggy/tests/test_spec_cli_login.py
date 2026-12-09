"""`maggy spec login` / `logout`: the Palgu key in ~/.maggy/tokens/palgu.token (0600)."""

from __future__ import annotations

import stat
from pathlib import Path

from spec_cli_helpers import invoke, make_env
from spec_cli_service import KEY, Service
from typer.testing import CliRunner

from maggy.cli import app as maggy_app
from maggy.speccheck.keys import palgu_token_path


def _mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def test_login_from_env_writes_0600_and_never_echoes(tmp_path: Path):
    env = make_env(tmp_path, Service())
    result = invoke(env, ["login"])
    path = palgu_token_path(env.tools.home)
    assert result.exit_code == 0, result.output
    assert path.read_text() == KEY and _mode(path) == 0o600
    assert _mode(path.parent) == 0o700
    assert KEY not in result.output and str(path) in result.output


def test_login_hidden_prompt_does_not_echo_the_key(tmp_path: Path):
    env = make_env(tmp_path, Service(), environ={})
    result = invoke(env, ["login"], text="pk-typed-SECRET\n")
    path = palgu_token_path(env.tools.home)
    assert result.exit_code == 0, result.output
    assert path.read_text() == "pk-typed-SECRET" and _mode(path) == 0o600
    assert "pk-typed-SECRET" not in result.output


def test_login_with_empty_key_refuses(tmp_path: Path):
    env = make_env(tmp_path, Service(), environ={})
    result = invoke(env, ["login"], text="   \n")
    assert result.exit_code == 4
    assert not palgu_token_path(env.tools.home).exists()


def test_logout_removes_the_token_file(tmp_path: Path):
    env = make_env(tmp_path, Service())
    invoke(env, ["login"])
    result = invoke(env, ["logout"])
    assert result.exit_code == 0
    assert not palgu_token_path(env.tools.home).exists()
    assert invoke(env, ["logout"]).exit_code == 0


def test_spec_is_registered_on_the_maggy_cli():
    result = CliRunner().invoke(maggy_app, ["spec", "--help"])
    assert result.exit_code == 0
    assert "check" in result.output and "login" in result.output
