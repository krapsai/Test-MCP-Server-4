# House Jobs MCP Server

MCP server for managing House Jobs through the House Jobs REST API. Exposed over `streamable-http` with MCP Hub authorization enforcement on every tool call.

## Quick Start

```bash
# Install dependencies
uv sync

# Copy and configure environment variables
cp .env.example .env
# Edit .env with your actual credentials

# Run the server
uv run mcp-gateway
```

The server binds to `0.0.0.0:8000` by default (configurable via `MCP_HOST` and `MCP_PORT`).

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `HOUSE_JOBS_API_URL` | Yes | — | Base URL of the House Jobs REST API |
| `HOUSE_JOBS_AUTH_MODE` | Yes | `dev` | `prod` for OAuth m2m, `dev` for username/password login |
| `HOUSE_JOBS_AUTH_URL` | Yes (prod) | — | Auth server URL for OAuth client credentials |
| `HOUSE_JOBS_CLIENT_ID` | Yes (prod) | — | OAuth client ID |
| `HOUSE_JOBS_CLIENT_SECRET` | Yes (prod) | — | OAuth client secret |
| `HOUSE_JOBS_DEV_USERNAME` | Yes (dev) | — | Dev login username |
| `HOUSE_JOBS_DEV_PASSWORD` | Yes (dev) | — | Dev login password |
| `HOUSE_JOBS_REQUEST_TIMEOUT_SECONDS` | No | `30` | HTTP request timeout in seconds |
| `MCP_HUB_URL` | Yes | — | MCP Hub base URL for introspection |
| `MCP_SERVER_KEY` | Yes | — | Server key registered in MCP Hub |
| `MCP_RUNTIME_SECRET` | Yes | — | `mcpsrv...` runtime secret for Hub introspection |
| `MCP_HUB_TIMEOUT_SECONDS` | No | `3` | Timeout for MCP Hub introspection calls |
| `MCP_HOST` | No | `0.0.0.0` | Host to bind the streamable-http server |
| `MCP_PORT` | No | `8000` | Port to bind the streamable-http server |

## MCP Hub Authorization

This server enforces MCP Hub authorization on every tool call. Clients must present a valid API key issued by MCP Hub.

### Client Key Header

Send your MCP Hub client key (`mcpk...`) on every request:

```
X-MCP-API-Key: mcpk.your_client_key
```

Fallback header:

```
Authorization: Bearer mcpk.your_client_key
```

### Fail-Closed Behavior

The server calls MCP Hub (`POST /api/authz/introspect`) before executing every tool. If the Hub:
- Returns `allowed: false`
- Returns a non-2xx status code
- Times out or is unreachable
- Returns malformed JSON

...the tool is **denied** and the tool implementation is **not executed**.

### Getting Keys

- **Client key (`mcpk...`)**: Obtain from MCP Hub for your MCP client application.
- **Runtime secret (`mcpsrv...`)**: Obtain from MCP Hub for your server deployment.

## Runtime Entrypoint

```bash
uv run mcp-gateway
```

This starts the FastMCP server with `streamable-http` transport on `/mcp`.

## MCP Client Configuration

Connect via `streamable-http`:

```json
{
  "transport": "streamable-http",
  "url": "http://localhost:8000/mcp",
  "headers": {
    "X-MCP-API-Key": "mcpk.your_client_key"
  }
}
```

## Tools

### 1. `list_jobs`

List all house jobs with optional pagination.

**Input:**
- `limit` (int, default 20, 1-100): Maximum number of jobs to return
- `offset` (int, default 0): Number of jobs to skip

**Annotations:** readOnlyHint=true, destructiveHint=false

**Example:**
```json
{"limit": 10, "offset": 0}
```

### 2. `get_job`

View detailed information for a single house job.

**Input:**
- `job_id` (string): Unique identifier of the job

**Annotations:** readOnlyHint=true, destructiveHint=false

**Example:**
```json
{"job_id": "job-abc123"}
```

### 3. `create_job`

Create a new house job.

**Input:**
- `title` (string, required): Title/description of the job
- `description` (string, default ""): Detailed description
- `status` (string, default "open"): Initial status
- `priority` (string, default "medium"): Priority level
- `assigned_to` (string, default ""): Assignee user ID or name

**Annotations:** destructiveHint=true

**Example:**
```json
{"title": "Fix leaky faucet", "description": "Kitchen faucet dripping", "priority": "high"}
```

### 4. `update_job`

Update editable fields of an existing house job.

**Input:**
- `job_id` (string, required): Job identifier
- `title` (string, optional): New title
- `description` (string, optional): New description
- `status` (string, optional): New status
- `priority` (string, optional): New priority
- `assigned_to` (string, optional): New assignee

**Annotations:** destructiveHint=true

**Example:**
```json
{"job_id": "job-abc123", "status": "completed"}
```

### 5. `delete_job`

Delete a house job.

**Input:**
- `job_id` (string): Unique identifier of the job to delete

**Annotations:** destructiveHint=true

**Example:**
```json
{"job_id": "job-abc123"}
```

### 6. `check_api_health`

Check the availability and health of the House Jobs REST API.

**Input:** None

**Annotations:** readOnlyHint=true, destructiveHint=false

**Example:**
```json
{}
```

## Validation

```bash
# Syntax check
python -m py_compile server/main.py server/client.py server/mcp_hub_auth.py

# Run tests
python -m pytest tests/ -v
```
