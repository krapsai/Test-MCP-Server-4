from __future__ import annotations

import inspect
import os
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Mapping, TypeVar

import httpx

T = TypeVar("T")


class McpHubAuthorizationError(PermissionError):
    """Raised when MCP Hub does not explicitly allow a tool call."""

    def __init__(self, reason: str, *, status_code: int = 403) -> None:
        super().__init__("MCP Hub authorization denied.")
        self.reason = reason
        self.status_code = status_code


@dataclass(frozen=True)
class McpHubAuthConfig:
    hub_url: str
    server_key: str
    runtime_secret: str
    timeout_seconds: float = 3.0

    @classmethod
    def from_env(cls) -> "McpHubAuthConfig":
        missing = [
            name
            for name in ("MCP_HUB_URL", "MCP_SERVER_KEY", "MCP_RUNTIME_SECRET")
            if not os.getenv(name)
        ]
        if missing:
            raise McpHubAuthorizationError(f"missing_env:{','.join(missing)}")
        timeout_raw = os.getenv("MCP_HUB_TIMEOUT_SECONDS", "3")
        try:
            timeout_seconds = float(timeout_raw)
        except ValueError as exc:
            raise McpHubAuthorizationError("invalid_env:MCP_HUB_TIMEOUT_SECONDS") from exc
        return cls(
            hub_url=os.environ["MCP_HUB_URL"].rstrip("/"),
            server_key=os.environ["MCP_SERVER_KEY"],
            runtime_secret=os.environ["MCP_RUNTIME_SECRET"],
            timeout_seconds=timeout_seconds,
        )


def extract_mcp_api_key(headers: Mapping[str, str] | None) -> str | None:
    if not headers:
        return None

    def header(name: str) -> str | None:
        value = headers.get(name)
        if value is not None:
            return value
        lowered = name.lower()
        for key, candidate in headers.items():
            if key.lower() == lowered:
                return candidate
        return None

    direct_key = header("x-mcp-api-key")
    if direct_key and direct_key.strip().startswith("mcpk."):
        return direct_key.strip()

    authorization = header("authorization")
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        if token.startswith("mcpk."):
            return token
    return None


def get_mcp_api_key_from_context(ctx: Any) -> str | None:
    try:
        request_context = ctx.request_context
    except Exception:
        return None
    request = getattr(request_context, "request", None)
    headers = getattr(request, "headers", None)
    return extract_mcp_api_key(headers)


def get_request_id_from_context(ctx: Any) -> str | None:
    request_id = getattr(ctx, "request_id", None)
    if request_id is None:
        return None
    return str(request_id)


async def introspect_mcp_hub_permission(
    *,
    api_key: str | None,
    tool_name: str,
    request_id: str | None = None,
    config: McpHubAuthConfig | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    if not api_key:
        raise McpHubAuthorizationError("missing_api_key")

    resolved_config = config or McpHubAuthConfig.from_env()
    payload = {
        "apiKey": api_key,
        "serverKey": resolved_config.server_key,
        "toolName": tool_name,
        "requestId": request_id,
    }
    headers = {"Authorization": f"Bearer {resolved_config.runtime_secret}"}

    async def post(client: httpx.AsyncClient) -> httpx.Response:
        return await client.post(
            f"{resolved_config.hub_url}/api/authz/introspect",
            json=payload,
            headers=headers,
        )

    try:
        if http_client is None:
            timeout = httpx.Timeout(resolved_config.timeout_seconds)
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await post(client)
        else:
            response = await post(http_client)
    except httpx.RequestError as exc:
        raise McpHubAuthorizationError("hub_unavailable") from exc

    if response.status_code < 200 or response.status_code >= 300:
        raise McpHubAuthorizationError("hub_rejected", status_code=response.status_code)

    try:
        decision = response.json()
    except ValueError as exc:
        raise McpHubAuthorizationError("hub_invalid_response") from exc

    if decision.get("allowed") is not True:
        reason = str(decision.get("reason") or "denied")
        raise McpHubAuthorizationError(reason)
    return decision


async def require_mcp_hub_permission(
    ctx: Any,
    tool_name: str,
    *,
    api_key: str | None = None,
    config: McpHubAuthConfig | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    resolved_api_key = api_key or get_mcp_api_key_from_context(ctx)
    return await introspect_mcp_hub_permission(
        api_key=resolved_api_key,
        tool_name=tool_name,
        request_id=get_request_id_from_context(ctx),
        config=config,
        http_client=http_client,
    )


async def run_mcp_hub_authorized(
    ctx: Any,
    tool_name: str,
    operation: Callable[..., T | Awaitable[T]],
    *args: Any,
    api_key: str | None = None,
    config: McpHubAuthConfig | None = None,
    http_client: httpx.AsyncClient | None = None,
    **kwargs: Any,
) -> T:
    await require_mcp_hub_permission(
        ctx,
        tool_name,
        api_key=api_key,
        config=config,
        http_client=http_client,
    )
    result = operation(*args, **kwargs)
    if inspect.isawaitable(result):
        return await result
    return result
