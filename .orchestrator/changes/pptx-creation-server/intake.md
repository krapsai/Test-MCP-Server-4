# Intake: PowerPoint Creation MCP Server

## Original Request

Build a focused MCP server for creating editable PowerPoint presentations that wraps the existing open-source `hugohe3/ppt-master` presentation engine and exposes a compact set of MCP tools that allow an LLM agent to create presentations end to end.

Core workflow: source materials → structured slide plan → SVG slide layouts → editable `.pptx`

## Clarified Requirements

- **Expand existing `server/main.py`** — The current repo already has an MCP server (House Jobs + 10 basic tools). The new PowerPoint tools should be added to the existing server, coexisting with the current tools.
- **Vendor `hugohe3/ppt-master` engine scripts** — Clone or vendor the runnable tool scripts from the ppt-master repo into the project so the MCP server can call them locally.
- **Transport**: `streamable-http` is the required public contract.
- **MCP Hub authorization** required on every tool call (existing pattern in repo).
- **Language**: Python, using FastMCP SDK.
- **Single server** — one MCP server exposing all tools.

## Tool Categories Required

1. **Project Setup** (`pptx_create_project`) — Create a new presentation workspace via `project_manager.py init`
2. **Source Handling** (`pptx_import_sources`) — Import files/URLs via `project_manager.py import-sources`
3. **Workspace Reading** (`pptx_read_file`) — Safe file read within workspace
4. **Design Specification** (`pptx_save_design_spec`) — Save design spec JSON/markdown
5. **Speaker Notes** (`pptx_save_speaker_notes`) — Save total.md speaker notes
6. **SVG Slide Saving** (`pptx_save_svg_slides`) — Save SVG slide layouts
7. **PowerPoint Compilation** (`pptx_compile`) — Run finalize_svg, total_md_split, svg_to_pptx pipeline

## Engine Scripts to Vendor

From `hugohe3/ppt-master/skills/ppt-master/scripts/`:
- `project_manager.py` — Project init, source import, validation
- `project_utils.py` — Shared utilities
- `console_encoding.py` — UTF-8 stdio configuration
- `config.py` — Canvas format definitions
- `total_md_split.py` — Speaker notes splitting
- `finalize_svg.py` + `svg_finalize/` — SVG post-processing
- `svg_to_pptx.py` + `svg_to_pptx/` — SVG to PPTX conversion
- `source_to_md/` — Source format converters (pdf_to_md, doc_to_md, web_to_md, excel_to_md, ppt_to_md)
- Templates from `templates/layouts/` for slide layouts

## Release/CI

- Promotion to `Staging` and `deploy/Staging` required after QC passes.
- No CI workflow files currently exist in the repo.

## Protected Branch Policy

Protected: main, master, develop, dev, production, prod, Staging, deploy/Staging, release/*

## Target Repo

https://github.com/krapsai/Test-MCP-Server-4.git
