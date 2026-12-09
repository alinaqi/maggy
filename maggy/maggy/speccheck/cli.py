"""`maggy spec`: check a spec's acceptance criteria with ideavalidator; store the Palgu key.

`check` sends only when spec_check.provider is ideavalidator or --send is given, and never
under a repo lock. The key is read from PALGU_API_KEY or ~/.maggy/tokens/palgu.token (0600)
and is never printed, logged or put in argv.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass
from pathlib import Path

import typer
from typer.core import TyperCommand

from maggy.harness.cli.command import options_command
from maggy.harness.schema_sections import SpecCheck
from maggy.speccheck import cli_check as steps
from maggy.speccheck.cli_auth import login, logout
from maggy.speccheck.cli_env import SpecCliEnv, get_spec_env
from maggy.speccheck.models import CheckRequest
from maggy.speccheck.spec_source import SpecSourceError, load_spec

# The click module Typer's commands are built on (the click package, or the copy newer Typer
# vendors): its UsageError is the one parse_args raises, whatever the Typer version.
_CLICK = inspect.getmodule(TyperCommand.__mro__[1])
UsageError = _CLICK.UsageError
Context = typer.Context

app = typer.Typer(help="Check spec acceptance criteria with ideavalidator (opt-in).",
                  no_args_is_help=True)


class _UsageExit4(TyperCommand):
    """Usage errors exit 4 so exit 2 always means `blocked`."""

    def parse_args(self, ctx: Context, args: list[str]) -> list[str]:
        try:
            return super().parse_args(ctx, args)
        except UsageError as exc:
            exc.exit_code = steps.REFUSED
            raise


@dataclass
class CheckOptions:
    target: str = typer.Argument(..., help="Markdown spec file or AWG ref (e.g. AWG-12).")
    json_out: bool = typer.Option(False, "--json", help="Print the contract response as JSON.")
    send: bool = typer.Option(False, "--send", help="Send even though spec_check is off.")
    intent: str | None = typer.Option(None, "--intent", help="Intent (default: the heading).")
    new_product: bool = typer.Option(False, "--new-product", help="Not an existing app.")
    repo: Path = typer.Option(Path("."), "--repo", help="Repository whose profile applies.")


@app.command("check", cls=_UsageExit4)
@options_command(CheckOptions)
def check(ctx: typer.Context, opts: CheckOptions) -> None:
    """Check a spec's criteria; exit 0 ok, 1 questions, 2 blocked, 3 unavailable, 4 refused."""
    env = get_spec_env(ctx)
    try:
        request, section = _prepare(env, opts)
    except (steps.Refusal, SpecSourceError) as exc:
        typer.echo(f"refused: {exc}", err=True)
        raise typer.Exit(steps.REFUSED) from exc
    outcome = steps.checker_for(env, section).check(request)
    raise typer.Exit(steps.report(outcome, opts.json_out))


def _prepare(env: SpecCliEnv, opts: CheckOptions) -> tuple[CheckRequest, SpecCheck]:
    root = steps.repo_root(opts.repo)
    section = steps.settings(root, env.tools.home, opts.send)
    intent, criteria = load_spec(opts.target, env.tools)
    context = {"project": root.name if root else None, "audience": section.audience,
               "existing_app": steps.existing_app(root, section, opts.new_product)}
    return steps.spec_request((opts.intent or intent, criteria), context), section


app.command("login")(login)
app.command("logout")(logout)

__all__ = ["SpecCliEnv", "app"]
