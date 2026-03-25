"""Local HTTP callback receiver for OAuth authorization code flows."""

from __future__ import annotations

from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Event
from time import monotonic
from typing import Any
from urllib.parse import parse_qs, urlparse


@dataclass(slots=True)
class OAuthCallbackResult:
    code: str = ""
    state: str = ""
    error: str = ""
    error_description: str = ""


def wait_for_oauth_callback(
    *,
    host: str,
    port: int,
    timeout_seconds: int,
) -> OAuthCallbackResult:
    result = OAuthCallbackResult()
    received = Event()

    class CallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            nonlocal result
            query = parse_qs(urlparse(self.path).query)
            result = OAuthCallbackResult(
                code=str(query.get("code", [""])[0]),
                state=str(query.get("state", [""])[0]),
                error=str(query.get("error", [""])[0]),
                error_description=str(query.get("error_description", [""])[0]),
            )
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write("Authorization complete. You can close this window.".encode("utf-8"))
            received.set()

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
            return

    with HTTPServer((host, port), CallbackHandler) as server:
        deadline = monotonic() + timeout_seconds
        while not received.is_set():
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError("timed out waiting for oauth callback")
            server.timeout = min(remaining, 0.2)
            server.handle_request()

    return result
