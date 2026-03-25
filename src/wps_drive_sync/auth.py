"""Authentication helpers for WPS OpenAPI."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import hashlib
import hmac
from typing import Any

import httpx

from wps_drive_sync.auth_store import AuthStore, UserSession


@dataclass(slots=True)
class TokenResponse:
    access_token: str
    token_type: str
    expires_in: int


class KsoSigner:
    """Create KSO-1 signature headers."""

    def __init__(self, access_key: str, secret_key: str) -> None:
        self._access_key = access_key
        self._secret_key = secret_key.encode("utf-8")

    def sign(
        self,
        *,
        method: str,
        request_uri: str,
        content_type: str = "",
        kso_date: str | None = None,
        request_body: str | bytes | None = None,
    ) -> dict[str, str]:
        if kso_date is None:
            kso_date = datetime.now(UTC).strftime("%a, %d %b %Y %H:%M:%S GMT")

        if request_body is None:
            body_bytes = b""
        elif isinstance(request_body, bytes):
            body_bytes = request_body
        else:
            body_bytes = request_body.encode("utf-8")

        body_sha256 = hashlib.sha256(body_bytes).hexdigest()
        signing_text = (
            f"KSO-1{method}{request_uri}{content_type}{kso_date}{body_sha256}"
        ).encode("utf-8")
        signature = hmac.new(
            self._secret_key,
            signing_text,
            hashlib.sha256,
        ).hexdigest()
        return {
            "X-Kso-Date": kso_date,
            "X-Kso-Authorization": f"KSO-1 {self._access_key}:{signature}",
        }


class TokenProvider:
    """Cache and refresh tenant access tokens."""

    def __init__(
        self,
        *,
        app_id: str,
        app_key: str,
        client: httpx.Client | None = None,
    ) -> None:
        self._app_id = app_id
        self._app_key = app_key
        self._client = client or httpx.Client(base_url="https://openapi.wps.cn")
        self._token: TokenResponse | None = None
        self._expires_at: datetime | None = None

    def get_token(
        self,
        *,
        force_refresh: bool = False,
        now: datetime | None = None,
    ) -> str:
        current_time = now or datetime.now(UTC)
        if not force_refresh and self._token is not None and self._expires_at is not None:
            if current_time < self._expires_at:
                return self._token.access_token

        self._token = self._fetch_token()
        self._expires_at = current_time + timedelta(seconds=self._token.expires_in)
        return self._token.access_token

    def _fetch_token(self) -> TokenResponse:
        response = self._client.post(
            "https://openapi.wps.cn/oauth2/token",
            data={
                "grant_type": "client_credentials",
                "client_id": self._app_id,
                "client_secret": self._app_key,
            },
        )
        response.raise_for_status()
        payload: dict[str, Any] = response.json()
        return TokenResponse(
            access_token=payload["access_token"],
            token_type=payload["token_type"],
            expires_in=int(payload["expires_in"]),
        )


class UserTokenProvider:
    """Reuse and refresh stored user access tokens."""

    def __init__(
        self,
        *,
        app_id: str,
        app_key: str,
        store: AuthStore,
        client: httpx.Client | None = None,
    ) -> None:
        self._app_id = app_id
        self._app_key = app_key
        self._store = store
        self._client = client or httpx.Client(base_url="https://openapi.wps.cn")

    def get_token(
        self,
        *,
        force_refresh: bool = False,
        now: datetime | None = None,
    ) -> str:
        session = self._store.load_user_session()
        if session is None:
            raise RuntimeError("user auth session not found")

        current_time = now or datetime.now(UTC)
        if not force_refresh and current_time.timestamp() < session.expires_at:
            return session.access_token

        refreshed = self._refresh_session(
            refresh_token=session.refresh_token,
            current_time=current_time,
        )
        self._store.save_user_session(refreshed)
        return refreshed.access_token

    def _refresh_session(
        self,
        *,
        refresh_token: str,
        current_time: datetime,
    ) -> UserSession:
        response = self._client.post(
            "https://openapi.wps.cn/oauth2/token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": self._app_id,
                "client_secret": self._app_key,
            },
        )
        response.raise_for_status()
        payload: dict[str, Any] = response.json()
        return UserSession(
            access_token=str(payload["access_token"]),
            refresh_token=str(payload["refresh_token"]),
            expires_at=int(current_time.timestamp()) + int(payload["expires_in"]),
            token_type=str(payload["token_type"]),
        )
