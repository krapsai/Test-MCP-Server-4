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
| `PPTX_DEFAULT_OUTPUT_DIR` | No | `./pptx_projects` | Default directory for PowerPoint project folders |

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

### House Jobs Tools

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

### General-Purpose Tools

### 7. `echo`

Return the input message unchanged.

**Input:**
- `message` (string, required): Message to echo back

**Annotations:** readOnlyHint=true, idempotentHint=true

**Example:**
```json
{"message": "Hello world"}
```
**Result:** `{"echoed_message": "Hello world"}`

### 8. `get_current_time`

Return current date and time with optional timezone support.

**Input:**
- `timezone` (string, optional): IANA timezone name (e.g., "America/New_York"). Defaults to UTC.

**Annotations:** readOnlyHint=true

**Example:**
```json
{"timezone": "America/New_York"}
```
**Result:** `{"datetime": "2025-06-30T12:00:00+0000", "timezone": "America/New_York", "timestamp": 1719734400.0}`

### 9. `generate_uuid`

Generate a new UUID4 string.

**Input:** None

**Annotations:** readOnlyHint=true

**Example:**
```json
{}
```
**Result:** `{"uuid": "550e8400-e29b-41d4-a716-446655440000"}`

### 10. `calculate`

Safely evaluate a basic arithmetic expression. Uses AST parsing — no eval/exec on raw input.

**Input:**
- `expression` (string, required): Arithmetic expression (e.g., "2 + 3 * 4"). Supports numbers, +, -, *, /, **, and parentheses.

**Annotations:** readOnlyHint=true, idempotentHint=true

**Example:**
```json
{"expression": "(2 + 3) * 4"}
```
**Result:** `{"expression": "(2 + 3) * 4", "result": 20}`

### 11. `convert_temperature`

Convert a temperature value between Celsius, Fahrenheit, and Kelvin.

**Input:**
- `value` (float, required): Temperature value to convert
- `fromUnit` (string, required): Source unit: 'C', 'F', or 'K' (case-insensitive)
- `toUnit` (string, required): Target unit: 'C', 'F', or 'K' (case-insensitive)

**Annotations:** readOnlyHint=true, idempotentHint=true

**Example:**
```json
{"value": 100, "fromUnit": "C", "toUnit": "F"}
```
**Result:** `{"value": 212.0, "fromUnit": "C", "toUnit": "F", "formula": "(100°F - 32) × 5/9 = ..."}`

### 12. `text_summary`

Return a truncated/shortened version of input text.

**Input:**
- `text` (string, required): Text to summarize
- `maxLength` (int, default 200): Maximum length of summary

**Annotations:** readOnlyHint=true, idempotentHint=true

**Example:**
```json
{"text": "This is a very long text that exceeds the maximum length...", "maxLength": 20}
```
**Result:** `{"summary": "This is a very long...", "original_length": 56, "truncated_length": 23}`

### 13. `count_words`

Count words, characters, lines, and sentences in input text.

**Input:**
- `text` (string, required): Text to analyze

**Annotations:** readOnlyHint=true, idempotentHint=true

**Example:**
```json
{"text": "Hello world.\nHow are you?"}
```
**Result:** `{"words": 5, "characters": 24, "lines": 2, "sentences": 2}`

### 14. `validate_email`

Validate email address format using regex.

**Input:**
- `email` (string, required): Email address to validate

**Annotations:** readOnlyHint=true, idempotentHint=true

**Example:**
```json
{"email": "user@example.com"}
```
**Result:** `{"valid": true, "email": "user@example.com", "message": "Valid email format"}`

### 15. `encode_base64`

Base64-encode a text string.

**Input:**
- `text` (string, required): Text to encode

**Annotations:** readOnlyHint=true, idempotentHint=true

**Example:**
```json
{"text": "hello"}
```
**Result:** `{"encoded": "aGVsbG8=", "input_length": 5}`

### 16. `decode_base64`

Base64-decode a value with clean error handling.

**Input:**
- `value` (string, required): Base64-encoded string to decode

**Annotations:** readOnlyHint=true, idempotentHint=true

