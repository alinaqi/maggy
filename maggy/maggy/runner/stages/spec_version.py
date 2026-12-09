"""Which spec a stage works from (RFC §2.4): the `spec-approved` DECISION records the
approved criteria's fingerprint; the item's current criteria must still match it.

AWG bumps the WORK version on every claim and state change, so the approved `spec_version`
alone cannot be compared with the claim's version; the criteria fingerprint can.
"""

from __future__ import annotations

import hashlib
import json
import re

from pydantic import ValidationError

from maggy.runner.stages.models import SpecDraft
from maggy.speccheck.models import MAX_REQS, MAX_TEXT, Requirement

SPEC_APPROVED = "spec-approved"
CRITERION_ID = re.compile(r"^\[([^\]]{1,20})\]\s*(.*)$", re.DOTALL)


def criteria_sha(criteria: list[str]) -> str:
    return hashlib.sha256(json.dumps(list(criteria)).encode()).hexdigest()


def latest(decisions: list[dict], key: str) -> dict | None:
    found = [d for d in decisions if d.get("key") == key]
    return found[-1] if found else None


def spec_is_current(approval: dict | None, criteria: list[str]) -> bool:
    data = (approval or {}).get("data") or {}
    return bool(criteria) and data.get("criteria_sha") == criteria_sha(criteria)


def criterion_pairs(criteria: list[str]) -> list[dict[str, str]]:
    """`{id, text}` for every `[AC1] text` line, in order, duplicates kept."""
    matches = [CRITERION_ID.match(line.strip()) for line in criteria]
    return [{"id": m.group(1), "text": m.group(2)} for m in matches if m]


def duplicate_ids(pairs: list[dict[str, str]]) -> list[str]:
    """Ids used by more than one criterion, first-seen order."""
    ids = [pair["id"] for pair in pairs]
    return sorted({i for i in ids if ids.count(i) > 1}, key=ids.index)


def criterion_ids(criteria: list[str]) -> dict[str, str]:
    """criterion id -> text, from `[AC1] text` lines (a duplicate id keeps the last text)."""
    return {pair["id"]: pair["text"] for pair in criterion_pairs(criteria)}


def criterion_lines(draft: SpecDraft) -> list[str]:
    """The `[AC1] text` lines stored on the item for a drafted spec."""
    return [f"[{c.id}] {c.text}" for c in draft.acceptance_criteria]


def sendable_pairs(criteria: list[str]) -> list[dict[str, str]]:
    """Every stored line as `{id, text}`; ValueError if one is not `[id] text`, ids repeat or
    the request limits are broken, so a spec check never covers fewer criteria than were
    approved and a draft the service would refuse is never treated as an outage."""
    lines = [line.strip() for line in criteria if line.strip()]
    pairs = criterion_pairs(lines)
    if len(pairs) != len(lines):
        raise ValueError("a criterion line is not a stored criterion ([id] text)")
    repeated = duplicate_ids(pairs)
    if repeated:
        raise ValueError(f"duplicate criterion ids: {', '.join(repeated)}")
    if len(pairs) > MAX_REQS:
        raise ValueError(f"{len(pairs)} criteria; the check takes at most {MAX_REQS}")
    for pair in pairs:
        _within_limits(pair)
    return pairs


def _within_limits(pair: dict[str, str]) -> None:
    """The request model's own limits (non-blank text of at most MAX_TEXT chars)."""
    try:
        Requirement(**pair)
    except ValidationError:
        raise ValueError(f"criterion {pair['id']} breaks the check's limits "
                         f"(non-blank text, at most {MAX_TEXT} chars)") from None
