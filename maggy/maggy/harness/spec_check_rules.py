"""Loader rules for the spec_check section (plan B2 and its mode edge cases).

Only the personal profile may enable the check or point it at another host; a repo may
lock it off, which overrides a personal `required` (the check is then off, with a note).
"""

from __future__ import annotations

from maggy.harness.errors import HarnessConfigError
from maggy.harness.layering import is_locked
from maggy.harness.schema import HarnessProfile
from maggy.harness.schema_sections import SPEC_CHECK_URL

_REPO_ALLOWED = {"provider": "none", "url": SPEC_CHECK_URL}
LOCKED_OFF = "locked off by the repo profile (spec_check.provider: none)"


def repo_spec_check_problems(raw: dict) -> list[str]:
    """A repo may set provider only to none and url only to the default."""
    section = raw.get("spec_check")
    if not isinstance(section, dict):
        return []
    return [f"spec_check.{key}: only allowed in the personal profile"
            for key, allowed in _REPO_ALLOWED.items()
            if key in section and section[key] != allowed]


def spec_check_notes(profile: HarnessProfile, locked: list[str],
                     provenance: dict[str, str]) -> dict[str, str]:
    """{'spec_check': reason} when a repo lock turns the check off; required+none fails."""
    section = profile.spec_check
    if section.provider != "none":
        return {}
    if is_locked("spec_check.provider", locked):
        return {"spec_check": LOCKED_OFF}
    if section.mode == "required":
        source = provenance.get("spec_check.mode", "default")
        raise HarnessConfigError("<merged profile>", [
            "spec_check.mode: required needs spec_check.provider: ideavalidator "
            f"(mode set in the {source} profile)"])
    return {}
