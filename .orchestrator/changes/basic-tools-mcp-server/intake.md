# Intake: Basic Tools MCP Server

## User Request
Build a Python MCP Server with 10 basic, general-purpose tools.

## Requirements

### Tools (10 total)
1. **echo(message)** — Return the same message back.
2. **get_current_time(timezone?)** — Return current date/time with optional timezone.
3. **generate_uuid()** — Return a new UUID.
4. **calculate(expression)** — Safely evaluate basic arithmetic only. No unsafe eval.
5. **convert_temperature(value, fromUnit, toUnit)** — Support Celsius, Fahrenheit, Kelvin.
6. **text_summary(text, maxLength?)** — Return shortened/truncated summary.
7. **count_words(text)** — Return word count, character count, line count.
8. **validate_email(email)** — Return whether email format looks valid.
9. **encode_base64(text)** — Return base64-encoded text.
10. **decode_base64(value)** — Return decoded text, handle invalid input cleanly.

### Response Format
- Structured JSON responses from all tools
- Clean error handling
- No unsafe operations (especially for `calculate`)

### Transport
- `streamable-http` is the required public contract
- MCP Hub authorization required (per profile policy)

### Runtime
- Single MCP server exposing all 10 tools
- Python/FastMCP preferred
- One runtime entrypoint

## Environment
- Target repo: `https://github.com/krapsai/Test-MCP-Server-4`
- Default branch: `main`
- Protected branches: `main`, `master`, `develop`, `dev`, `production`, `prod`, `Staging`, `deploy/Staging`, `release/*`
- Task branch: `task/basic-tools-mcp-server`

## Release/CI
- Promotion to `Staging` and `deploy/Staging` required after QC passes
- Remote publish required
