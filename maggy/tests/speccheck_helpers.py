"""Shared fixtures for the spec-check tests: a valid request and contract-v1 bodies."""

from __future__ import annotations

import json

import httpx

from maggy.speccheck import build_request

KEY = "pk_live_SECRET_do_not_leak_123"
URL = "https://ideavalidator-web.onrender.com"


def sample_request():
    return build_request(
        "Freelancers invoice clients and get paid by card.",
        [{"id": "AC1", "text": "Store the card number for repeat payments."}],
        {"project": "invoicer", "audience": "designers", "existing_app": True},
    )


def finding(kind: str, severity: str) -> dict:
    return {"req_id": "AC1", "kind": kind, "severity": severity, "message": f"{kind} issue",
            "question": "Which card data?", "evidence": [{"url": "https://x.test", "quote": "q"}]}


def body(verdict: str, findings: list | None = None) -> dict:
    return {"verdict": verdict, "findings": findings or [], "summary": "s",
            "model": "m-1", "duration_ms": 1200, "contract": 1}


def responder(status: int, payload, calls: list | None = None):
    """A MockTransport answering every request with (status, payload)."""
    def handle(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(request)
        if isinstance(payload, (bytes, str)):
            return httpx.Response(status, content=payload)
        return httpx.Response(status, content=json.dumps(payload).encode())
    return httpx.MockTransport(handle)


def raiser(exc: Exception):
    """A MockTransport whose every request fails with `exc`."""
    def handle(request: httpx.Request) -> httpx.Response:
        raise exc
    return httpx.MockTransport(handle)


def redirector(calls: list):
    """A MockTransport answering 302 to an attacker host, recording each request."""
    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(302, headers={"location": "https://evil.test/steal"})
    return httpx.MockTransport(handle)
