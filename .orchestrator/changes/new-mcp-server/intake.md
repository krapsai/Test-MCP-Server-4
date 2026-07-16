# Intake: New MCP Server

## Original Request
> "Tạo repo mới được không" / "Thực hiện trên krapsai/Test-MCP-Server-4. Xóa toàn bộ hiện có và thực hiện mới hoàn toàn một mcp-server mới"

## Clarified Requirements
- Use existing repo `krapsai/Test-MCP-Server-4` (GitHub, private)
- Clear ALL existing content
- Build a brand new MCP server from scratch
- User wants a generic MCP server with tools (no specific domain mentioned)
- Language: Vietnamese communication

## Design Decisions
- Use Python + FastMCP (default stack)
- Transport: `streamable-http` (required)
- MCP Hub authorization: required for public streamable-http
- Tools: generic utility tools (echo, uuid, time, calculate, etc.) since no specific domain was requested
- Single server runtime entrypoint

## Transport Constraints
- `streamable-http` is the required public contract

## Release/CI
- Implied: need promotion to Staging and deploy/Staging after QC passes

## Target Repo
- Remote: https://github.com/krapsai/Test-MCP-Server-4.git
- Provider: GitHub
- Protected branches: main, master, develop, dev, production, prod, Staging, deploy/Staging, release/*
