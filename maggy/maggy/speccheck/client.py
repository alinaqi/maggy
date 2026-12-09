"""IdeaValidatorClient: one POST per check, every failure -> CheckUnavailable(reason).

Redirects are not followed (the Bearer is never re-sent), bodies are capped, and the key is
kept out of repr, reasons, logs and parsed results (any echo of it in a body is redacted).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable

import httpx
from pydantic import ValidationError

from maggy.speccheck.endpoint import Endpoint, check_url
from maggy.speccheck.models import CheckRequest, CheckResult, CheckUnavailable

log = logging.getLogger(__name__)
TIMEOUT_S = 50.0
MAX_BODY = 1_000_000
_STATUS = {401: "401 key missing or rejected", 422: "422 request rejected as invalid",
           503: "503 check timed out or failed"}
Outcome = CheckResult | CheckUnavailable


class _TooLarge(Exception):
    pass


class IdeaValidatorClient:
    def __init__(self, url: Endpoint | str, key: str,
                 transport: httpx.BaseTransport | None = None) -> None:
        self._url = check_url(url)
        self._key = key
        self._transport = transport

    def __repr__(self) -> str:
        return f"IdeaValidatorClient(url={self._url!r}, key=<redacted>)"

    def check(self, request: CheckRequest) -> Outcome:
        outcome = self._outcome(request)
        if isinstance(outcome, CheckUnavailable):
            log.info("spec check unavailable: %s", outcome.reason)
        else:
            log.info("spec check %s: %d findings", outcome.verdict, len(outcome.findings))
        return outcome

    def _outcome(self, request: CheckRequest) -> Outcome:
        try:
            status, raw = self._post(request)
        except httpx.TimeoutException:
            return CheckUnavailable(f"timeout after {TIMEOUT_S:.0f} s")
        except httpx.HTTPError as exc:
            return CheckUnavailable(f"transport error ({type(exc).__name__})")
        except _TooLarge:
            return CheckUnavailable(f"response too large (> {MAX_BODY} bytes)")
        return self._interpret(status, raw)

    def _post(self, request: CheckRequest) -> tuple[int, bytes]:
        headers = {"authorization": f"Bearer {self._key}", "content-type": "application/json"}
        with httpx.Client(transport=self._transport, timeout=TIMEOUT_S,
                          follow_redirects=False) as http:
            with http.stream("POST", self._url, headers=headers,
                             content=request.model_dump_json()) as response:
                return response.status_code, _read_capped(response)

    def _interpret(self, status: int, raw: bytes) -> Outcome:
        if status == 200:
            return _parse(raw, self._redact)
        if 300 <= status < 400:
            return CheckUnavailable(f"redirect ({status}) refused")
        if status == 402:
            return CheckUnavailable(f"402 {_message(raw, self._redact)}")
        return CheckUnavailable(_STATUS.get(status, f"HTTP {status}"))

    def _redact(self, text: str) -> str:
        return text.replace(self._key, "<redacted>") if self._key else text


def _read_capped(response: httpx.Response) -> bytes:
    chunks, size = [], 0
    for chunk in response.iter_bytes():
        size += len(chunk)
        if size > MAX_BODY:
            raise _TooLarge
        chunks.append(chunk)
    return b"".join(chunks)


def _redact_values(value: object, redact: Callable[[str], str]) -> object:
    """Every string (keys and values) of decoded JSON passed through `redact`."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        return [_redact_values(item, redact) for item in value]
    if isinstance(value, dict):
        return {redact(str(k)): _redact_values(v, redact) for k, v in value.items()}
    return value


def _parse(raw: bytes, redact: Callable[[str], str]) -> Outcome:
    """Decode first, redact the decoded strings (escapes cannot hide the key), then validate."""
    try:
        return CheckResult.model_validate(_redact_values(json.loads(raw), redact))
    except ValidationError as exc:
        return CheckUnavailable(f"malformed response ({exc.error_count()} contract errors)")
    except (ValueError, RecursionError):
        return CheckUnavailable("malformed response (not JSON)")


def _message(raw: bytes, redact: Callable[[str], str]) -> str:
    """Palgu's 402 message: the JSON `error`/`message` field, else the text; redacted whole,
    then normalized and shortened."""
    text = raw.decode("utf-8", errors="replace")
    try:
        data = json.loads(raw)
        text = str(data.get("error") or data.get("message") or text)
    except (ValueError, AttributeError, RecursionError):
        pass
    return " ".join(redact(text).split())[:300] or "payment required"
