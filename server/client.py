from __future__ import annotations

import os
import time
from typing import Any

import httpx


class HouseJobsClient:
    """REST API client for the House Jobs API with dual auth modes."""

    def __init__(self) -> None:
        self._base_url = os.environ.get("HOUSE_JOBS_API_URL", "").rstrip("/")
        self._auth_mode = os.environ.get("HOUSE_JOBS_AUTH_MODE", "dev")
        # Production m2m credentials
        self._auth_url = os.environ.get("HOUSE_JOBS_AUTH_URL", "").rstrip("/")
        self._client_id = os.environ.get("HOUSE_JOBS_CLIENT_ID", "")
        self._client_secret = os.environ.get("HOUSE_JOBS_CLIENT_SECRET", "")
        # Local dev credentials
        self._dev_username = os.environ.get("HOUSE_JOBS_DEV_USERNAME", "")
        self._dev_password = os.environ.get("HOUSE_JOBS_DEV_PASSWORD", "")
        # Token cache
        self._access_token: str | None = None
        self._token_expiry: float = 0.0
        # Timeout
        self._timeout = float(
            os.environ.get("HOUSE_JOBS_REQUEST_TIMEOUT_SECONDS", "30")
        )

    # ------------------------------------------------------------------
    # Token management
    # ------------------------------------------------------------------

    async def _get_token(self, client: httpx.AsyncClient) -> str:
        if self._auth_mode == "prod":
            return await self._m2m_token(client)
        return await self._dev_login_token(client)

    async def _m2m_token(self, client: httpx.AsyncClient) -> str:
        """OAuth client credentials grant."""
        resp = await client.post(
            f"{self._auth_url}/oauth/token",
            data={
                "grant_type": "client_credentials",
                "client_id": self._client_id,
                "client_secret": self._client_secret,
            },
            timeout=self._timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        self._access_token = data["access_token"]
        self._token_expiry = time.time() + data.get("expires_in", 3600)
        return self._access_token

    async def _dev_login_token(self, client: httpx.AsyncClient) -> str:
        """Local dev: POST /api/auth/login with username/password."""
        resp = await client.post(
            f"{self._base_url}/api/auth/login",
            json={
                "username": self._dev_username,
                "password": self._dev_password,
            },
            timeout=self._timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        self._access_token = data["accessToken"]
        self._token_expiry = time.time() + data.get("expiresIn", 3600)
        return self._access_token

    async def _ensure_token(self, client: httpx.AsyncClient) -> str:
        """Return cached token if valid, otherwise fetch fresh."""
        if self._access_token and time.time() < self._token_expiry:
            return self._access_token
        return await self._get_token(client)

    # ------------------------------------------------------------------
    # HTTP methods
    # ------------------------------------------------------------------

    async def request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            token = await self._ensure_token(client)
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
            }
            resp = await client.request(
                method,
                f"{self._base_url}{path}",
                json=json,
                params=params,
                headers=headers,
            )
            # On 401, refresh token once and retry once
            if resp.status_code == 401:
                token = await self._get_token(client)
                headers["Authorization"] = f"Bearer {token}"
                resp = await client.request(
                    method,
                    f"{self._base_url}{path}",
                    json=json,
                    params=params,
                    headers=headers,
                )
            resp.raise_for_status()
            return resp.json()

    async def get(
        self, path: str, *, params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        return await self.request("GET", path, params=params)

    async def post(self, path: str, *, json: dict[str, Any]) -> dict[str, Any]:
        return await self.request("POST", path, json=json)

    async def patch(self, path: str, *, json: dict[str, Any]) -> dict[str, Any]:
        return await self.request("PATCH", path, json=json)

    async def delete(self, path: str) -> dict[str, Any]:
        return await self.request("DELETE", path)
