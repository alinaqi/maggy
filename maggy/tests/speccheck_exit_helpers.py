"""Spec-check exit rig (plan B8): the Phase 4 rig (real awg, temp HOME, replay agents) with
`spec_check` on in the personal profile, the Palgu key stored by `maggy spec login`, and the
runner's checker pointed at a local fake ideavalidator over http (the client's explicit
localhost allowance; the profile URL itself stays https)."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
from dataclasses import replace
from pathlib import Path

from runner_exit_helpers import ExitRig
from runner_phase4_helpers import ambiguous_issue
from runner_speccheck_helpers import SEVERITY
from speccheck_fake_server import FakeIdeaValidator, Reply

from maggy.runner.cli_setup import RunCliOptions, build_runner
from maggy.runner.stages.spec_version import SPEC_APPROVED
from maggy.speccheck import Endpoint, IdeaValidatorClient, load_palgu_key

KEY = "palgu-test-key-7f3a9c"


def verdict(kind: str, *findings: dict) -> Reply:
    """A 200 contract-v1 response from the fake service with `kind` as the verdict."""
    body = {"verdict": kind, "findings": list(findings), "summary": f"{kind} summary",
            "model": "fake-reqcheck-1", "duration_ms": 1200, "contract": 1}
    return 200, body, {}


def finding(kind: str, message: str, question: str | None = None) -> dict:
    """A finding on AC1 with the contract's fixed severity for `kind`, and one evidence quote."""
    return {"req_id": "AC1", "kind": kind, "severity": SEVERITY[kind], "message": message,
            "question": question, "suggested_text": None,
            "evidence": [{"url": "https://example.invalid/rule", "quote": "a quote"}]}


def enable_spec_check(rig: ExitRig, settings: dict | None = None) -> None:
    profile_file = rig.home / ".maggy" / "harness.yaml"
    data = json.loads(profile_file.read_text())
    data["spec_check"] = {"provider": "ideavalidator", **(settings or {})}
    profile_file.write_text(json.dumps(data))


def store_key(rig: ExitRig) -> None:
    """`maggy spec login` with the key in that one process's env only (never the runner's)."""
    done = subprocess.run(rig.maggy_argv("spec", "login"), cwd=rig.root, capture_output=True,
                          text=True, check=False, env={**os.environ, "PALGU_API_KEY": KEY})
    assert done.returncode == 0, done.stderr
    assert KEY not in done.stdout + done.stderr


def run_once(rig: ExitRig, server: FakeIdeaValidator) -> list[str]:
    """One `maggy run --once` pass in-process, its checker aimed at the local fake."""
    opts = RunCliOptions(once=True, project=None, adapter=None, repo=rig.repo,
                         state_dir=None, awg_bin=rig.awg_bin)
    runner = build_runner(opts)
    assert isinstance(runner.config.spec_checker, IdeaValidatorClient), "key not found"
    key = load_palgu_key(os.environ, rig.home)
    local = IdeaValidatorClient(Endpoint(server.url, allow_local_http=True), key or "")
    runner.config = replace(runner.config, spec_checker=local)
    [report] = runner.run(once=True)
    return [report.outcome, report.ref or "-", report.detail]


def intake(rig: ExitRig) -> str:
    rig.gh.issues([ambiguous_issue(7)])
    done = rig.maggy("run", "intake", "--repo", "acme/shop", "--label", "factory",
                     "--awg-bin", str(rig.awg_bin), "--checkout", str(rig.repo))
    assert done.returncode == 0, done.stderr
    [item] = rig.awg("list", "--json")["items"]
    return str(item["display_id"])


def approval(rig: ExitRig, ref: str) -> dict:
    found = [d for d in rig.awg("decisions", ref, "--json")
             if (d.get("properties") or {}).get("key") == SPEC_APPROVED]
    return dict(found[-1]["properties"]["data"]) if found else {}


def stored_text(root: Path) -> str:
    """Every file under `root` as text, SQLite databases as their full SQL dump; `tokens/`
    dirs (where credentials live by design, mode 0600) are skipped."""
    parts = []
    for path in sorted(p for p in root.rglob("*") if p.is_file() and "tokens" not in p.parts):
        parts.append(path.read_bytes().decode("utf-8", errors="replace"))
        if path.read_bytes()[:16] == b"SQLite format 3\x00":
            parts.append(_dump(path))
    return "\n".join(parts)


def _dump(path: Path) -> str:
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return "\n".join(connection.iterdump())
    finally:
        connection.close()
