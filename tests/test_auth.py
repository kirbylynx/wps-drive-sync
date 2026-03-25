import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from wps_drive_sync.auth import KsoSigner, TokenProvider, TokenResponse, UserTokenProvider
from wps_drive_sync.auth_store import AuthStore, UserSession


def test_kso_signer_uses_method_uri_content_type_date_and_body() -> None:
    signer = KsoSigner(access_key="AK123456", secret_key="sk098765")
    body = '{"key":"value"}'
    method = "POST"
    uri = "/v7/test/body?x=1"
    content_type = "application/json"
    kso_date = "Mon, 02 Jan 2006 15:04:05 GMT"

    headers = signer.sign(
        method=method,
        request_uri=uri,
        content_type=content_type,
        kso_date=kso_date,
        request_body=body,
    )

    sha256_hex = hashlib.sha256(body.encode("utf-8")).hexdigest()
    expected = hmac.new(
        b"sk098765",
        f"KSO-1{method}{uri}{content_type}{kso_date}{sha256_hex}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    assert headers["X-Kso-Date"] == kso_date
    assert headers["X-Kso-Authorization"] == f"KSO-1 AK123456:{expected}"


def test_token_provider_reuses_unexpired_token() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={
                "access_token": "token-1",
                "expires_in": 7200,
                "token_type": "bearer",
            },
        )

    provider = TokenProvider(
        app_id="app-id",
        app_key="app-key",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    first = provider.get_token()
    second = provider.get_token()

    assert first == second == "token-1"
    assert calls == 1


def test_token_provider_refreshes_expired_token() -> None:
    responses = iter(
        [
            TokenResponse("token-1", "bearer", 1),
            TokenResponse("token-2", "bearer", 7200),
        ]
    )
    provider = TokenProvider(app_id="app-id", app_key="app-key")
    provider._fetch_token = lambda: next(responses)

    assert provider.get_token(now=datetime.now(UTC)) == "token-1"
    later = datetime.now(UTC) + timedelta(seconds=5)
    assert provider.get_token(now=later) == "token-2"


def test_user_token_provider_reuses_unexpired_user_session(tmp_path: Path) -> None:
    store = AuthStore(tmp_path / "sync.db")
    store.save_user_session(
        UserSession(
            access_token="user-token-1",
            refresh_token="refresh-token-1",
            expires_at=int(datetime.now(UTC).timestamp()) + 3600,
            token_type="bearer",
        )
    )
    provider = UserTokenProvider(
        app_id="app-id",
        app_key="app-key",
        store=store,
        client=httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(500))),
    )

    assert provider.get_token() == "user-token-1"


def test_user_token_provider_refreshes_expired_session(tmp_path: Path) -> None:
    store = AuthStore(tmp_path / "sync.db")
    store.save_user_session(
        UserSession(
            access_token="user-token-1",
            refresh_token="refresh-token-1",
            expires_at=int(datetime.now(UTC).timestamp()) - 10,
            token_type="bearer",
        )
    )
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request.read().decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "access_token": "user-token-2",
                "expires_in": 7200,
                "refresh_token": "refresh-token-2",
                "refresh_expires_in": 31536000,
                "token_type": "bearer",
            },
        )

    provider = UserTokenProvider(
        app_id="app-id",
        app_key="app-key",
        store=store,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    refreshed = provider.get_token()

    assert refreshed == "user-token-2"
    assert requests == [
        "grant_type=refresh_token&refresh_token=refresh-token-1&client_id=app-id&client_secret=app-key"
    ]
    assert store.load_user_session() == UserSession(
        access_token="user-token-2",
        refresh_token="refresh-token-2",
        expires_at=store.load_user_session().expires_at,
        token_type="bearer",
    )
