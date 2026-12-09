"""A local fake ideavalidator: an http.server on 127.0.0.1 replaying scripted replies.

Each POST pops the next (status, body, headers) reply and records the path, the Authorization
header and the JSON body, so tests can assert what Maggy sent (and that a redirect was never
followed: a follow would show up as a second request to the redirect target).
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

Reply = tuple[int, object, dict]


@dataclass
class Seen:
    method: str
    path: str
    authorization: str
    body: dict = field(default_factory=dict)


class _Handler(BaseHTTPRequestHandler):
    server: _Server

    def log_message(self, *args: object) -> None:  # keep test output quiet
        return

    def do_POST(self) -> None:  # noqa: N802 (http.server API)
        raw = self.rfile.read(int(self.headers.get("content-length") or 0))
        self._send(self.server.fake.exchange(Seen(
            "POST", self.path, self.headers.get("authorization", ""), json.loads(raw or b"{}"))))

    def do_GET(self) -> None:  # noqa: N802 (a followed redirect would arrive here)
        self.server.fake.exchange(Seen("GET", self.path, self.headers.get("authorization", "")))
        self._send((404, {"error": "not found"}, {}))

    def _send(self, reply: Reply) -> None:
        status, body, headers = reply
        payload = json.dumps(body).encode("utf-8")
        self.send_response(status)
        for name, value in {"content-type": "application/json", **headers}.items():
            self.send_header(name, value)
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class _Server(ThreadingHTTPServer):
    fake: FakeIdeaValidator


class FakeIdeaValidator:
    """Start with `start()`, script replies with `script(...)`, stop with `stop()`."""

    def __init__(self) -> None:
        self.seen: list[Seen] = []
        self._replies: list[Reply] = []
        self._lock = threading.Lock()
        self._server = _Server(("127.0.0.1", 0), _Handler)
        self._server.fake = self

    @property
    def url(self) -> str:
        host, port = self._server.server_address[:2]
        return f"http://{host}:{port}"

    def script(self, *replies: Reply) -> None:
        with self._lock:
            self._replies.extend(replies)

    def exchange(self, seen: Seen) -> Reply:
        """Record one request and pop its scripted reply (500 when nothing is scripted)."""
        with self._lock:
            self.seen.append(seen)
            return self._replies.pop(0) if self._replies else (500, {"error": "unscripted"}, {})

    def start(self) -> FakeIdeaValidator:
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return self

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()

