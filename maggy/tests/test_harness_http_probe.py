"""ToolEnv.http_probe against a local fake server: 2xx ok, redirects not followed, errors named."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from maggy.harness.cli.env import http_probe


class _Handler(BaseHTTPRequestHandler):
    def do_HEAD(self) -> None:  # noqa: N802 (http.server API)
        status = {"/health": 200, "/moved": 302}.get(self.path, 503)
        self.send_response(status)
        if status == 302:
            self.send_header("Location", "/health")
        self.end_headers()

    def log_message(self, *args: object) -> None:
        return None


@pytest.fixture
def base() -> Iterator[str]:
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def test_healthy_endpoint_is_none(base: str) -> None:
    assert http_probe(f"{base}/health") is None


def test_redirect_is_not_followed(base: str) -> None:
    assert http_probe(f"{base}/moved") == "HTTP 302"


def test_server_error_and_closed_port_are_named(base: str) -> None:
    assert http_probe(f"{base}/down") == "HTTP 503"
    assert http_probe("http://127.0.0.1:9/health") == "ConnectError"
