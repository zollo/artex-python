"""A small in-process stand-in for the ARTEX API.

Tests register a response per ``(method, path)`` and then inspect the requests
the client really sent over HTTP, so the wire format is what gets checked.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from artex_client import ArtexClient


@dataclass
class Recorded:
    method: str
    path: str
    query: dict[str, list[str]]
    headers: dict[str, str]
    body: bytes

    @property
    def json(self) -> Any:
        return json.loads(self.body) if self.body else None


@dataclass
class FakeArtex:
    url: str = ""
    routes: dict[tuple[str, str], tuple[int, Any, dict[str, str]]] = field(default_factory=dict)
    requests: list[Recorded] = field(default_factory=list)

    def add(self, method: str, path: str, body: Any = None, status: int = 200, headers: dict | None = None):
        """Answer ``method path`` (path under /api) with a JSON body, bytes or text."""
        self.routes[(method, "/api" + path)] = (status, body, headers or {})

    @property
    def last(self) -> Recorded:
        return self.requests[-1]

    def sent(self, method: str, path: str) -> list[Recorded]:
        return [r for r in self.requests if r.method == method and r.path == "/api" + path]


def _handler(fake: FakeArtex) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: Any) -> None:
            pass

        def _serve(self) -> None:
            parts = urlsplit(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            fake.requests.append(
                Recorded(
                    self.command,
                    parts.path,
                    parse_qs(parts.query, keep_blank_values=True),
                    {k.lower(): v for k, v in self.headers.items()},
                    self.rfile.read(length) if length else b"",
                )
            )
            status, body, headers = fake.routes.get(
                (self.command, parts.path), (404, {"error": f"no route {self.command} {parts.path}"}, {})
            )
            headers = dict(headers)
            if isinstance(body, bytes):
                payload, ctype = body, "application/octet-stream"
            elif isinstance(body, str):
                payload, ctype = body.encode(), "text/plain; charset=utf-8"
            elif body is None:
                payload, ctype = b"", "application/json"
            else:
                payload, ctype = json.dumps(body).encode(), "application/json"
            self.send_response(status)
            self.send_header("Content-Type", headers.pop("Content-Type", ctype))
            for key, value in headers.items():
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _serve

    return Handler


def _serve_fake():
    state = FakeArtex()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(state))
    state.url = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    yield state
    server.shutdown()
    server.server_close()


@pytest.fixture
def fake():
    yield from _serve_fake()


@pytest.fixture
def fake2():
    """A second instance, for commands that talk to two servers."""
    yield from _serve_fake()


@pytest.fixture
def client(fake: FakeArtex) -> ArtexClient:
    return ArtexClient(fake.url, token="tok", trust_env=False)


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path):
    """Keep the CLI away from the real config file and environment."""
    for name in ("ARTEX_URL", "ARTEX_TOKEN", "ARTEX_PASSWORD", "ARTEX_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    for name in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("ARTEX_CONFIG", str(tmp_path / "config.json"))
