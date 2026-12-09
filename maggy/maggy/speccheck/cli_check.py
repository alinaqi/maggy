"""The steps of `maggy spec check`: settings (opt-in, repo lock), request, checker, report.

Exit codes: 0 ok, 1 questions, 2 blocked, 3 unavailable, 4 refused or usage.
"""

from __future__ import annotations

import json
from pathlib import Path

import typer

from maggy.harness.errors import HarnessConfigError
from maggy.harness.loader import resolve_profile
from maggy.harness.schema_sections import SpecCheck
from maggy.speccheck.factory import NO_KEY, UnavailableChecker
from maggy.speccheck.fake import Outcome, SpecChecker
from maggy.speccheck.keys import PalguKeyError, load_palgu_key
from maggy.speccheck.models import MAX_INTENT, CheckRequest, CheckUnavailable
from maggy.speccheck.report import render
from maggy.speccheck.request import build_request
from maggy.worker.git_ops import GitError, run_git

EXIT = {"ok": 0, "questions": 1, "blocked": 2}
UNAVAILABLE, REFUSED = 3, 4
OFF = ("spec check is off (spec_check.provider: none): pass --send to send this spec to "
       "ideavalidator once, or set spec_check.provider: ideavalidator in ~/.maggy/harness.yaml")


class Refusal(Exception):
    """Nothing is sent: off without --send, locked by the repo, or an unusable spec."""


def repo_root(path: Path) -> Path | None:
    try:
        return Path(run_git(path, ["rev-parse", "--show-toplevel"]))
    except (GitError, OSError):
        return None


def settings(root: Path | None, home: Path, send: bool) -> SpecCheck:
    """The effective spec_check section; Refusal when locked off, or off without --send."""
    try:
        resolved = resolve_profile(root, personal_path=home / ".maggy" / "harness.yaml")
    except HarnessConfigError as exc:
        raise Refusal(str(exc)) from exc
    note = resolved.notes.get("spec_check")
    if note:
        raise Refusal(f"spec check is {note}; nothing was sent")
    section = resolved.profile.spec_check
    if section.provider != "ideavalidator" and not send:
        raise Refusal(OFF)
    return section


def existing_app(root: Path | None, section: SpecCheck, new_product: bool) -> bool:
    if new_product:
        return False
    if section.existing_app != "auto":
        return bool(section.existing_app)
    return root is not None and repo_has_commit(root)


def repo_has_commit(root: Path) -> bool:
    try:
        run_git(root, ["rev-parse", "--verify", "--quiet", "HEAD^{commit}"])
    except GitError:
        return False
    return True


def spec_request(spec: tuple[str, list[dict]], context: dict) -> CheckRequest:
    """The contract-v1 request; Refusal when the spec has no criteria or breaks the limits."""
    intent, criteria = spec
    if not criteria:
        raise Refusal("no acceptance criteria found (write them as '- [AC1] text' lines)")
    try:
        return build_request(intent[:MAX_INTENT], criteria, context)
    except ValueError as exc:
        raise Refusal(f"spec rejected locally: {exc}"[:500]) from exc


def checker_for(env, section: SpecCheck) -> SpecChecker:
    """The configured client, or an always-unavailable checker when no usable key exists."""
    try:
        key = load_palgu_key(env.environ, env.tools.home)
    except PalguKeyError as exc:
        return UnavailableChecker(str(exc))
    return env.make_checker(section.url, key) if key else UnavailableChecker(NO_KEY)


def report(outcome: Outcome, as_json: bool) -> int:
    """Print the outcome; return the exit code."""
    if isinstance(outcome, CheckUnavailable):
        data = {"status": "unavailable", "reason": outcome.reason}
        typer.echo(json.dumps(data) if as_json else f"spec check unavailable: {outcome.reason}")
        return UNAVAILABLE
    typer.echo(outcome.model_dump_json(exclude_unset=True) if as_json else render(outcome))
    return EXIT[outcome.verdict]

