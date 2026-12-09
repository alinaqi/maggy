"""What `maggy spec` touches outside Python; tests inject a SpecCliEnv as the Typer obj."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

import typer

from maggy.harness.cli.env import ToolEnv
from maggy.speccheck.client import IdeaValidatorClient
from maggy.speccheck.fake import SpecChecker


@dataclass
class SpecCliEnv:
    tools: ToolEnv = field(default_factory=ToolEnv)
    environ: Mapping[str, str] = field(default_factory=lambda: os.environ)
    make_checker: Callable[[str, str], SpecChecker] = IdeaValidatorClient


def get_spec_env(ctx: typer.Context) -> SpecCliEnv:
    found = ctx.find_object(SpecCliEnv)
    return found if found is not None else SpecCliEnv()
