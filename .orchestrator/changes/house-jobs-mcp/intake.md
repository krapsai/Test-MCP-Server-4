# Intake: House Jobs MCP Server

## Original Request

Build a Python MCP Server for managing House Jobs through the existing House Jobs REST API.

The server should provide MCP tools for common House Job operations such as listing jobs, viewing details, creating jobs, updating editable fields, deleting jobs, and checking API availability.

## Clarified Requirements

- **Stack**: Python + FastMCP (mcp SDK)
- **Transport**: `streamable-http` (required public contract)
- **Data source**: House Jobs REST API only (no direct database access)
- **Tools**:
  - List jobs
  - View job details
  - Create jobs
  - Update editable job fields
  - Delete jobs
  - Check API availability (health/ping)
- **Authentication**:
  - Dual auth modes: production m2m (OAuth client credentials) and local dev (login endpoint)
  - Token caching in memory with expiry-aware refresh
  - Graceful handling of expired/invalid tokens (401 retry once)
- **Configuration**: All from environment variables — no hardcoded secrets, tokens, credentials, or environment-specific values
- **HTTP client**: httpx with explicit timeouts (configurable via env)
- **Input validation**: Pydantic/typed schemas on tool inputs
- **Response format**: Structured JSON responses
- **Destructive operations**: Marked with `destructiveHint` in MCP metadata
- **MCP Hub authorization**: Required for public `streamable-http` runtime

## Repo

- **Target**: `https://github.com/krapsai/Test-MCP-Server-4.git`
- **Provider**: GitHub
- **Default branch**: `main`
- **Task branch**: `task/house-jobs-mcp`

## Protected Branch Policy

Protected: `main`, `master`, `develop`, `dev`, `production`, `prod`, `Staging`, `deploy/Staging`, `release/*`

## Promotion

- After QC passes, promote to `Staging` and `deploy/Staging`
- Push task branch + promotion branches to remote
- Verify remote refs exist
- Delete task branch after promotion

## Transport

- `streamable-http` is the required public contract
- MCP Hub authorization is mandatory: client `mcpk...` key, runtime `mcpsrv...` secret, fail-closed

## Scope

- Single MCP server exposing House Job management tools
- One runtime entrypoint
- No multi-server registry needed
