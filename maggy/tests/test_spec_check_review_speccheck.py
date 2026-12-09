"""Review fixes in maggy.speccheck: client redaction, keys, spec source, CLI imports."""

from __future__ import annotations

import importlib
import json
from pathlib import Path

import pytest
import typer
from typer.core import TyperCommand
from speccheck_helpers import KEY, URL, body, responder, sample_request

from maggy.harness.cli.env import ToolEnv
from maggy.speccheck import CheckResult, CheckUnavailable, IdeaValidatorClient
from maggy.speccheck import PalguKeyError, load_palgu_key, palgu_token_path
from maggy.speccheck.spec_source import SpecSourceError, awg_spec, load_spec


def _check(transport):
    return IdeaValidatorClient(URL, KEY, transport=transport).check(sample_request())


def test_escaped_key_in_a_json_string_is_redacted_after_decoding() -> None:
    escaped = "".join(f"\\u{ord(c):04x}" for c in KEY)
    raw = ('{"verdict":"ok","findings":[],"summary":"echo ' + escaped
           + '","model":"m","duration_ms":1,"contract":1}')
    result = _check(responder(200, raw))
    assert isinstance(result, CheckResult)
    assert KEY not in result.model_dump_json() and "<redacted>" in result.summary


def test_deeply_nested_402_body_is_unavailable_not_a_crash() -> None:
    nested = "[" * 100_000 + "]" * 100_000
    result = _check(responder(402, nested))
    assert isinstance(result, CheckUnavailable) and result.reason.startswith("402")


def test_key_crossing_the_300_char_boundary_is_fully_redacted() -> None:
    message = "x" * 290 + KEY + " tail"
    result = _check(responder(402, {"error": message}))
    assert isinstance(result, CheckUnavailable)
    assert KEY[:6] not in result.reason and "pk_live" not in result.reason


@pytest.mark.parametrize("raw", [b"\xff\xfe\x00bad", None])
def test_unreadable_token_file_is_a_sanitized_key_error(tmp_path, raw) -> None:
    path = palgu_token_path(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_bytes(raw or b"secret")
    path.chmod(0o200 if raw is None else 0o600)
    with pytest.raises(PalguKeyError) as caught:
        load_palgu_key({}, tmp_path)
    assert caught.value.__suppress_context__ and caught.value.__cause__ is None
    assert "secret" not in str(caught.value) and str(path) in str(caught.value)


def test_fallback_ids_do_not_collide_with_explicit_ids() -> None:
    raw = {"work": {"acceptance_criteria": ["No id here", "[AC1] Valid code applies"]}}
    _, criteria = awg_spec(raw)
    ids = [c["id"] for c in criteria]
    assert ids[1] == "AC1" and len(set(ids)) == 2


@pytest.mark.parametrize("content, mode", [(b"\xff\xfe# bad", 0o644), (b"# ok\n", 0o000)])
def test_unreadable_spec_file_is_a_spec_source_error(tmp_path, content, mode) -> None:
    spec = tmp_path / "spec.md"
    spec.write_bytes(content)
    spec.chmod(mode)
    try:
        with pytest.raises(SpecSourceError):
            load_spec(str(spec), ToolEnv(home=tmp_path))
    finally:
        spec.chmod(0o644)


def test_cli_does_not_import_typer_private_click() -> None:
    source = Path(importlib.import_module("maggy.speccheck.cli").__file__).read_text()
    assert "typer._click" not in source


def test_cli_usage_error_is_the_one_typer_raises() -> None:
    cli = importlib.import_module("maggy.speccheck.cli")
    parse = TyperCommand("x", params=[])
    with pytest.raises(cli.UsageError):
        cli._UsageExit4("x").parse_args(typer.Context(parse), ["--nope"])
