# Utility MCP Server

A Python MCP (Model Context Protocol) server built with FastMCP, providing 10 general-purpose utility tools. Exposed over `streamable-http` transport with MCP Hub authorization.

## Prerequisites

- Python 3.10+
- pip or uv

## Installation

```bash
# Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -e ".[dev]"
```

## Configuration

Copy `.env.example` to `.env` and fill in the required values:

```bash
cp .env.example .env
```

### Environment Variables

| Variable | Required | Description |
|---|---|---|
| `MCP_HUB_URL` | Yes | MCP Hub introspection endpoint URL |
| `MCP_SERVER_KEY` | Yes | Server key registered in MCP Hub (starts with `mcpsrv...`) |
| `MCP_RUNTIME_SECRET` | Yes | Runtime secret for signing requests |
| `MCP_HUB_TIMEOUT_SECONDS` | No | Timeout for Hub introspection calls (default: 3) |
| `PORT` | No | HTTP server port (default: 8000) |

## Running the Server

```bash
python -m server.main
```

Or directly:

```bash
uvicorn server.main:mcp --host 0.0.0.0 --port ${PORT:-8000}
```

## MCP Hub Authorization

This server requires MCP Hub authorization before any tool can execute.

### Client Setup

Clients must include the `X-MCP-API-Key` header with a valid client API key (`mcpk...`) in every request.

### Authorization Flow

1. Server receives a request with `X-MCP-API-Key` header
2. Server sends an introspection request to `MCP_HUB_URL` with its server key and runtime secret
3. If the Hub returns `allowed=true`, the tool executes
4. If the Hub returns `allowed=false`, or if the Hub is unreachable, or if any required env var is missing — the tool is **denied** (fail-closed)

### Fail-Closed Behavior

The server denies all tool calls when:
- `MCP_HUB_URL`, `MCP_SERVER_KEY`, or `MCP_RUNTIME_SECRET` are not set
- The client key is missing or invalid
- The MCP Hub is unreachable or returns a non-2xx response
- The Hub returns `allowed=false`

## Registered Tools

| Tool | Description |
|---|---|
| `echo` | Echo text with optional prefix, suffix, and case transformation |
| `get_current_time` | Get current date/time in any IANA timezone and format |
| `generate_uuid` | Generate UUIDs (versions 1, 3, 4, 5) |
| `calculate` | Perform arithmetic: add, subtract, multiply, divide, power, modulo, floor_divide |
| `convert_temperature` | Convert between Celsius, Fahrenheit, and Kelvin |
| `text_summary` | Summarize text with configurable length and strategy |
| `count_words` | Count words, characters, sentences, and paragraphs |
| `validate_email` | Validate email format with optional DNS MX record check |
| `encode_base64` | Encode text to Base64 |
| `decode_base64` | Decode Base64 to text |

### Tool Input Schemas

#### `echo`
- `message` (string, required): Text to echo back
- `prefix` (string, default: ""): String to prepend
- `suffix` (string, default: ""): String to append
- `transform` (string, default: "none"): Case transformation — "none", "upper", "lower", "title", "capitalize"

#### `get_current_time`
- `timezone` (string, default: "UTC"): IANA timezone name (e.g., "America/New_York", "Asia/Tokyo")
- `format` (string, default: "iso"): Output format — "iso", "unix", "human", "custom"
- `custom_format` (string, default: "%Y-%m-%d %H:%M:%S"): strftime format for custom mode

#### `generate_uuid`
- `version` (integer, default: 4): UUID version — 1, 3, 4, or 5
- `count` (integer, default: 1): Number of UUIDs to generate (1–100)
- `uppercase` (boolean, default: false): Return uppercase hex

#### `calculate`
- `operation` (string, required): "add", "subtract", "multiply", "divide", "power", "modulo", "floor_divide"
- `a` (number, required): First operand
- `b` (number, required): Second operand

#### `convert_temperature`
- `value` (number, required): Temperature value
- `from_unit` (string, required): "celsius", "fahrenheit", or "kelvin"
- `to_unit` (string, required): "celsius", "fahrenheit", or "kelvin"

#### `text_summary`
- `text` (string, required): Text to summarize
- `max_length` (integer, default: 200): Maximum summary length (10–5000)
- `strategy` (string, default: "truncate"): "truncate", "first_n_sentences", "first_n_words"

#### `count_words`
- `text` (string, required): Text to analyze
- `language` (string, default: "en"): "en", "vi", "zh", "ja"

#### `validate_email`
- `email` (string, required): Email address to validate
- `check_dns` (boolean, default: false): Check domain MX records

#### `encode_base64`
- `input` (string, required): Text to encode
- `encoding` (string, default: "utf-8"): Character encoding

#### `decode_base64`
- `input` (string, required): Base64-encoded string
- `encoding` (string, default: "utf-8"): Character encoding for decoded output

## Example Tool Calls

### Echo
```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "echo",
    "arguments": {
      "message": "Hello, World!",
      "prefix": ">> ",
      "transform": "upper"
    }
  }
}
```
Response: `">> HELLO, WORLD!"`

### Calculate
```json
{
  "jsonrpc": "2.0",
  "id": 2,
  "method": "tools/call",
  "params": {
    "name": "calculate",
    "arguments": {
      "operation": "multiply",
      "a": 6,
      "b": 7
    }
  }
}
```
Response: `{"operation": "multiply", "a": 6, "b": 7, "result": 42}`

### Get Current Time
```json
{
  "jsonrpc": "2.0",
  "id": 3,
  "method": "tools/call",
  "params": {
    "name": "get_current_time",
    "arguments": {
      "timezone": "Asia/Tokyo",
      "format": "human"
    }
  }
}
```
Response: `{"timestamp": "...", "timezone": "Asia/Tokyo", "formatted": "Thursday, July 16, 2026 at 09:00 AM JST"}`

## Validation Commands

```bash
# Syntax check
python -m py_compile server/main.py
python -m py_compile server/mcp_hub_auth.py

# Run tests
pytest tests/test_mcp_hub_auth_contract.py -v

# List registered tools
python -c "from server.main import mcp; print([t.name for t in mcp._tool_manager._tools.values()])"
```

## Project Structure

```
.
├── server/
│   ├── __init__.py
│   ├── main.py              # FastMCP server with 10 tools
│   └── mcp_hub_auth.py      # MCP Hub authorization helper
├── tests/
│   └── test_mcp_hub_auth_contract.py
├── pyproject.toml
├── .env.example
├── .gitignore
└── README.md
```

## Security Notes

- No secrets are hardcoded. All credentials come from environment variables.
- MCP Hub keys (`mcpk...`) are read from request headers only.
- MCP Server keys (`mcpsrv...`) are read from environment variables only.
- The server fails closed: any authorization failure denies the tool call.
- Tool inputs are validated via Pydantic schemas.