**Example:**
```json
{"value": "aGVsbG8="}
```
**Result:** `{"decoded": "hello", "output_length": 5}`

### PowerPoint Creation Tools

These tools wrap the [ppt-master](https://github.com/hugohe3/ppt-master) engine to create PowerPoint presentations programmatically.

### 17. `pptx_create_project`

Create a new PowerPoint project directory with the standard folder structure.

**Input:**
- `project_name` (string, required): Name of the project
- `output_dir` (string, optional): Directory for project folders (default: `PPTX_DEFAULT_OUTPUT_DIR`)
- `slide_format` (string, default `16x9`): Canvas format (`16x9`, `4x3`, `1080p`, `a4`, `1080x1920`)

**Annotations:** destructiveHint=false

**Example:**
```json
{"project_name": "Q1_Review", "slide_format": "16x9"}
```
**Result:** `{"status": "created", "project_name": "Q1_Review", "project_path": "./pptx_projects/Q1_Review", "canvas_format": "ppt169"}`

### 18. `pptx_import_sources`

Import source files into an existing project's `sources/` directory.

**Input:**
- `project_name` (string, required): Project name (prefix-matched)
- `sources` (array of strings, required): File/directory paths to import
- `output_dir` (string, optional): Base directory for projects

**Annotations:** destructiveHint=false

**Example:**
```json
{"project_name": "Q1_Review", "sources": ["/path/to/slides.md", "/path/to/images/"]}
```

### 19. `pptx_read_file`

Read a file from within a project directory. Path traversal is blocked.

**Input:**
- `project_name` (string, required): Project name
- `file_path` (string, required): Path relative to project directory
- `output_dir` (string, optional): Base directory for projects

**Annotations:** readOnlyHint=true, idempotentHint=true

**Example:**
```json
{"project_name": "Q1_Review", "file_path": "design_spec.md"}
```

### 20. `pptx_save_design_spec`

Save a design specification file to the project.

**Input:**
- `project_name` (string, required): Project name
- `content` (string, required): Design spec content
- `format` (string, default `markdown`): `markdown` or `text`
- `output_dir` (string, optional): Base directory for projects

**Annotations:** idempotentHint=true

**Example:**
```json
{"project_name": "Q1_Review", "content": "# Q1 Review\n\n## Agenda\n- Financial results\n- Product updates"}
```

### 21. `pptx_save_speaker_notes`

Save speaker notes to the project's `notes/total.md` file.

**Input:**
- `project_name` (string, required): Project name
- `content` (string, required): Speaker notes in markdown
- `output_dir` (string, optional): Base directory for projects

**Annotations:** idempotentHint=true

**Example:**
```json
{"project_name": "Q1_Review", "content": "## Slide 1\nWelcome to the Q1 review...\n\n## Slide 2\nLet's look at the financials..."}
```

### 22. `pptx_save_svg_slides`

Save SVG slide content files to the project's `svg_output/` directory.

**Input:**
- `project_name` (string, required): Project name
- `slides` (array of objects, required): Each with `slide_number` (int) and `svg_content` (string)
- `output_dir` (string, optional): Base directory for projects

**Annotations:** destructiveHint=false

**Example:**
```json
{"project_name": "Q1_Review", "slides": [{"slide_number": 1, "svg_content": "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1920 1080'>...</svg>"}]}
```

### 23. `pptx_compile`

Compile the project into a final `.pptx` file. Runs SVG finalization, speaker notes splitting, and SVG-to-PPTX conversion.

**Input:**
- `project_name` (string, required): Project name
- `output_dir` (string, optional): Base directory for projects
- `output_filename` (string, optional): Custom output filename stem

**Annotations:** destructiveHint=false

**Example:**
```json
{"project_name": "Q1_Review", "output_filename": "Q1_Review_Final"}
```
**Result:** `{"status": "compiled", "output_file": "./pptx_projects/Q1_Review/exports/Q1_Review_Final.pptx", "slide_count": 3, "canvas_format": "ppt169"}`

## Validation

```bash
# Syntax check
python -m py_compile server/main.py server/client.py server/mcp_hub_auth.py

# Run tests
python -m pytest tests/ -v
```
