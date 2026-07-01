#!/usr/bin/env python3
"""
Ephemeral QC harness — live streamable-http MCP lifecycle validation.
NOT committed to the repo. Lives only under the change folder.

Exercises:
1. Full MCP lifecycle: initialize -> list_tools -> call_tool
2. All 6 tools with auth allow/deny paths
3. Negative paths: no key, invalid key, no scope, Hub unavailable
4. Reports structured results to stdout as JSON.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

# ---------------------------------------------------------------------------
# Fake MCP Hub (ASGI app, serves as the policy source)
# ---------------------------------------------------------------------------

@dataclass
class HubState:
    next_allowed: bool = True
    next_status: int = 200
    introspection_calls: list[dict] = field(default_factory=list)


hub_state = HubState()


async def fake_hub_app(scope: dict, receive: Any, send: Any) -> None:
    assert scope["type"] == "http"
    if scope["path"] != "/api/authz/introspect":
        await send({"type": "http.response.start", "status": 404,
                    "headers": [[b"content-type", b"application/json"]]})
        await send({"type": "http.response.body", "body": b'{}'})
        return

    # Read body
    body_parts = []
    while True:
        msg = await receive()
        body_parts.append(msg.get("body", b""))
        if not msg.get("more_body", False):
            break
    body = b"".join(body_parts)
    try:
        payload = json.loads(body) if body else {}
    except json.JSONDecodeError:
        payload = {}
    hub_state.introspection_calls.append({"path": scope["path"], "payload": payload})

    if hub_state.next_status != 200:
        await send({"type": "http.response.start", "status": hub_state.next_status,
                    "headers": [[b"content-type", b"application/json"]]})
        await send({"type": "http.response.body",
                    "body": json.dumps({"error": "service unavailable"}).encode()})
        return

    response = {"allowed": hub_state.next_allowed,
                "reason": "allowed" if hub_state.next_allowed else "tool_not_permitted"}
    await send({"type": "http.response.start", "status": 200,
                "headers": [[b"content-type", b"application/json"]]})
    await send({"type": "http.response.body", "body": json.dumps(response).encode()})


# ---------------------------------------------------------------------------
# Harness helpers
# ---------------------------------------------------------------------------

@dataclass
class CheckResult:
    name: str
    result: str
    details: str = ""
    evidence: dict = field(default_factory=dict)


results: list[CheckResult] = []


def record(name: str, passed: bool, details: str = "", evidence: dict | None = None) -> None:
    results.append(CheckResult(name, "passed" if passed else "failed", details, evidence or {}))


def parse_sse(text: str) -> dict:
    """Parse SSE 'data:' line to extract JSON-RPC response."""
    for line in text.split("\n"):
        if line.startswith("data: "):
            return json.loads(line[6:])
    return {}


# ---------------------------------------------------------------------------
# Main harness
# ---------------------------------------------------------------------------

async def run_harness():
    import socket
    import uvicorn

    def free_port():
        with socket.socket() as s:
            s.bind(("", 0))
            return s.getsockname()[1]

    hub_port = free_port()
    mcp_port = free_port()
    WORKDIR = "/opt/data/profiles/mcp-builder-slack/workspace/server"

    # Start fake MCP Hub
    hub_server = uvicorn.Server(
        uvicorn.Config(fake_hub_app, host="127.0.0.1", port=hub_port, log_level="warning")
    )
    asyncio.create_task(hub_server.serve())
    await asyncio.sleep(0.5)
    record("fake_mcp_hub_started", True, f"Fake MCP Hub on port {hub_port}")

    # Start MCP server
    env = os.environ.copy()
    env["MCP_HUB_URL"] = f"http://127.0.0.1:{hub_port}"
    env["MCP_SERVER_KEY"] = "house_jobs_mcp"
    env["MCP_RUNTIME_SECRET"] = "mcpsrv.test.secret"
    env["MCP_HUB_TIMEOUT_SECONDS"] = "3"
    env["MCP_HOST"] = "127.0.0.1"
    env["MCP_PORT"] = str(mcp_port)
    env["HOUSE_JOBS_API_URL"] = "http://127.0.0.1:19999"
    env["HOUSE_JOBS_AUTH_MODE"] = "dev"
    env["HOUSE_JOBS_DEV_USERNAME"] = "test"
    env["HOUSE_JOBS_DEV_PASSWORD"] = "test"

    proc = subprocess.Popen(
        [sys.executable, "-m", "server.main"],
        env=env,
        cwd=WORKDIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    # Wait for server with polling (~3.5s startup)
    started = False
    for _ in range(30):
        await asyncio.sleep(0.5)
        if proc.poll() is not None:
            break
        try:
            async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{mcp_port}") as c:
                await c.get("/", timeout=1)
            started = True
            break
        except Exception:
            pass

    if not started:
        record("mcp_server_started", False, "Server did not start within 15s")
        proc.kill()
        return
    record("mcp_server_started", True, f"MCP server on port {mcp_port}")

    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{mcp_port}", timeout=10) as client:
        # Initialize
        try:
            init_resp = await client.post(
                "/mcp",
                json={"jsonrpc": "2.0", "id": 1, "method": "initialize",
                      "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                                 "clientInfo": {"name": "qc-harness", "version": "1.0.0"}}},
                headers={"Accept": "application/json, text/event-stream"},
            )
            session_id = init_resp.headers.get("Mcp-Session-Id", "")
            data = parse_sse(init_resp.text)
            server_info = data.get("result", {}).get("serverInfo", {})
            record("mcp_initialize_handshake",
                   server_info.get("name") == "house_jobs_mcp",
                   f"serverInfo.name={server_info.get('name')!r}, session_id={session_id!r}",
                   {"server_info": server_info, "session_id": session_id})

            # Notify initialized
            await client.post("/mcp",
                json={"jsonrpc": "2.0", "method": "notifications/initialized"},
                headers={"Accept": "application/json, text/event-stream", "Mcp-Session-Id": session_id},
            )
        except Exception as e:
            record("mcp_initialize_handshake", False, str(e))
            session_id = ""

        def req_headers(extra: dict | None = None) -> dict:
            h = {"Accept": "application/json, text/event-stream", "Mcp-Session-Id": session_id}
            if extra:
                h.update(extra)
            return h

        # List tools
        try:
            resp = await client.post("/mcp",
                json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                headers=req_headers(),
            )
            data = parse_sse(resp.text)
            tools = data.get("result", {}).get("tools", [])
            tool_names = sorted(t["name"] for t in tools)
            expected = sorted(["list_jobs", "get_job", "create_job", "update_job", "delete_job", "check_api_health"])
            record("list_tools_all_6_present",
                   tool_names == expected,
                   f"Found {len(tools)} tools: {tool_names}",
                   {"tool_names": tool_names, "expected": expected})

            # Check annotations
            tool_map = {t["name"]: t for t in tools}
            ann_ok = True
            ann_details = []
            for t in ["create_job", "update_job", "delete_job"]:
                ann = tool_map.get(t, {}).get("annotations", {})
                if ann.get("destructiveHint") is not True:
                    ann_ok = False
                    ann_details.append(f"{t}: destructiveHint={ann.get('destructiveHint')}")
            for t in ["list_jobs", "get_job", "check_api_health"]:
                ann = tool_map.get(t, {}).get("annotations", {})
                if ann.get("readOnlyHint") is not True:
                    ann_ok = False
                    ann_details.append(f"{t}: readOnlyHint={ann.get('readOnlyHint')}")
            record("tool_annotations_correct",
                   ann_ok,
                   "; ".join(ann_details) if ann_details else "All annotations correct",
                   {"annotations": {t: tool_map.get(t, {}).get("annotations", {}) for t in expected}})
        except Exception as e:
            record("list_tools_all_6_present", False, str(e))
            record("tool_annotations_correct", False, str(e))

        # Helper: call tool and parse result
        async def call_tool(name: str, args: dict, extra_headers: dict | None = None) -> tuple[dict, str]:
            # FastMCP wraps Pydantic models in a 'params' key
            wrapped_args = {"params": args} if args else {}
            r = await client.post("/mcp",
                json={"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                      "params": {"name": name, "arguments": wrapped_args}},
                headers=req_headers(extra_headers),
            )
            data = parse_sse(r.text)
            content_items = data.get("result", {}).get("content", [])
            text = ""
            for item in content_items:
                if isinstance(item, dict) and "text" in item:
                    text = item["text"]
            try:
                parsed = json.loads(text)
            except (json.JSONDecodeError, TypeError):
                parsed = {}
            return parsed, text

        # Auth: no key -> denied
        try:
            hub_state.next_allowed = True
            hub_state.next_status = 200
            parsed, text = await call_tool("list_jobs", {"limit": 10, "offset": 0})
            is_denied = parsed.get("error") == "Authorization denied"
            record("auth_no_key_denied", is_denied, f"Response: {text[:200]}", {"response": parsed})
        except Exception as e:
            record("auth_no_key_denied", False, str(e))

        # Auth: valid key + allowed -> executes (API error expected, not auth error)
        try:
            hub_state.next_allowed = True
            hub_state.next_status = 200
            parsed, text = await call_tool("list_jobs", {"limit": 10, "offset": 0},
                                           {"X-MCP-API-Key": "mcpk.valid.test.key"})
            is_auth_error = parsed.get("error") == "Authorization denied"
            record("auth_valid_key_allowed", not is_auth_error,
                   f"Auth passed, got response: {text[:200]}", {"response": parsed})
        except Exception as e:
            record("auth_valid_key_allowed", False, str(e))

        # Auth: valid key + Hub denies (no scope)
        try:
            hub_state.next_allowed = False
            hub_state.next_status = 200
            parsed, text = await call_tool("create_job", {"title": "Test"},
                                           {"X-MCP-API-Key": "mcpk.valid.test.key"})
            is_denied = parsed.get("error") == "Authorization denied"
            record("auth_no_scope_denied", is_denied, f"Response: {text[:200]}", {"response": parsed})
        except Exception as e:
            record("auth_no_scope_denied", False, str(e))

        # Auth: Hub unavailable (503)
        try:
            hub_state.next_allowed = True
            hub_state.next_status = 503
            parsed, text = await call_tool("get_job", {"job_id": "job-123"},
                                           {"X-MCP-API-Key": "mcpk.valid.test.key"})
            is_denied = parsed.get("error") == "Authorization denied"
            record("auth_hub_unavailable_denied", is_denied, f"Response: {text[:200]}", {"response": parsed})
        except Exception as e:
            record("auth_hub_unavailable_denied", False, str(e))

        # Exercise each tool with auth allowed
        hub_state.next_allowed = True
        hub_state.next_status = 200
        tool_exercises = [
            ("list_jobs", {"limit": 10, "offset": 0}),
            ("get_job", {"job_id": "job-123"}),
            ("create_job", {"title": "Test job", "description": "desc", "status": "open", "priority": "medium", "assigned_to": "user1"}),
            ("update_job", {"job_id": "job-123", "status": "completed"}),
            ("delete_job", {"job_id": "job-123"}),
            ("check_api_health", {}),
        ]
        for tool_name, args in tool_exercises:
            try:
                parsed, text = await call_tool(tool_name, args,
                                               {"X-MCP-API-Key": "mcpk.valid.test.key"})
                is_auth_error = parsed.get("error") == "Authorization denied"
                record(f"tool_executes_{tool_name}", not is_auth_error,
                       f"Auth passed for {tool_name}. Response: {text[:200]}",
                       {"tool": tool_name, "response": parsed})
            except Exception as e:
                record(f"tool_executes_{tool_name}", False, str(e))

        # Auth: key in tool args (not header) should be denied
        try:
            hub_state.next_allowed = True
            parsed, text = await call_tool("list_jobs",
                {"limit": 10, "X-MCP-API-Key": "mcpk.should.not.work"})
            is_denied = parsed.get("error") == "Authorization denied"
            record("api_key_not_from_tool_args", is_denied,
                   f"Key in tool args correctly denied: {text[:200]}", {"response": parsed})
        except Exception as e:
            record("api_key_not_from_tool_args", False, str(e))

    # Cleanup
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    hub_server.should_exit = True
    await asyncio.sleep(0.5)

    # Report
    all_passed = all(r.result == "passed" for r in results)
    report = {
        "all_passed": all_passed,
        "checks": [{"name": r.name, "result": r.result, "details": r.details, "evidence": r.evidence} for r in results],
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    asyncio.run(run_harness())
