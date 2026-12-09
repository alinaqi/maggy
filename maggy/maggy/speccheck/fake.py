"""A scripted spec checker for tests: replays outcomes, records every request."""

from __future__ import annotations

from typing import Protocol

from maggy.speccheck.models import CheckRequest, CheckResult, CheckUnavailable

Outcome = CheckResult | CheckUnavailable


class SpecChecker(Protocol):
    def check(self, request: CheckRequest) -> Outcome: ...


class FakeSpecChecker:
    """Returns the outcomes in order; the last one repeats once the script runs out."""

    def __init__(self, *outcomes: Outcome) -> None:
        self.outcomes = list(outcomes) or [CheckUnavailable("fake: no outcome scripted")]
        self.requests: list[CheckRequest] = []

    def check(self, request: CheckRequest) -> Outcome:
        self.requests.append(request)
        index = min(len(self.requests), len(self.outcomes)) - 1
        return self.outcomes[index]
