# Research Notes — House Jobs MCP Server

## Key Findings

### FastMCP streamable-http path configuration
- `mount_path` is **ignored** for streamable-http transport in FastMCP v1.28.0+
- Must use `streamable_http_path` parameter on the `FastMCP()` constructor instead
- Default path is `/mcp` which matches the plan's endpoint specification
- Reference: `mcp-builder/references/fastmcp_streamable_http_path.md`

### MCP Hub Authorization
- Required for all public streamable-http runtimes
- Client sends `X-MCP-API-Key` header with `mcpk...` prefixed key
- Runtime calls `POST /api/authz/introspect` on MCP Hub before every tool execution
- Fail-closed: any Hub error, timeout, or non-2xx = denied
- Auth helper at `mcp-builder/reference/python_mcp_hub_auth.py` is copy-ready
- Contract test at `mcp-builder/reference/python_test_mcp_hub_auth_contract.py` is copy-ready

### REST API Client Pattern
- Dual auth modes: prod (OAuth client credentials) and dev (username/password login)
- Token caching in memory with `time.time()`-based expiry
- 401 retry exactly once (not a loop)
- Dev login returns `accessToken` (camelCase), prod OAuth returns `access_token` (snake_case)
- Pattern documented in `mcp-builder/references/python_rest_api_client.md`

### House Jobs REST API Schema
- **Unknown** — no API docs available in the intake or repo
- Plan uses conventional REST patterns as defaults:
  - `GET /api/jobs` — list jobs (with optional limit/offset pagination)
  - `GET /api/jobs/{id}` — get job details
  - `POST /api/jobs` — create job
  - `PATCH /api/jobs/{id}` — update job
  - `DELETE /api/jobs/{id}` — delete job
  - `GET /api/health` or `GET /api/jobs` — health check
- Coding worker should validate against actual API and adjust schemas/paths

### Repo State
- Fresh initial commit only (`.gitattributes`)
- Greenfield implementation — no existing code to preserve
- No CI workflow files exist
- Protected branches: main, master, develop, dev, production, prod, Staging, deploy/Staging, release/*
- Working branch: `task/house-jobs-mcp` (not yet pushed to remote)
