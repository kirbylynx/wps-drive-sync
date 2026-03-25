from __future__ import annotations

from threading import Thread
import socket
import time

import httpx

from wps_drive_sync.oauth_callback import OAuthCallbackResult, wait_for_oauth_callback


def _find_free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_wait_for_oauth_callback_returns_code_and_state() -> None:
    port = _find_free_port()
    result_holder: list[OAuthCallbackResult] = []

    def worker() -> None:
        result_holder.append(
            wait_for_oauth_callback(
                host="127.0.0.1",
                port=port,
                timeout_seconds=5,
            )
        )

    thread = Thread(target=worker)
    thread.start()
    time.sleep(0.2)

    response = httpx.get(f"http://127.0.0.1:{port}/callback?code=code-1&state=state-1", timeout=5)

    thread.join(timeout=5)

    assert response.status_code == 200
    assert result_holder == [OAuthCallbackResult(code="code-1", state="state-1")]
