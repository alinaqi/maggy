"""IdeaValidatorClient over httpx.MockTransport: verdicts, every failure -> unavailable."""

from __future__ import annotations

import json
import logging

import httpx
import pytest
from speccheck_helpers import (
    KEY, URL, body, finding, raiser, redirector, responder, sample_request,
)

from maggy.speccheck import CheckResult, CheckUnavailable, Endpoint, IdeaValidatorClient


def _check(transport, url=URL):
    return IdeaValidatorClient(url, KEY, transport=transport).check(sample_request())


@pytest.mark.parametrize("verdict, findings", [
    ("ok", [finding("missing", "minor")]),
    ("questions", [finding("untestable", "major")]),
    ("blocked", [finding("contradiction", "blocker")]),
])
def test_check_parses_verdicts_and_sends_contract_request(verdict, findings):
    calls: list = []
    result = _check(responder(200, body(verdict, findings), calls))
    assert isinstance(result, CheckResult) and result.verdict == verdict
    sent = calls[0]
    assert sent.url == f"{URL}/api/v1/requirements/check"
    assert sent.headers["authorization"] == f"Bearer {KEY}"
    assert json.loads(sent.content)["depth"] == "quick"


@pytest.mark.parametrize("status, payload, needle", [
    (401, {"error": "bad key"}, "401"),
    (402, {"error": "Palgu: out of credits, top up at palgu.ai"}, "out of credits"),
    (422, {"error": "invalid"}, "422"),
    (503, {"error": "timeout"}, "503"),
    (500, "boom", "500"),
    (200, b"not json", "malformed"),
    (200, {**body("ok"), "contract": 2}, "malformed"),
    (200, {"verdict": "ok"}, "malformed"),
    (200, b'{"verdict":"ok","findings":[', "malformed"),
])
def test_errors_map_to_unavailable_never_ok(status, payload, needle):
    result = _check(responder(status, payload))
    assert isinstance(result, CheckUnavailable)
    assert needle in result.reason


@pytest.mark.parametrize("exc, needle", [
    (httpx.ReadTimeout("slow"), "timeout"),
    (httpx.ConnectError("refused"), "transport"),
])
def test_timeout_and_transport_errors_are_unavailable(exc, needle):
    result = _check(raiser(exc))
    assert isinstance(result, CheckUnavailable) and needle in result.reason


def test_redirect_is_unavailable_with_exactly_one_request():
    calls: list = []
    result = _check(redirector(calls))
    assert isinstance(result, CheckUnavailable) and "redirect" in result.reason
    assert len(calls) == 1


def test_oversized_response_is_unavailable():
    huge = json.dumps({**body("ok"), "summary": "x" * 2_000_000}).encode()
    result = _check(responder(200, huge))
    assert isinstance(result, CheckUnavailable) and "too large" in result.reason


@pytest.mark.parametrize("url", [
    "http://ideavalidator-web.onrender.com", "ftp://x.test", "not a url", "https://",
])
def test_non_https_urls_are_refused(url):
    with pytest.raises(ValueError):
        IdeaValidatorClient(url, KEY)


def test_http_allowed_only_for_localhost_with_explicit_flag():
    with pytest.raises(ValueError):
        IdeaValidatorClient("http://127.0.0.1:8000", KEY)
    with pytest.raises(ValueError):
        IdeaValidatorClient(Endpoint("http://evil.test", allow_local_http=True), KEY)
    local = Endpoint("http://127.0.0.1:8000", allow_local_http=True)
    result = IdeaValidatorClient(local, KEY, transport=responder(200, body("ok"))).check(
        sample_request())
    assert isinstance(result, CheckResult)


def test_key_never_in_repr_reason_or_logs(caplog):
    caplog.set_level(logging.DEBUG)
    client = IdeaValidatorClient(URL, KEY, transport=responder(402, {"error": f"bad {KEY}"}))
    result = client.check(sample_request())
    assert KEY not in repr(client) and KEY not in str(client)
    assert KEY not in result.reason and KEY not in repr(result)
    assert KEY not in caplog.text
    _check(raiser(httpx.ConnectError(f"refused {KEY}")))
    assert KEY not in caplog.text
