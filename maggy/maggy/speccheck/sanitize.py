"""Turning a response body into a result: decode, redact the key from every decoded string,
reject text that is not valid Unicode, then validate against contract v1."""

from __future__ import annotations

import json
from collections.abc import Callable

from pydantic import ValidationError

from maggy.speccheck.models import CheckResult, CheckUnavailable

Outcome = CheckResult | CheckUnavailable


def _encodable(data: object) -> None:
    """UnicodeEncodeError (a ValueError) for lone surrogates, which UTF-8 cannot carry."""
    json.dumps(data, ensure_ascii=False).encode("utf-8")


def redact_values(value: object, redact: Callable[[str], str]) -> object:
    """Every string (keys and values) of decoded JSON passed through `redact`."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        return [redact_values(item, redact) for item in value]
    if isinstance(value, dict):
        return {redact(str(k)): redact_values(v, redact) for k, v in value.items()}
    return value


def parse(raw: bytes, redact: Callable[[str], str]) -> Outcome:
    """Decode first, redact the decoded strings (escapes cannot hide the key), then validate."""
    try:
        data = redact_values(json.loads(raw), redact)
        _encodable(data)  # a lone surrogate survives json.loads but not serialization
        return CheckResult.model_validate(data)
    except ValidationError as exc:
        return CheckUnavailable(f"malformed response ({exc.error_count()} contract errors)")
    except (ValueError, RecursionError):  # UnicodeEncodeError is a ValueError
        return CheckUnavailable("malformed response (not JSON)")


def message(raw: bytes, redact: Callable[[str], str]) -> str:
    """Palgu's 402 message: the JSON `error`/`message` field, else the text; redacted whole,
    invalid Unicode replaced (the reason reaches awg argv), then normalized and shortened."""
    text = raw.decode("utf-8", errors="replace")
    try:
        data = json.loads(raw)
        text = str(data.get("error") or data.get("message") or text)
    except (ValueError, AttributeError, RecursionError):
        pass
    clean = redact(text).encode("utf-8", errors="replace").decode("utf-8")  # no lone surrogates
    return " ".join(clean.split())[:300] or "payment required"
