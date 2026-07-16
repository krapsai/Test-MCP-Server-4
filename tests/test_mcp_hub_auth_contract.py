from __future__ import annotations

import asyncio
import unittest
from dataclasses import dataclass
from typing import Any

try:
    from server.mcp_hub_auth import (
        McpHubAuthConfig,
        McpHubAuthorizationError,
        extract_mcp_api_key,
        run_mcp_hub_authorized,
    )
except ModuleNotFoundError:
    from python_mcp_hub_auth import (
        McpHubAuthConfig,
        McpHubAuthorizationError,
        extract_mcp_api_key,
        run_mcp_hub_authorized,
    )


@dataclass
class FakeResponse:
    status_code: int
    payload: dict[str, Any]

    def json(self) -> dict[str, Any]:
        return self.payload


class FakeClient:
    def __init__(self, response: FakeResponse | Exception) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    async def post(self, url: str, *, json: dict[str, Any], headers: dict[str, str]) -> FakeResponse:
        self.calls.append({"url": url, "json": json, "headers": headers})
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


class McpHubAuthContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = McpHubAuthConfig(
            hub_url="https://hub.example.test",
            server_key="hello-tools",
            runtime_secret="mcpsrv.example.secret",
            timeout_seconds=0.1,
        )

    def test_extracts_client_key_from_supported_headers(self) -> None:
        self.assertEqual(extract_mcp_api_key({"X-MCP-API-Key": "mcpk.abc.def"}), "mcpk.abc.def")
        self.assertEqual(extract_mcp_api_key({"Authorization": "Bearer mcpk.abc.def"}), "mcpk.abc.def")
        self.assertIsNone(extract_mcp_api_key({"Authorization": "Bearer mcpsrv.not-client"}))

    def test_missing_api_key_denies_before_operation_runs(self) -> None:
        called = False

        def operation() -> str:
            nonlocal called
            called = True
            return "executed"

        with self.assertRaises(McpHubAuthorizationError) as raised:
            asyncio.run(
                run_mcp_hub_authorized(
                    object(),
                    "hello",
                    operation,
                    api_key=None,
                    config=self.config,
                    http_client=FakeClient(FakeResponse(200, {"allowed": True, "reason": "allowed"})),
                )
            )
        self.assertEqual(raised.exception.reason, "missing_api_key")
        self.assertFalse(called)

    def test_denied_decision_denies_before_operation_runs(self) -> None:
        called = False

        def operation() -> str:
            nonlocal called
            called = True
            return "executed"

        with self.assertRaises(McpHubAuthorizationError) as raised:
            asyncio.run(
                run_mcp_hub_authorized(
                    object(),
                    "delete_everything",
                    operation,
                    api_key="mcpk.example.secret",
                    config=self.config,
                    http_client=FakeClient(FakeResponse(200, {"allowed": False, "reason": "tool_not_permitted"})),
                )
            )
        self.assertEqual(raised.exception.reason, "tool_not_permitted")
        self.assertFalse(called)

    def test_allowed_decision_executes_operation(self) -> None:
        called = False

        def operation(a: int, b: int) -> int:
            nonlocal called
            called = True
            return a + b

        result = asyncio.run(
            run_mcp_hub_authorized(
                object(),
                "add",
                operation,
                2,
                3,
                api_key="mcpk.example.secret",
                config=self.config,
                http_client=FakeClient(FakeResponse(200, {"allowed": True, "reason": "allowed"})),
            )
        )
        self.assertEqual(result, 5)
        self.assertTrue(called)

    def test_hub_error_denies_before_operation_runs(self) -> None:
        called = False

        def operation() -> str:
            nonlocal called
            called = True
            return "executed"

        with self.assertRaises(McpHubAuthorizationError) as raised:
            asyncio.run(
                run_mcp_hub_authorized(
                    object(),
                    "hello",
                    operation,
                    api_key="mcpk.example.secret",
                    config=self.config,
                    http_client=FakeClient(FakeResponse(503, {"error": "down"})),
                )
            )
        self.assertEqual(raised.exception.reason, "hub_rejected")
        self.assertFalse(called)


if __name__ == "__main__":
    unittest.main()
