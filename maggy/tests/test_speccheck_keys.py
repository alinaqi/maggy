"""Palgu key loading: env first, then the 0600 token file; looser modes are refused."""

from __future__ import annotations

import logging

import pytest
from speccheck_helpers import KEY

from maggy.speccheck import PalguKeyError, load_palgu_key, palgu_token_path


def _write(home, mode: int, text: str = KEY + "\n"):
    path = palgu_token_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(mode)
    return path


def test_token_path_is_under_maggy_tokens(tmp_path):
    assert palgu_token_path(tmp_path) == tmp_path / ".maggy" / "tokens" / "palgu.token"


def test_env_key_wins(tmp_path):
    _write(tmp_path, 0o600, "file-key")
    assert load_palgu_key({"PALGU_API_KEY": " env-key "}, tmp_path) == "env-key"


def test_token_file_with_0600_is_read(tmp_path):
    _write(tmp_path, 0o600)
    assert load_palgu_key({}, tmp_path) == KEY


def test_missing_or_empty_key_is_none(tmp_path):
    assert load_palgu_key({}, tmp_path) is None
    _write(tmp_path, 0o600, "  \n")
    assert load_palgu_key({"PALGU_API_KEY": ""}, tmp_path) is None


@pytest.mark.parametrize("mode", [0o644, 0o640, 0o604, 0o660])
def test_looser_token_file_is_refused_without_leaking(tmp_path, caplog, mode):
    caplog.set_level(logging.DEBUG)
    path = _write(tmp_path, mode)
    with pytest.raises(PalguKeyError) as err:
        load_palgu_key({}, tmp_path)
    assert "0600" in str(err.value) and str(path) in str(err.value)
    assert KEY not in str(err.value) and KEY not in repr(err.value)
    assert KEY not in caplog.text
