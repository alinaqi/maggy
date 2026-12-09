"""The hermetic env hides PALGU_API_KEY, except for the explicitly opted-in live test."""

from __future__ import annotations

import os
import shutil

import pytest

import conftest


@pytest.mark.parametrize("live, kept", [(None, False), ("0", False), ("1", True)])
def test_palgu_key_survives_isolation_only_for_the_live_run(monkeypatch, live, kept) -> None:
    monkeypatch.setenv("PALGU_API_KEY", "pk_test_value")
    monkeypatch.setenv("HOME", "/nonexistent")
    monkeypatch.setenv("PATH", "/usr/bin")
    if live is None:
        monkeypatch.delenv("MAGGY_LIVE_SPECCHECK", raising=False)
    else:
        monkeypatch.setenv("MAGGY_LIVE_SPECCHECK", live)
    home = conftest._isolate_environment()
    try:
        assert (os.environ.get("PALGU_API_KEY") == "pk_test_value") is kept
    finally:
        shutil.rmtree(home, ignore_errors=True)
