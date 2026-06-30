from __future__ import annotations

import asyncio
import os
import time
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import httpx


class FakeResponse:
    def __init__(self, status_code: int, json_data: dict) -> None:
        self.status_code = status_code
        self._json_data = json_data

    def json(self) -> dict:
        return self._json_data

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                f"HTTP {self.status_code}",
                request=MagicMock(),
                response=self,
            )


class FakeAsyncClient:
    def __init__(self, responses: list[FakeResponse]) -> None:
        self.responses = responses
        self.index = 0
        self.calls: list[dict] = []

    async def post(self, *args, **kwargs) -> FakeResponse:
        self.calls.append({"method": "post", "args": args, "kwargs": kwargs})
        resp = self.responses[self.index]
        self.index += 1
        return resp

    async def request(self, *args, **kwargs) -> FakeResponse:
        self.calls.append({"method": "request", "args": args, "kwargs": kwargs})
        resp = self.responses[self.index]
        self.index += 1
        return resp

    async def __aenter__(self) -> "FakeAsyncClient":
        return self

    async def __aexit__(self, *args) -> None:
        pass


class TestHouseJobsClientTokenCaching(unittest.TestCase):
    """Test token caching with expiry-aware refresh."""

    def test_returns_cached_token_when_not_expired(self) -> None:
        env = {
            "HOUSE_JOBS_API_URL": "https://api.example.com",
            "HOUSE_JOBS_AUTH_MODE": "dev",
            "HOUSE_JOBS_DEV_USERNAME": "testuser",
            "HOUSE_JOBS_DEV_PASSWORD": "testpass",
        }
        with patch.dict(os.environ, env, clear=False):
            from server.client import HouseJobsClient

            client = HouseJobsClient()
            client._access_token = "cached-token"
            client._token_expiry = time.time() + 3600  # not expired

            result = asyncio.run(client._ensure_token(MagicMock()))
            self.assertEqual(result, "cached-token")

    def test_refreshes_token_when_expired(self) -> None:
        env = {
            "HOUSE_JOBS_API_URL": "https://api.example.com",
            "HOUSE_JOBS_AUTH_MODE": "dev",
            "HOUSE_JOBS_DEV_USERNAME": "testuser",
            "HOUSE_JOBS_DEV_PASSWORD": "testpass",
        }
        with patch.dict(os.environ, env, clear=False):
            from server.client import HouseJobsClient

            client = HouseJobsClient()
            client._access_token = "old-token"
            client._token_expiry = time.time() - 100  # expired

            login_resp = FakeResponse(200, {"accessToken": "new-token", "expiresIn": 3600})
            fake_client = FakeAsyncClient([login_resp])

            result = asyncio.run(client._get_token(fake_client))
            self.assertEqual(result, "new-token")
            self.assertEqual(client._access_token, "new-token")


class TestHouseJobsClient401Retry(unittest.TestCase):
    """Test 401 retry logic."""

    def test_retries_once_on_401(self) -> None:
        env = {
            "HOUSE_JOBS_API_URL": "https://api.example.com",
            "HOUSE_JOBS_AUTH_MODE": "dev",
            "HOUSE_JOBS_DEV_USERNAME": "testuser",
            "HOUSE_JOBS_DEV_PASSWORD": "testpass",
        }
        with patch.dict(os.environ, env, clear=False):
            from server.client import HouseJobsClient

            client = HouseJobsClient()
            # First token fetch (for _ensure_token)
            # Then 401 response
            # Then token refresh (for retry)
            # Then successful response
            login_resp = FakeResponse(200, {"accessToken": "token1", "expiresIn": 3600})
            not_found_resp = FakeResponse(401, {"error": "unauthorized"})
            login_resp2 = FakeResponse(200, {"accessToken": "token2", "expiresIn": 3600})
            ok_resp = FakeResponse(200, {"data": "success"})

            fake_client = FakeAsyncClient([login_resp, not_found_resp, login_resp2, ok_resp])
            client._access_token = None

            # Patch the inner client creation to use our fake
            with patch("httpx.AsyncClient", return_value=fake_client):
                result = asyncio.run(client.request("GET", "/api/jobs"))
                self.assertEqual(result, {"data": "success"})
                # Should have 4 calls: ensure_token, initial request, refresh token, retry request
                self.assertGreaterEqual(len(fake_client.calls), 4)


class TestHouseJobsClientAuthModes(unittest.TestCase):
    """Test dual auth modes."""

    def test_prod_mode_calls_oauth_endpoint(self) -> None:
        env = {
            "HOUSE_JOBS_API_URL": "https://api.example.com",
            "HOUSE_JOBS_AUTH_MODE": "prod",
            "HOUSE_JOBS_AUTH_URL": "https://auth.example.com",
            "HOUSE_JOBS_CLIENT_ID": "my-client-id",
            "HOUSE_JOBS_CLIENT_SECRET": "my-client-secret",
        }
        with patch.dict(os.environ, env, clear=False):
            from server.client import HouseJobsClient

            client = HouseJobsClient()
            token_resp = FakeResponse(200, {"access_token": "prod-token", "expires_in": 3600})
            fake_client = FakeAsyncClient([token_resp])

            result = asyncio.run(client._get_token(fake_client))
            self.assertEqual(result, "prod-token")
            self.assertEqual(client._access_token, "prod-token")
            # Verify OAuth endpoint was called
            post_call = fake_client.calls[0]
            self.assertIn("oauth/token", post_call["args"][0])

    def test_dev_mode_calls_login_endpoint(self) -> None:
        env = {
            "HOUSE_JOBS_API_URL": "https://api.example.com",
            "HOUSE_JOBS_AUTH_MODE": "dev",
            "HOUSE_JOBS_DEV_USERNAME": "testuser",
            "HOUSE_JOBS_DEV_PASSWORD": "testpass",
        }
        with patch.dict(os.environ, env, clear=False):
            from server.client import HouseJobsClient

            client = HouseJobsClient()
            login_resp = FakeResponse(200, {"accessToken": "dev-token", "expiresIn": 3600})
            fake_client = FakeAsyncClient([login_resp])

            result = asyncio.run(client._get_token(fake_client))
            self.assertEqual(result, "dev-token")
            self.assertEqual(client._access_token, "dev-token")
            # Verify login endpoint was called
            post_call = fake_client.calls[0]
            self.assertIn("/api/auth/login", post_call["args"][0])


class TestHouseJobsClientTimeout(unittest.TestCase):
    """Test timeout configuration."""

    def test_default_timeout(self) -> None:
        env = {
            "HOUSE_JOBS_API_URL": "https://api.example.com",
            "HOUSE_JOBS_AUTH_MODE": "dev",
        }
        with patch.dict(os.environ, env, clear=False):
            from server.client import HouseJobsClient

            client = HouseJobsClient()
            self.assertEqual(client._timeout, 30.0)

    def test_custom_timeout(self) -> None:
        env = {
            "HOUSE_JOBS_API_URL": "https://api.example.com",
            "HOUSE_JOBS_AUTH_MODE": "dev",
            "HOUSE_JOBS_REQUEST_TIMEOUT_SECONDS": "60",
        }
        with patch.dict(os.environ, env, clear=False):
            from server.client import HouseJobsClient

            client = HouseJobsClient()
            self.assertEqual(client._timeout, 60.0)


if __name__ == "__main__":
    unittest.main()
