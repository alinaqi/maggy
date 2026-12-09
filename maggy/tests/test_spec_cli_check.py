"""`maggy spec check`: exit codes per verdict, opt-in refusal, repo lock, --json, output."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
import yaml
from spec_cli_helpers import check, make_env, personal, spec_file
from spec_cli_service import KEY, Service, body

ON = {"provider": "ideavalidator"}


@pytest.mark.parametrize(("verdict", "code"), [("ok", 0), ("questions", 1), ("blocked", 2)])
def test_exit_code_follows_the_verdict(tmp_path: Path, verdict: str, code: int):
    env = make_env(tmp_path, Service(verdict))
    personal(env, ON)
    result = check(env, tmp_path, [str(spec_file(tmp_path))])
    assert result.exit_code == code, result.output
    assert KEY not in result.output


@pytest.mark.parametrize("environ", [None, {}])
def test_unavailable_exits_3(tmp_path: Path, environ: dict | None):
    service = Service("ok", status=503 if environ is None else 200)
    env = make_env(tmp_path, service, environ=environ)
    personal(env, ON)
    result = check(env, tmp_path, [str(spec_file(tmp_path))])
    assert result.exit_code == 3
    assert "unavailable" in result.output


def test_refuses_without_opt_in_and_sends_with_send(tmp_path: Path):
    service = Service("ok")
    env = make_env(tmp_path, service)
    refused = check(env, tmp_path, [str(spec_file(tmp_path))])
    assert refused.exit_code == 4 and service.requests == []
    assert "--send" in refused.output
    sent = check(env, tmp_path, [str(spec_file(tmp_path)), "--send"])
    assert sent.exit_code == 0 and len(service.requests) == 1


def test_repo_lock_refuses_even_with_send(tmp_path: Path):
    service = Service("ok")
    env = make_env(tmp_path, service)
    personal(env, ON)
    repo = tmp_path / "repo"
    (repo / ".maggy").mkdir(parents=True)
    (repo / ".maggy" / "harness.yaml").write_text(yaml.safe_dump(
        {"spec_check": {"provider": "none"}, "locked": ["spec_check.provider"]}))
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    result = check(env, repo, [str(spec_file(tmp_path)), "--send"])
    assert result.exit_code == 4 and service.requests == []
    assert "locked off by the repo profile" in result.output


def test_json_prints_the_contract_response(tmp_path: Path):
    env = make_env(tmp_path, Service("blocked"))
    personal(env, ON)
    result = check(env, tmp_path, [str(spec_file(tmp_path)), "--json"])
    assert result.exit_code == 2
    assert json.loads(result.stdout) == body("blocked")


def test_human_output_groups_by_severity_with_suggestions(tmp_path: Path):
    env = make_env(tmp_path, Service("blocked"))
    personal(env, ON)
    out = check(env, tmp_path, [str(spec_file(tmp_path))]).stdout
    assert "verdict: blocked" in out and "blocked summary" in out
    assert out.index("BLOCKER") < out.index("MAJOR")
    assert "[AC2] AC2 contradicts AC1" in out and "suggested: Drop the stacking rule" in out
    assert "question: Which coupon codes?" in out and "https://example.com/doc" in out


def test_missing_argument_is_usage_exit_4(tmp_path: Path):
    env = make_env(tmp_path, Service("ok"))
    assert check(env, tmp_path, []).exit_code == 4
