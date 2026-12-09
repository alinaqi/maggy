"""The ideavalidator requirements-check endpoint as an httpx.MockTransport (no network)."""

from __future__ import annotations

import json

import httpx

from maggy.speccheck.client import IdeaValidatorClient

KEY = "pk-test-SECRET-123"
QUESTION = {"req_id": "AC1", "kind": "unclear", "severity": "major", "message": "AC1 is vague",
            "question": "Which coupon codes?", "suggested_text": "Codes are 8 chars", "evidence": []}
BLOCKER = {"req_id": "AC2", "kind": "contradiction", "severity": "blocker",
           "message": "AC2 contradicts AC1", "suggested_text": "Drop the stacking rule",
           "evidence": [{"url": "https://example.com/doc", "quote": "no stacking"}]}
FINDINGS = {"ok": [], "questions": [QUESTION], "blocked": [BLOCKER, QUESTION]}
SPEC = """# Coupon codes

Shoppers can apply one coupon code at checkout.

## Acceptance criteria
- [AC1] A valid code reduces the total
1. [AC2] Codes can be stacked
- not a criterion
"""


def body(verdict: str) -> dict:
    return {"verdict": verdict, "findings": FINDINGS[verdict], "summary": f"{verdict} summary",
            "model": "fake-model", "duration_ms": 12, "contract": 1}


class Service:
    """The requirements-check endpoint as a MockTransport; records each request."""

    def __init__(self, verdict: str = "ok", status: int = 200) -> None:
        self.verdict, self.status = verdict, status
        self.requests: list[httpx.Request] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        payload = body(self.verdict) if self.status == 200 else {"error": "nope"}
        return httpx.Response(self.status, json=payload)

    def client(self, url: str, key: str) -> IdeaValidatorClient:
        return IdeaValidatorClient(url, key, transport=httpx.MockTransport(self.handle))

    def sent(self, index: int = 0) -> dict:
        return json.loads(self.requests[index].content)
