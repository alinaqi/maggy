"""The Palgu key never reaches annotations, decisions, comments, runner logs or worker env."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from maggy.speccheck import IdeaValidatorClient
from runner_spec_helpers import draft, fenced, make_spec_rig, review
from runner_speccheck_helpers import enable
from speccheck_helpers import KEY, URL, body, finding, responder

ENV_DUMP = """
import json, os
from pathlib import Path
Path({path!r}).open("a").write(json.dumps(dict(os.environ)) + "\\n")
"""


def _dump_env(agent, path: Path) -> None:
    """Make the fake agent CLI also record the environment it was started with."""
    script = agent.root / "agent.py"
    script.write_text(ENV_DUMP.format(path=str(path)) + script.read_text())


def _stored_text(rig, state: Path) -> str:
    item = rig.awg.items[rig.ref]
    logs = [p.read_bytes().decode(errors="replace") for p in state.rglob("*") if p.is_file()]
    return json.dumps([item.annotations, item.comments, rig.awg.nodes], default=str) + "".join(logs)


@pytest.mark.parametrize("mode", ["advisory", "required"])
def test_key_stays_out_of_every_record(tmp_path: Path, monkeypatch, mode: str) -> None:
    monkeypatch.setenv("PALGU_API_KEY", KEY)
    rig = make_spec_rig(tmp_path)
    dump = tmp_path / "env.jsonl"
    for agent in (rig.author, rig.reviewer):
        _dump_env(agent, dump)
    blocked = body("blocked", [finding("wrong", "blocker") | {"message": f"echo {KEY}"}])
    client = IdeaValidatorClient(URL, KEY, transport=responder(200, blocked))
    enable(rig, client, {"mode": mode, "author_rounds": 0})
    rig.author.queue([fenced(draft("Store the card number"))])
    rig.reviewer.queue([fenced(review("ready"))])
    rig.runner.run_once()
    envs = [json.loads(line) for line in dump.read_text().splitlines()]
    assert len(envs) == 2 and all("PALGU_API_KEY" not in env for env in envs)
    assert all(KEY not in json.dumps(env) for env in envs)
    stored = _stored_text(rig, rig.state)
    assert "speccheck:" in stored and KEY not in stored


def test_client_redacts_a_key_echoed_in_a_result() -> None:
    from speccheck_helpers import sample_request
    echoed = body("blocked", [finding("wrong", "blocker") | {"message": f"echo {KEY}"}])
    outcome = IdeaValidatorClient(URL, KEY, transport=responder(200, echoed)).check(
        sample_request())
    assert KEY not in outcome.model_dump_json() and "<redacted>" in outcome.findings[0].message
