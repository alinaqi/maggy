"""Where `maggy spec check` gets a spec: a markdown file or an AWG work item.

Criteria are list lines `- [AC1] text` or `1. [AC1] text`; the intent is the first heading plus
the first plain paragraph. An AWG item gives title + description and its criteria strings
(`[AC1] text`, or numbered AC<n> when they carry no id). `awg show` runs as argv only.
"""

from __future__ import annotations

import itertools
import json
import re
from pathlib import Path

from maggy.harness.cli.env import ToolEnv

_ID = r"\[([A-Za-z0-9][\w.-]*)\]\s+(\S.*?)\s*$"
_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+" + _ID)
_BARE = re.compile(r"^\s*" + _ID)
_LIST = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")
_AWG_REF = re.compile(r"^[A-Za-z][\w]*-\d+$")
Spec = tuple[str, list[dict]]


class SpecSourceError(Exception):
    """The spec could not be read (a usage problem, exit 4)."""


def parse_criteria(lines: list[str]) -> list[dict]:
    """`{id, text}` for every list line that starts with a bracketed id (not a checkbox)."""
    found = (_ITEM.match(line) for line in lines)
    return [{"id": m.group(1), "text": m.group(2)} for m in found
            if m and m.group(1).lower() != "x"]


def markdown_spec(text: str) -> Spec:
    lines = text.splitlines()
    heading = next((line.lstrip("#").strip() for line in lines if line.startswith("#")), "")
    intent = "\n\n".join(part for part in (heading, _first_paragraph(lines)) if part)
    return intent, parse_criteria(lines)


def _first_paragraph(lines: list[str]) -> str:
    plain = [bool(line.strip()) and not _LIST.match(line) and not line.lstrip().startswith("#")
             for line in lines]
    start = next((i for i, flag in enumerate(plain) if flag), len(lines))
    end = next((i for i in range(start, len(lines)) if not plain[i]), len(lines))
    return " ".join(line.strip() for line in lines[start:end])


def awg_spec(shown: dict) -> Spec:
    """Intent and criteria from `awg show --json` (work fields, else the context bundle)."""
    work, context = shown.get("work") or {}, shown.get("context") or {}
    title = str(work.get("title") or context.get("goal") or "").strip()
    body = str(work.get("description") or context.get("description") or "").strip()
    raw = work.get("acceptance_criteria") or context.get("acceptance_criteria") or []
    return "\n\n".join(p for p in (title, body) if p), _criteria([str(c) for c in raw])


def _criteria(raw: list[str]) -> list[dict]:
    """Explicit `[id]` criteria keep their id; the rest get the next unused AC<n>."""
    matches = [_BARE.match(text) for text in raw]
    taken = {m.group(1) for m in matches if m}
    spare = (f"AC{n}" for n in itertools.count(1) if f"AC{n}" not in taken)
    return [{"id": m.group(1), "text": m.group(2)} if m
            else {"id": next(spare), "text": text.strip()} for m, text in zip(matches, raw)]


def fetch_awg(tools: ToolEnv, ref: str) -> dict:
    argv = [tools.which("awg") or "awg", "show", "--json", "--", ref]
    done = tools.run(argv)
    try:
        shown = json.loads(done.stdout) if done.returncode == 0 else None
    except ValueError:
        shown = None
    if not isinstance(shown, dict):
        raise SpecSourceError(f"awg show {ref} failed (exit {done.returncode})")
    return shown


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise SpecSourceError(f"cannot read spec file {path} (unreadable or not UTF-8)") from None


def load_spec(target: str, tools: ToolEnv) -> Spec:
    """A file path wins; else an AWG ref; else a usage error."""
    path = Path(target)
    if path.is_file():
        return markdown_spec(_read(path))
    if _AWG_REF.match(target):
        return awg_spec(fetch_awg(tools, target))
    raise SpecSourceError(f"no such spec file or AWG ref: {target}")
