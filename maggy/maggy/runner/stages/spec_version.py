"""Which spec a stage works from (RFC §2.4): the `spec-approved` DECISION records the
approved criteria's fingerprint; the item's current criteria must still match it.

AWG bumps the WORK version on every claim and state change, so the approved `spec_version`
alone cannot be compared with the claim's version; the criteria fingerprint can.
"""

from __future__ import annotations

import hashlib
import json
import re

from maggy.runner.stages.models import SpecDraft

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
    """Every stored line as `{id, text}`; ValueError if one is not `[id] text` or ids repeat,
    so a spec check never covers fewer criteria than were approved."""
    lines = [line.strip() for line in criteria if line.strip()]
    pairs = criterion_pairs(lines)
    if len(pairs) != len(lines):
        raise ValueError("a criterion line is not a stored criterion ([id] text)")
    repeated = duplicate_ids(pairs)
    if repeated:
        raise ValueError(f"duplicate criterion ids: {', '.join(repeated)}")
    return pairs
