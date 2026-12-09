"""Opt-in live check against the hosted ideavalidator (plan B8).

Skipped unless MAGGY_LIVE_SPECCHECK=1 and PALGU_API_KEY are set: it sends a tiny, made-up spec
to the hosted service and spends Palgu credit. Never runs in the normal suite or CI.
"""

from __future__ import annotations

import os

import pytest

from maggy.harness.schema_sections import SpecCheck
from maggy.speccheck import CheckResult, IdeaValidatorClient, build_request

LIVE = os.environ.get("MAGGY_LIVE_SPECCHECK") == "1"
KEY = (os.environ.get("PALGU_API_KEY") or "").strip()
pytestmark = pytest.mark.skipif(not (LIVE and KEY),
                                reason="live spec check: set MAGGY_LIVE_SPECCHECK=1 and PALGU_API_KEY")


def test_hosted_service_answers_contract_v1() -> None:
    request = build_request(
        "A coupon code gives 10% off orders over 100 EUR in a small web shop.",
        [{"id": "AC1", "text": "Orders over 100 EUR get 10% off with a valid coupon code"}],
        {"project": "maggy-live-test", "audience": None, "existing_app": True})
    outcome = IdeaValidatorClient(SpecCheck().url, KEY).check(request)
    assert isinstance(outcome, CheckResult), f"unavailable: {outcome}"
    assert outcome.contract == 1 and outcome.verdict in {"ok", "questions", "blocked"}
    assert KEY not in outcome.model_dump_json()
