"""The runner's spec checker, built from the profile's spec_check section and the Palgu key.

provider none -> no checker (the check is off). Enabled without a usable key -> a checker that
always answers CheckUnavailable, so a check that cannot run is never read as `ok`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from maggy.harness.schema_sections import SpecCheck
from maggy.speccheck.client import IdeaValidatorClient
from maggy.speccheck.fake import Outcome, SpecChecker
from maggy.speccheck.keys import PalguKeyError, load_palgu_key
from maggy.speccheck.models import CheckRequest, CheckUnavailable

NO_KEY = "no Palgu key (set PALGU_API_KEY or store it with `maggy spec login`)"


@dataclass(frozen=True)
class UnavailableChecker:
    reason: str

    def check(self, request: CheckRequest) -> Outcome:
        return CheckUnavailable(self.reason)


def spec_checker_for(section: SpecCheck, environ: Mapping[str, str],
                     home: Path) -> SpecChecker | None:
    if section.provider != "ideavalidator":
        return None
    try:
        key = load_palgu_key(environ, home)
    except PalguKeyError as exc:
        return UnavailableChecker(str(exc))
    return IdeaValidatorClient(section.url, key) if key else UnavailableChecker(NO_KEY)
