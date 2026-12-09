"""URL trust for the requirements check: https only; http only for localhost when asked."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit

CHECK_PATH = "/api/v1/requirements/check"
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


@dataclass(frozen=True)
class Endpoint:
    """`allow_local_http` is the explicit opt-in tests use for a local fake server."""

    url: str
    allow_local_http: bool = False


def check_url(endpoint: Endpoint | str) -> str:
    """The full check URL; ValueError for anything but https (or flagged local http)."""
    target = endpoint if isinstance(endpoint, Endpoint) else Endpoint(endpoint)
    parts = urlsplit(target.url.strip())
    local_http = (target.allow_local_http and parts.scheme == "http"
                  and parts.hostname in _LOCAL_HOSTS)
    if not parts.hostname or (parts.scheme != "https" and not local_http):
        raise ValueError(f"spec check URL must be https: {target.url!r}")
    return f"{parts.scheme}://{parts.netloc}{parts.path.rstrip('/')}{CHECK_PATH}"
