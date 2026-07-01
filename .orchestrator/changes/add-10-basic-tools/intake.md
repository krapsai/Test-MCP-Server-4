# Intake: Add 10 Basic General-Purpose Tools

## Original Request

Build 10 basic MCP tools and add them to the existing MCP server (do not replace existing tools):

1. `echo(message)` — Return the same message back
2. `get_current_time(timezone?)` — Return current date/time with optional timezone
3. `generate_uuid()` — Return a new UUID
4. `calculate(expression)` — Safely evaluate basic arithmetic (no unsafe eval)
5. `convert_temperature(value, fromUnit, toUnit)` — Support C, F, K
6. `text_summary(text, maxLength?)` — Shortened/truncated summary
7. `count_words(text)` — Word count, char count, line count
8. `validate_email(email)` — Email format validation
9. `encode_base64(text)` — Base64 encode
10. `decode_base64(value)` — Base64 decode with clean error handling

## Requirements

- Return structured JSON responses
- Handle errors cleanly
- Avoid unsafe operations
- Do NOT replace the existing House Jobs MCP server — expand it
- All tools must enforce MCP Hub authorization via `run_mcp_hub_authorized`
- Transport: `streamable-http` (required public contract)

## Repo Context

- Target repo: `https://github.com/krapsai/Test-MCP-Server-4.git`
- Current branch: `task/add-10-basic-tools`
- Protected branches: `main`, `master`, `develop`, `dev`, `production`, `prod`, `Staging`, `deploy/Staging`, `release/*`
- Existing server: `server/main.py` with 6 House Jobs tools + MCP Hub auth
- Existing auth: `server/mcp_hub_auth.py`
- Existing tests: `tests/test_tools.py`, `tests/test_mcp_hub_auth.py`, `tests/test_client.py`

## Promotion

- Promotion branches: `Staging`, `deploy/Staging`
- Remote publish required: yes
