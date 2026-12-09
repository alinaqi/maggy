"""`maggy spec login` / `logout`: the Palgu key in ~/.maggy/tokens/palgu.token (mode 0600).

The key comes from PALGU_API_KEY or a hidden prompt and is never echoed.
"""

from __future__ import annotations

import typer

from maggy.harness.fs_safe import atomic_write
from maggy.speccheck.cli_env import get_spec_env
from maggy.speccheck.keys import ENV_VAR, palgu_token_path


def login(ctx: typer.Context) -> None:
    """Store a Palgu key (from PALGU_API_KEY or a hidden prompt) for the spec check."""
    env = get_spec_env(ctx)
    key = (env.environ.get(ENV_VAR) or "").strip() or typer.prompt(
        "Palgu API key", hide_input=True, default="", show_default=False).strip()
    if not key:
        typer.echo("refused: no key given", err=True)
        raise typer.Exit(4)
    path = palgu_token_path(env.tools.home)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    atomic_write(path, key, 0o600)
    typer.echo(f"stored the Palgu key in {path} (mode 0600)")


def logout(ctx: typer.Context) -> None:
    """Remove the stored Palgu key."""
    path = palgu_token_path(get_spec_env(ctx).tools.home)
    existed = path.is_file()
    path.unlink(missing_ok=True)
    typer.echo(f"removed {path}" if existed else "no stored Palgu key")
