from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx

from wps_drive_sync.auth_store import AuthStore, UserSession
from wps_drive_sync.oauth_callback import OAuthCallbackResult
from wps_drive_sync.user_auth_service import UserAuthService


def test_user_auth_service_builds_authorize_url(tmp_path: Path) -> None:
    service = UserAuthService(
        app_id="app-id",
        app_key="app-key",
        redirect_host="127.0.0.1",
        redirect_port=17935,
        store=AuthStore(tmp_path / "sync.db"),
        client=httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(500))),
    )

    url = service.build_authorize_url(
        scopes=["kso.drive.readwrite", "kso.file_permission.readwrite"],
        state="state-1",
    )

    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    assert parsed.scheme == "https"
    assert parsed.netloc == "openapi.wps.cn"
    assert parsed.path == "/oauth2/auth"
    assert query["client_id"] == ["app-id"]
    assert query["response_type"] == ["code"]
    assert query["redirect_uri"] == ["http://127.0.0.1:17935/callback"]
    assert query["scope"] == ["kso.drive.readwrite,kso.file_permission.readwrite"]
    assert query["state"] == ["state-1"]


def test_user_auth_service_login_exchanges_code_and_saves_session(tmp_path: Path) -> None:
    store = AuthStore(tmp_path / "sync.db")
    opened_urls = []
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request.read().decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "access_token": "user-token-1",
                "expires_in": 7200,
                "refresh_token": "refresh-token-1",
                "refresh_expires_in": 31536000,
                "token_type": "bearer",
            },
        )

    service = UserAuthService(
        app_id="app-id",
        app_key="app-key",
        redirect_host="127.0.0.1",
        redirect_port=17935,
        store=store,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    session = service.login(
        scopes=["kso.drive.readwrite"],
        state="state-1",
        timeout_seconds=30,
        open_browser=lambda url: opened_urls.append(url) or True,
        callback_waiter=lambda **_: OAuthCallbackResult(code="code-1", state="state-1"),
    )

    assert "response_type=code" in opened_urls[0]
    assert requests == [
        "grant_type=authorization_code&client_id=app-id&client_secret=app-key&code=code-1&redirect_uri=http%3A%2F%2F127.0.0.1%3A17935%2Fcallback"
    ]
    assert session == UserSession(
        access_token="user-token-1",
        refresh_token="refresh-token-1",
        expires_at=store.load_user_session().expires_at,
        token_type="bearer",
    )
    assert store.load_user_session() == session


def test_user_auth_service_logout_clears_session(tmp_path: Path) -> None:
    store = AuthStore(tmp_path / "sync.db")
    store.save_user_session(
        UserSession(
            access_token="user-token-1",
            refresh_token="refresh-token-1",
            expires_at=1234567890,
            token_type="bearer",
        )
    )
    service = UserAuthService(
        app_id="app-id",
        app_key="app-key",
        redirect_host="127.0.0.1",
        redirect_port=17935,
        store=store,
        client=httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(500))),
    )

    service.logout()

    assert store.load_user_session() is None
