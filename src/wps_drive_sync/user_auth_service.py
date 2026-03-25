"""User OAuth helpers for WPS authorization flows."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
import webbrowser
from typing import Callable
from urllib.parse import urlencode

import httpx

from wps_drive_sync.auth_store import AuthStore, UserSession
from wps_drive_sync.oauth_callback import OAuthCallbackResult, wait_for_oauth_callback


@dataclass(slots=True)
class UserAuthService:
    app_id: str
    app_key: str
    redirect_host: str
    redirect_port: int
    store: AuthStore
    client: httpx.Client = field(
        default_factory=lambda: httpx.Client(base_url="https://openapi.wps.cn")
    )

    def build_redirect_uri(self) -> str:
        return f"http://{self.redirect_host}:{self.redirect_port}/callback"

    def build_authorize_url(self, *, scopes: list[str], state: str) -> str:
        query = urlencode(
            {
                "response_type": "code",
                "client_id": self.app_id,
                "redirect_uri": self.build_redirect_uri(),
                "scope": ",".join(scopes),
                "state": state,
            }
        )
        return f"https://openapi.wps.cn/oauth2/auth?{query}"

    def exchange_code(self, code: str) -> UserSession:
        response = self.client.post(
            "https://openapi.wps.cn/oauth2/token",
            data={
                "grant_type": "authorization_code",
                "client_id": self.app_id,
                "client_secret": self.app_key,
                "code": code,
                "redirect_uri": self.build_redirect_uri(),
            },
        )
        response.raise_for_status()
        payload = response.json()
        return UserSession(
            access_token=str(payload["access_token"]),
            refresh_token=str(payload["refresh_token"]),
            expires_at=int(datetime.now(UTC).timestamp()) + int(payload["expires_in"]),
            token_type=str(payload["token_type"]),
        )

    def login(
        self,
        *,
        scopes: list[str],
        state: str,
        timeout_seconds: int = 300,
        open_browser: Callable[[str], bool] = webbrowser.open,
        callback_waiter: Callable[..., OAuthCallbackResult] = wait_for_oauth_callback,
    ) -> UserSession:
        authorize_url = self.build_authorize_url(scopes=scopes, state=state)
        open_browser(authorize_url)
        result = callback_waiter(
            host=self.redirect_host,
            port=self.redirect_port,
            timeout_seconds=timeout_seconds,
        )
        if result.error:
            raise RuntimeError(f"oauth authorization failed: {result.error}")
        if result.state != state:
            raise RuntimeError("oauth state mismatch")
        if not result.code:
            raise RuntimeError("oauth callback missing code")

        session = self.exchange_code(result.code)
        self.store.save_user_session(session)
        return session

    def logout(self) -> None:
        self.store.delete_user_session()
