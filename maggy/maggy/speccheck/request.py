"""Build a contract-v1 request and its canonical sha (evidence binding for the spec stage)."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence

from maggy.speccheck.models import CheckRequest


def build_request(intent: str, requirements: Sequence[Mapping],
                  context: Mapping | None = None) -> CheckRequest:
    """A validated request; raises ValueError when it breaks the service's limits."""
    return CheckRequest.model_validate(
        {"intent": intent, "requirements": [dict(req) for req in requirements],
         "context": dict(context or {}), "depth": "quick"})


def canonical_json(request: CheckRequest | Mapping) -> str:
    data = request.model_dump(mode="json") if isinstance(request, CheckRequest) else request
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def request_sha(request: CheckRequest | Mapping) -> str:
    """sha256 of the sorted-key compact JSON of the full request."""
    return hashlib.sha256(canonical_json(request).encode("utf-8")).hexdigest()


def response_sha(response: Mapping) -> str:
    """sha256 of the sorted-key compact JSON of a response (one answer, one annotation key)."""
    return hashlib.sha256(canonical_json(response).encode("utf-8")).hexdigest()
