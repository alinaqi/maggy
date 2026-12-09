"""The Palgu key: PALGU_API_KEY, else ~/.maggy/tokens/palgu.token (owner-only, like AWG tokens).

The key is returned to the caller only; it is never logged and never part of an error message.
"""

from __future__ import annotations

import stat
from collections.abc import Mapping
from pathlib import Path

from maggy.harness.cli.awg_tokens import token_path
from maggy.harness.cli.env import ToolEnv

ENV_VAR = "PALGU_API_KEY"


class PalguKeyError(Exception):
    """The key source exists but must not be used (message names the path, never the key)."""


def palgu_token_path(home: Path) -> Path:
    return token_path(ToolEnv(home=home), "palgu")


def load_palgu_key(environ: Mapping[str, str], home: Path) -> str | None:
    """The key, or None when neither source has one; PalguKeyError for a loose token file."""
    from_env = (environ.get(ENV_VAR) or "").strip()
    if from_env:
        return from_env
    path = palgu_token_path(home)
    if not path.is_file():
        return None
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise PalguKeyError(f"token file {path} must be mode 0600 (chmod 600 it)")
    try:
        return path.read_text(encoding="utf-8").strip() or None
    except (OSError, UnicodeDecodeError):
        raise PalguKeyError(f"token file {path} cannot be read (check owner, mode 0600 and "
                            "UTF-8 text)") from None
