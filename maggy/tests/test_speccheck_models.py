"""Contract-v1 request builder limits, canonical request_sha and the fake checker."""

from __future__ import annotations

import pytest
from speccheck_helpers import body, finding, sample_request

from maggy.speccheck import (
    CheckResult, CheckUnavailable, FakeSpecChecker, build_request, request_sha,
)


def _reqs(count: int, text: str = "t") -> list[dict]:
    return [{"id": f"AC{i}", "text": text} for i in range(count)]


def test_build_request_fills_contract_defaults():
    req = sample_request()
    assert req.depth == "quick"
    assert req.requirements[0].id == "AC1"
    assert req.context.existing_app is True


@pytest.mark.parametrize("intent, reqs", [
    ("", _reqs(1)),
    ("   ", _reqs(1)),
    ("x" * 4001, _reqs(1)),
    ("ok", []),
    ("ok", _reqs(201)),
    ("ok", [{"id": "A", "text": "t"}, {"id": "A", "text": "u"}]),
    ("ok", [{"id": "", "text": "t"}]),
    ("ok", [{"id": "A", "text": "  "}]),
    ("ok", _reqs(1, "x" * 4001)),
    ("ok", [{"id": "A", "text": "t", "extra": 1}]),
])
def test_build_request_enforces_limits(intent, reqs):
    with pytest.raises(ValueError):
        build_request(intent, reqs)


def test_build_request_accepts_the_limits():
    req = build_request("x" * 4000, _reqs(200, "y" * 4000))
    assert len(req.requirements) == 200


def test_request_sha_is_stable_across_key_order():
    first = build_request("i", [{"id": "A", "text": "t"}],
                          {"project": "p", "audience": "a", "existing_app": False})
    second = build_request("i", [{"text": "t", "id": "A"}],
                           {"existing_app": False, "audience": "a", "project": "p"})
    assert request_sha(first) == request_sha(second)
    assert len(request_sha(first)) == 64
    assert request_sha(first) == request_sha(first.model_dump(mode="json"))


def test_request_sha_changes_with_content():
    other = build_request("other intent", [{"id": "AC1", "text": "t"}])
    assert request_sha(sample_request()) != request_sha(other)


@pytest.mark.parametrize("verdict, findings", [
    ("ok", []),
    ("ok", [finding("missing", "minor")]),
    ("questions", [finding("unclear", "major")]),
    ("blocked", [finding("wrong", "blocker"), finding("unclear", "major")]),
])
def test_result_parses_contract_v1(verdict, findings):
    result = CheckResult.model_validate({**body(verdict, findings), "future_field": 1})
    assert result.verdict == verdict
    assert result.contract == 1
    assert len(result.findings) == len(findings)


@pytest.mark.parametrize("payload", [
    {**body("ok"), "contract": 2},
    {**body("maybe")},
    {**body("ok", [finding("nonsense", "minor")])},
    {**body("ok", [finding("missing", "critical")])},
    {**body("ok", [finding("wrong", "blocker")])},
    {**body("questions", [])},
    {**body("blocked", [finding("unclear", "major")])},
    {**body("ok", [finding("wrong", "minor")])},
    {k: v for k, v in body("ok").items() if k != "contract"},
])
def test_result_rejects_non_contract_payloads(payload):
    with pytest.raises(ValueError):
        CheckResult.model_validate(payload)


def test_fake_checker_replays_outcomes_and_records_requests():
    ok = CheckResult.model_validate(body("ok"))
    down = CheckUnavailable("timeout")
    fake = FakeSpecChecker(down, ok)
    assert fake.check(sample_request()) == down
    assert fake.check(sample_request()) == ok
    assert fake.check(sample_request()) == ok
    assert len(fake.requests) == 3
