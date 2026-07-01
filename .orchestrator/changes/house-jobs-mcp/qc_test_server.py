#!/usr/bin/env python3
"""Quick test: start the server in a subprocess and verify it's listening."""
import subprocess, sys, time, os, httpx

env = os.environ.copy()
env["MCP_HUB_URL"] = "http://127.0.0.1:19999"
env["MCP_SERVER_KEY"] = "test"
env["MCP_RUNTIME_SECRET"] = "***"
env["MCP_HOST"] = "127.0.0.1"
env["MCP_PORT"] = "18770"
env["HOUSE_JOBS_API_URL"] = "http://127.0.0.1:19999"
env["HOUSE_JOBS_AUTH_MODE"] = "***"
env["HOUSE_JOBS_DEV_USERNAME"] = "test"
env["HOUSE_JOBS_DEV_PASSWORD"] = "***"

p = subprocess.Popen(
    [sys.executable, "-m", "server.main"],
    env=env,
    cwd="/opt/data/profiles/mcp-builder-slack/workspace/server",
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
)

# Wait up to 10 seconds for the port to open
for i in range(20):
    time.sleep(0.5)
    try:
        r = httpx.post(
            "http://127.0.0.1:18770/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
            headers={"Accept": "application/json, text/event-stream"},
            timeout=3,
        )
        print(f"SUCCESS after {i*0.5}s: status={r.status_code}")
        print(f"Body: {r.text[:500]}")
        break
    except httpx.ConnectError:
        print(f"  still waiting ({i*0.5}s)...")
    except Exception as e:
        print(f"  error: {e}")
        break
else:
    print("TIMEOUT — port never opened")
    stdout, stderr = p.communicate(timeout=2)
    print(f"STDOUT: {stdout.decode()[:500]}")
    print(f"STDERR: {stderr.decode()[:500]}")

p.terminate()
try:
    p.wait(timeout=3)
except:
    p.kill()
