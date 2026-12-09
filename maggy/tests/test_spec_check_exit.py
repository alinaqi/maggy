"""Spec check exit (plan B8): the runner's spec stage against the REAL awg CLI and a local fake
ideavalidator HTTP server. blocked -> author fix -> ok -> approved; required questions ->
WAITING_HUMAN with ONE question -> human answer -> ok -> approved; 503 advisory/required; a
redirect is never followed. The Palgu key is sent as a Bearer and stored nowhere else.

Skips (with the reason) only when no awg CLI with the runner flags is available.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from runner_exit_helpers import ExitRig, find_awg, make_exit_rig
from runner_phase4_helpers import answer_as_human, comment_bodies, install_agents, shown
from runner_spec_helpers import draft, fenced, review
from speccheck_exit_helpers import (
    KEY, approval, enable_spec_check, finding, intake, run_once, store_key, stored_text, verdict,
)
from speccheck_fake_server import FakeIdeaValidator

from maggy.harness.cli.awg_tokens import ensure_awg
from maggy.harness.cli.env import ToolEnv
from maggy.speccheck.endpoint import CHECK_PATH

AWG_BIN, SKIP_REASON = find_awg()
pytestmark = pytest.mark.skipif(AWG_BIN is None, reason=f"real awg unavailable: {SKIP_REASON}")
BLOCKER = finding("wrong", "AC1 stores raw card numbers.", "Store a token instead?")
MAJOR = finding("unclear", "AC1 does not name the threshold.", "Over 100 EUR or 50?")
UNAVAILABLE = (503, {"error": "check failed"}, {})


@pytest.fixture
def rig(tmp_path: Path, monkeypatch) -> ExitRig:
    rig, env = make_exit_rig(tmp_path, AWG_BIN)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    for name in ("AWG_TOKEN", "PALGU_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    assert not ensure_awg(ToolEnv(home=rig.home), [])[1]
    return rig


@pytest.fixture
def server() -> Iterator[FakeIdeaValidator]:
    fake = FakeIdeaValidator().start()
    yield fake
    fake.stop()


def _start(rig: ExitRig, settings: dict | None = None) -> tuple[str, tuple]:
    agents = install_agents(rig)
    enable_spec_check(rig, settings)
    store_key(rig)
    return intake(rig), agents


def _queue(agents: tuple, *texts: str) -> None:
    author, reviewer = agents
    author.queue([fenced(draft(text)) for text in texts])
    reviewer.queue([fenced(review("ready")) for _ in texts])


def _assert_key_hygiene(rig: ExitRig, server: FakeIdeaValidator, calls: int) -> None:
    assert [(s.method, s.path) for s in server.seen] == [("POST", CHECK_PATH)] * calls
    assert all(s.authorization == f"Bearer {KEY}" for s in server.seen)
    assert KEY not in stored_text(rig.root / "awg"), "the key leaked into the awg DB"
    assert KEY not in stored_text(rig.home / ".maggy"), "the key leaked into runner state"
    assert KEY not in stored_text(rig.root / "author") + stored_text(rig.root / "reviewer")


def test_blocked_then_author_fix_then_ok_approves(rig: ExitRig, server) -> None:
    ref, agents = _start(rig)
    _queue(agents, "Store the card number", "Store a card token")
    server.script(verdict("blocked", BLOCKER), verdict("ok"))
    assert run_once(rig, server)[:2] == ["spec_approved", ref]
    assert "AC1 stores raw card numbers." in agents[0].prompts()[1]
    assert [s.body["requirements"] for s in server.seen] == [
        [{"id": "AC1", "text": "Store the card number"}],
        [{"id": "AC1", "text": "Store a card token"}]]
    check = approval(rig, ref)["spec_check"]
    assert (check["verdict"], check["status"], check["mode"]) == ("ok", "ok", "advisory")
    assert check["model"] == "fake-reqcheck-1" and check["contract"] == 1
    assert shown(rig, ref)["work"]["acceptance_criteria"] == ["[AC1] Store a card token"]
    _assert_key_hygiene(rig, server, 2)


def test_required_questions_wait_for_one_answer_then_resume(rig: ExitRig, server) -> None:
    ref, agents = _start(rig, {"mode": "required"})
    _queue(agents, "Apply the discount", "Apply the discount to big orders")
    server.script(verdict("questions", MAJOR), verdict("questions", MAJOR))
    assert run_once(rig, server)[:2] == ["waiting_human", ref]
    assert shown(rig, ref)["work"]["state"] == "WAITING_HUMAN"
    assert [b for b in comment_bodies(rig, ref) if "?" in b] == ["Over 100 EUR or 50?"]
    assert approval(rig, ref) == {}
    answer_as_human(rig, ref)
    _queue(agents, "Orders over 100 EUR get 10% off")
    server.script(verdict("ok"))
    assert run_once(rig, server)[:2] == ["spec_approved", ref]
    assert "10% off orders over 100 EUR" in agents[0].prompts()[-1]
    assert server.seen[-1].body["requirements"][0]["text"] == "Orders over 100 EUR get 10% off"
    check = approval(rig, ref)["spec_check"]
    assert (check["verdict"], check["status"], check["mode"]) == ("ok", "ok", "required")
    _assert_key_hygiene(rig, server, 3)


def test_unavailable_in_advisory_approves_with_a_gap(rig: ExitRig, server) -> None:
    ref, agents = _start(rig)
    _queue(agents, "Orders over 100 EUR get 10% off")
    server.script(UNAVAILABLE)
    assert run_once(rig, server)[:2] == ["spec_approved", ref]
    check = approval(rig, ref)["spec_check"]
    assert (check["status"], check["verdict"]) == ("unavailable", None)
    assert check["reason"].startswith("503")
    _assert_key_hygiene(rig, server, 1)


def test_unavailable_in_required_waits_for_a_human(rig: ExitRig, server) -> None:
    ref, agents = _start(rig, {"mode": "required"})
    _queue(agents, "Orders over 100 EUR get 10% off")
    server.script(UNAVAILABLE)
    out = run_once(rig, server)
    assert out[:2] == ["waiting_human", ref]
    assert out[2].startswith("requirements check unavailable: 503")
    assert shown(rig, ref)["work"]["state"] == "WAITING_HUMAN"
    assert approval(rig, ref) == {}
    _assert_key_hygiene(rig, server, 1)


def test_a_redirect_is_unavailable_and_never_followed(rig: ExitRig, server) -> None:
    ref, agents = _start(rig)
    _queue(agents, "Orders over 100 EUR get 10% off")
    server.script((307, {}, {"location": f"{server.url}/stolen"}))
    assert run_once(rig, server)[:2] == ["spec_approved", ref]
    assert approval(rig, ref)["spec_check"]["reason"] == "redirect (307) refused"
    _assert_key_hygiene(rig, server, 1)
