from __future__ import annotations

import ast
import base64
import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from mcp.server.fastmcp import Context, FastMCP
from pydantic import BaseModel, Field

from .client import HouseJobsClient
from .mcp_hub_auth import (
    McpHubAuthorizationError,
    run_mcp_hub_authorized,
)

# ------------------------------------------------------------------
# Server setup
# ------------------------------------------------------------------

_HOST = os.getenv("MCP_HOST", "0.0.0.0")
_PORT = int(os.getenv("MCP_PORT", "8000"))

mcp = FastMCP(
    "house_jobs_mcp",
    host=_HOST,
    port=_PORT,
    streamable_http_path="/mcp",
)

# ------------------------------------------------------------------
# Shared client (lazy-init singleton)
# ------------------------------------------------------------------

_client: HouseJobsClient | None = None


def _get_client() -> HouseJobsClient:
    global _client
    if _client is None:
        _client = HouseJobsClient()
    return _client


# ------------------------------------------------------------------
# Error handling
# ------------------------------------------------------------------


def _handle_api_error(e: Exception) -> str:
    import httpx

    if isinstance(e, httpx.HTTPStatusError):
        code = e.response.status_code
        if code == 401:
            return "Error: API authentication failed. Check HOUSE_JOBS_* credentials."
        if code == 403:
            return "Error: Permission denied. You don't have access to this resource."
        if code == 404:
            return "Error: Resource not found. Please check the ID is correct."
        if code == 422:
            return f"Error: Validation failed — {e.response.text}"
        if code == 429:
            return "Error: Rate limit exceeded. Please wait before making more requests."
        return f"Error: API request failed with status {code}"
    if isinstance(e, httpx.TimeoutException):
        return "Error: Request timed out. Please try again."
    return f"Error: Unexpected error occurred: {type(e).__name__}: {e}"


# ------------------------------------------------------------------
# Pydantic input models
# ------------------------------------------------------------------


class ListJobsInput(BaseModel):
    limit: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Maximum number of jobs to return (1-100)",
    )
    offset: int = Field(
        default=0,
        ge=0,
        description="Number of jobs to skip for pagination",
    )


class GetJobInput(BaseModel):
    job_id: str = Field(
        ...,
        min_length=1,
        description="Unique identifier of the job (e.g., 'job-abc123')",
    )


class CreateJobInput(BaseModel):
    title: str = Field(
        ...,
        min_length=1,
        description="Title/description of the job",
    )
    description: str = Field(
        default="",
        description="Detailed description of the job",
    )
    status: str = Field(
        default="open",
        description="Initial status of the job (e.g., 'open', 'in_progress', 'completed')",
    )
    priority: str = Field(
        default="medium",
        description="Priority level (e.g., 'low', 'medium', 'high', 'urgent')",
    )
    assigned_to: str = Field(
        default="",
        description="User ID or name to assign the job to",
    )


class UpdateJobInput(BaseModel):
    job_id: str = Field(
        ...,
        min_length=1,
        description="Unique identifier of the job to update",
    )
    title: str | None = Field(
        default=None,
        description="New title for the job",
    )
    description: str | None = Field(
        default=None,
        description="New description for the job",
    )
    status: str | None = Field(
        default=None,
        description="New status for the job",
    )
    priority: str | None = Field(
        default=None,
        description="New priority level",
    )
    assigned_to: str | None = Field(
        default=None,
        description="New assignee",
    )


class DeleteJobInput(BaseModel):
    job_id: str = Field(
        ...,
        min_length=1,
        description="Unique identifier of the job to delete",
    )


# ------------------------------------------------------------------
# Pydantic input models — 10 basic general-purpose tools
# ------------------------------------------------------------------


class EchoInput(BaseModel):
    message: str = Field(
        ...,
        min_length=1,
        description="Message to echo back",
    )


class GetCurrentTimeInput(BaseModel):
    timezone: str | None = Field(
        default=None,
        description="IANA timezone name (e.g., 'America/New_York'). Defaults to UTC.",
    )


class GenerateUuidInput(BaseModel):
    pass


class CalculateInput(BaseModel):
    expression: str = Field(
        ...,
        min_length=1,
        description="Arithmetic expression (e.g., '2 + 3 * 4'). Only numbers, +, -, *, /, **, parentheses allowed.",
    )


class ConvertTemperatureInput(BaseModel):
    value: float = Field(
        ...,
        description="Temperature value to convert",
    )
    fromUnit: str = Field(
        ...,
        min_length=1,
        max_length=1,
        description="Source unit: 'C', 'F', or 'K' (case-insensitive)",
    )
    toUnit: str = Field(
        ...,
        min_length=1,
        max_length=1,
        description="Target unit: 'C', 'F', or 'K' (case-insensitive)",
    )


class TextSummaryInput(BaseModel):
    text: str = Field(
        ...,
        min_length=1,
        description="Text to summarize",
    )
    maxLength: int = Field(
        default=200,
        ge=1,
        description="Maximum length of summary. Defaults to 200.",
    )


class CountWordsInput(BaseModel):
    text: str = Field(
        ...,
        min_length=1,
        description="Text to analyze",
    )


class ValidateEmailInput(BaseModel):
    email: str = Field(
        ...,
        min_length=1,
        description="Email address to validate",
    )


class EncodeBase64Input(BaseModel):
    text: str = Field(
        ...,
        min_length=1,
        description="Text to encode",
    )


class DecodeBase64Input(BaseModel):
    value: str = Field(
        ...,
        min_length=1,
        description="Base64-encoded string to decode",
    )


# ------------------------------------------------------------------
# Pydantic input models — PowerPoint creation tools
# ------------------------------------------------------------------


class PptxCreateProjectInput(BaseModel):
    project_name: str = Field(
        ...,
        min_length=1,
        description="Name of the PowerPoint project to create",
    )
    output_dir: str | None = Field(
        default=None,
        description="Directory where the project folder is created. Defaults to PPTX_DEFAULT_OUTPUT_DIR env var or './pptx_projects'.",
    )
    slide_format: str = Field(
        default="16x9",
        description="Slide canvas format. Common values: '16x9' (default), '4x3', '1080p', 'a4', '1080x1920'.",
    )


class PptxImportSourcesInput(BaseModel):
    project_name: str = Field(
        ...,
        min_length=1,
        description="Name of the project (used to find the project directory by prefix match)",
    )
    sources: list[str] = Field(
        ...,
        min_length=1,
        description="List of file paths, URLs, or directory paths to import as source materials",
    )
    output_dir: str | None = Field(
        default=None,
        description="Base directory where projects are stored. Defaults to PPTX_DEFAULT_OUTPUT_DIR env var or './pptx_projects'.",
    )


class PptxReadFileInput(BaseModel):
    project_name: str = Field(
        ...,
        min_length=1,
        description="Name of the project (used to find the project directory)",
    )
    file_path: str = Field(
        ...,
        min_length=1,
        description="Path to the file to read, relative to the project directory",
    )
    output_dir: str | None = Field(
        default=None,
        description="Base directory where projects are stored.",
    )


class PptxSaveDesignSpecInput(BaseModel):
    project_name: str = Field(
        ...,
        min_length=1,
        description="Name of the project",
    )
    content: str = Field(
        ...,
        min_length=1,
        description="Design specification content (markdown or text)",
    )
    format: str = Field(
        default="markdown",
        description="Format of the content: 'markdown' or 'text'",
    )
    output_dir: str | None = Field(
        default=None,
        description="Base directory where projects are stored.",
    )


class PptxSaveSpeakerNotesInput(BaseModel):
    project_name: str = Field(
        ...,
        min_length=1,
        description="Name of the project",
    )
    content: str = Field(
        ...,
        min_length=1,
        description="Speaker notes content in markdown format",
    )
    output_dir: str | None = Field(
        default=None,
        description="Base directory where projects are stored.",
    )


class SvgSlideEntry(BaseModel):
    slide_number: int = Field(
        ...,
        ge=1,
        description="Slide number (1-indexed, used for file naming)",
    )
    svg_content: str = Field(
        ...,
        min_length=1,
        description="Full SVG content for this slide",
    )


class PptxSaveSvgSlidesInput(BaseModel):
    project_name: str = Field(
        ...,
        min_length=1,
        description="Name of the project",
    )
    slides: list[SvgSlideEntry] = Field(
        ...,
        min_length=1,
        description="List of slides, each with slide_number and svg_content",
    )
    output_dir: str | None = Field(
        default=None,
        description="Base directory where projects are stored.",
    )


class PptxCompileInput(BaseModel):
    project_name: str = Field(
        ...,
        min_length=1,
        description="Name of the project to compile",
    )
    output_dir: str | None = Field(
        default=None,
        description="Base directory where projects are stored.",
    )
    output_filename: str | None = Field(
        default=None,
        description="Custom output filename (without extension). Defaults to auto-generated name.",
    )


# ------------------------------------------------------------------
# Tool implementation functions (private, no MCP Hub auth here)
# ------------------------------------------------------------------


async def _list_jobs_impl(params: ListJobsInput) -> str:
    client = _get_client()
    try:
        data = await client.get(
            "/api/jobs",
            params={"limit": params.limit, "offset": params.offset},
        )
        return json.dumps(data, indent=2)
    except Exception as e:
        return _handle_api_error(e)


async def _get_job_impl(params: GetJobInput) -> str:
    client = _get_client()
    try:
        data = await client.get(f"/api/jobs/{params.job_id}")
        return json.dumps(data, indent=2)
    except Exception as e:
        return _handle_api_error(e)


async def _create_job_impl(params: CreateJobInput) -> str:
    client = _get_client()
    try:
        payload: dict[str, Any] = {
            "title": params.title,
            "description": params.description,
            "status": params.status,
            "priority": params.priority,
        }
        if params.assigned_to:
            payload["assigned_to"] = params.assigned_to
        data = await client.post("/api/jobs", json=payload)
        return json.dumps(data, indent=2)
    except Exception as e:
        return _handle_api_error(e)


async def _update_job_impl(params: UpdateJobInput) -> str:
    client = _get_client()
    try:
        payload: dict[str, Any] = {}
        if params.title is not None:
            payload["title"] = params.title
        if params.description is not None:
            payload["description"] = params.description
        if params.status is not None:
            payload["status"] = params.status
        if params.priority is not None:
            payload["priority"] = params.priority
        if params.assigned_to is not None:
            payload["assigned_to"] = params.assigned_to
        data = await client.patch(f"/api/jobs/{params.job_id}", json=payload)
        return json.dumps(data, indent=2)
    except Exception as e:
        return _handle_api_error(e)


async def _delete_job_impl(params: DeleteJobInput) -> str:
    client = _get_client()
    try:
        data = await client.delete(f"/api/jobs/{params.job_id}")
        return json.dumps(data, indent=2)
    except Exception as e:
        return _handle_api_error(e)


async def _check_api_health_impl() -> str:
    start = time.monotonic()
    client = _get_client()
    try:
        await client.get("/api/health")
        elapsed_ms = round((time.monotonic() - start) * 1000)
        return json.dumps(
            {
                "status": "healthy",
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "latency_ms": elapsed_ms,
            },
            indent=2,
        )
    except Exception:
        elapsed_ms = round((time.monotonic() - start) * 1000)
        return json.dumps(
            {
                "status": "unhealthy",
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "latency_ms": elapsed_ms,
            },
            indent=2,
        )


# ------------------------------------------------------------------
# Tool implementation functions — 10 basic general-purpose tools
# ------------------------------------------------------------------


def _echo_impl(params: EchoInput) -> str:
    return json.dumps({"echoed_message": params.message}, indent=2)


def _get_current_time_impl(params: GetCurrentTimeInput) -> str:
    try:
        tz = ZoneInfo(params.timezone) if params.timezone else ZoneInfo("UTC")
    except (ZoneInfoNotFoundError, KeyError):
        tz = ZoneInfo("UTC")
    now = time.time()
    dt = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.gmtime(now))
    return json.dumps(
        {
            "datetime": dt,
            "timezone": tz.key,
            "timestamp": now,
        },
        indent=2,
    )


def _generate_uuid_impl(_: GenerateUuidInput) -> str:
    return json.dumps({"uuid": str(uuid.uuid4())}, indent=2)


def _calculate_impl(params: CalculateInput) -> str:
    _ALLOWED_NODES = frozenset({
        ast.Expression, ast.Constant, ast.BinOp, ast.UnaryOp,
        ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.USub, ast.UAdd,
    })
    try:
        tree = ast.parse(params.expression, mode="eval")
    except SyntaxError:
        return json.dumps({"error": "Invalid expression", "expression": params.expression}, indent=2)

    def _check(node: ast.AST) -> None:
        if type(node) not in _ALLOWED_NODES:
            raise ValueError(f"Disallowed node: {type(node).__name__}")
        for child in ast.iter_child_nodes(node):
            _check(child)

    try:
        _check(tree)
    except ValueError:
        return json.dumps({"error": "Expression contains disallowed operations", "expression": params.expression}, indent=2)

    if isinstance(tree.body, ast.Constant) and isinstance(tree.body.value, (int, float)):
        result = tree.body.value
    else:
        result = eval(compile(tree, "<calculate>", "eval"))  # noqa: S307 — AST validated above

    return json.dumps({"expression": params.expression, "result": result}, indent=2)


def _convert_temperature_impl(params: ConvertTemperatureInput) -> str:
    from_u = params.fromUnit.upper()
    to_u = params.toUnit.upper()
    if from_u not in {"C", "F", "K"} or to_u not in {"C", "F", "K"}:
        return json.dumps(
            {"error": f"Invalid unit. Use 'C', 'F', or 'K'.", "fromUnit": params.fromUnit, "toUnit": params.toUnit},
            indent=2,
        )
    val = params.value
    # Kelvin minimum check
    if from_u == "K" and val < -273.15:
        return json.dumps(
            {"error": "Temperature below absolute zero.", "value": val, "fromUnit": from_u},
            indent=2,
        )

    # Convert to Celsius first
    if from_u == "F":
        celsius = (val - 32) * 5 / 9
    elif from_u == "K":
        celsius = val - 273.15
    else:
        celsius = val

    # Convert from Celsius to target
    if to_u == "F":
        result = celsius * 9 / 5 + 32
        formula = f"({val}°F - 32) × 5/9 = {round(celsius, 4)}°C → × 9/5 + 32"
    elif to_u == "K":
        result = celsius + 273.15
        formula = f"{val}°{'C' if from_u == 'C' else ''} → + 273.15"
    else:
        result = celsius
        formula = "same unit"

    return json.dumps(
        {"value": round(result, 4), "fromUnit": from_u, "toUnit": to_u, "formula": formula},
        indent=2,
    )


def _text_summary_impl(params: TextSummaryInput) -> str:
    text = params.text
    max_len = params.maxLength
    original_length = len(text)
    if len(text) <= max_len:
        return json.dumps(
            {"summary": text, "original_length": original_length, "truncated_length": len(text)},
            indent=2,
        )
    truncated = text[:max_len]
    # Try to break at word boundary
    last_space = truncated.rfind(" ")
    if last_space > max_len * 0.5:
        truncated = truncated[:last_space]
    truncated += "..."
    return json.dumps(
        {"summary": truncated, "original_length": original_length, "truncated_length": len(truncated)},
        indent=2,
    )


def _count_words_impl(params: CountWordsInput) -> str:
    text = params.text
    words = len(text.split())
    characters = len(text)
    lines = text.count("\n") + (1 if text else 0)
    sentences = len(re.split(r'[.!?]+', text)) - 1 if re.search(r'[.!?]', text) else 0
    return json.dumps(
        {"words": words, "characters": characters, "lines": lines, "sentences": sentences},
        indent=2,
    )


def _validate_email_impl(params: ValidateEmailInput) -> str:
    pattern = r'^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$'
    valid = bool(re.match(pattern, params.email))
    return json.dumps(
        {
            "valid": valid,
            "email": params.email,
            "message": "Valid email format" if valid else "Invalid email format",
        },
        indent=2,
    )


def _encode_base64_impl(params: EncodeBase64Input) -> str:
    encoded = base64.b64encode(params.text.encode("utf-8")).decode("ascii")
    return json.dumps(
        {"encoded": encoded, "input_length": len(params.text)},
        indent=2,
    )


def _decode_base64_impl(params: DecodeBase64Input) -> str:
    try:
        decoded = base64.b64decode(params.value, validate=True).decode("utf-8")
    except Exception as e:
        return json.dumps(
            {"error": f"Invalid base64 input: {e}", "value": params.value},
            indent=2,
        )
    return json.dumps(
        {"decoded": decoded, "output_length": len(decoded)},
        indent=2,
    )


# ------------------------------------------------------------------
# MCP tool definitions (MCP Hub auth enforced before each tool)
# ------------------------------------------------------------------


@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    }
)
async def list_jobs(
    params: ListJobsInput, ctx: Context
) -> str:
    """List all house jobs with optional pagination and filtering.

    Returns a JSON array of job objects with pagination metadata.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "list_jobs", _list_jobs_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    }
)
async def get_job(
    params: GetJobInput, ctx: Context
) -> str:
    """View detailed information for a single house job by ID.

    Returns the full job object including all fields.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "get_job", _get_job_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": False,
        "destructiveHint": True,
        "idempotentHint": False,
        "openWorldHint": True,
    }
)
async def create_job(
    params: CreateJobInput, ctx: Context
) -> str:
    """Create a new house job with required and optional fields.

    Returns the created job object with server-assigned ID.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "create_job", _create_job_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": False,
        "destructiveHint": True,
        "idempotentHint": False,
        "openWorldHint": True,
    }
)
async def update_job(
    params: UpdateJobInput, ctx: Context
) -> str:
    """Update editable fields of an existing house job.

    Only provided fields are updated; omitted fields remain unchanged.
    """
    try:
        return await run_mcp_hub_authorized(
            ctx, "update_job", _update_job_impl, params
        )
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": False,
        "destructiveHint": True,
        "idempotentHint": False,
        "openWorldHint": True,
    }
)
async def delete_job(
    params: DeleteJobInput, ctx: Context
) -> str:
    """Delete a house job by ID.

    Returns confirmation of deletion.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "delete_job", _delete_job_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    }
)
async def check_api_health(
    ctx: Context,
) -> str:
    """Check the availability and health of the House Jobs REST API.

    Returns structured health status with timestamp and latency.
    """
    try:
        return await run_mcp_hub_authorized(
            ctx, "check_api_health", _check_api_health_impl
        )
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


# ------------------------------------------------------------------
# MCP tool definitions — 10 basic general-purpose tools
# ------------------------------------------------------------------


@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }
)
async def echo(
    params: EchoInput, ctx: Context
) -> str:
    """Return the input message unchanged.

    Echoes back the exact message provided.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "echo", _echo_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": False,
    }
)
async def get_current_time(
    params: GetCurrentTimeInput, ctx: Context
) -> str:
    """Return current date and time with optional timezone support.

    Returns ISO 8601 datetime, timezone name, and Unix timestamp.
    Defaults to UTC if no timezone is specified.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "get_current_time", _get_current_time_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": False,
    }
)
async def generate_uuid(
    params: GenerateUuidInput, ctx: Context
) -> str:
    """Generate a new UUID4 string.

    Returns a unique identifier in standard UUID format.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "generate_uuid", _generate_uuid_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }
)
async def calculate(
    params: CalculateInput, ctx: Context
) -> str:
    """Safely evaluate a basic arithmetic expression.

    Supports numbers, +, -, *, /, **, and parentheses.
    Uses AST parsing — no eval/exec on raw input.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "calculate", _calculate_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }
)
async def convert_temperature(
    params: ConvertTemperatureInput, ctx: Context
) -> str:
    """Convert a temperature value between Celsius, Fahrenheit, and Kelvin.

    Supports C, F, K units (case-insensitive). Kelvin values must be >= -273.15.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "convert_temperature", _convert_temperature_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }
)
async def text_summary(
    params: TextSummaryInput, ctx: Context
) -> str:
    """Return a truncated/shortened version of input text.

    Truncates to maxLength (default 200) characters, preserving word boundaries.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "text_summary", _text_summary_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }
)
async def count_words(
    params: CountWordsInput, ctx: Context
) -> str:
    """Count words, characters, lines, and sentences in input text.

    Returns a structured count of text statistics.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "count_words", _count_words_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }
)
async def validate_email(
    params: ValidateEmailInput, ctx: Context
) -> str:
    """Validate email address format using regex.

    Returns whether the email matches a standard email pattern.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "validate_email", _validate_email_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }
)
async def encode_base64(
    params: EncodeBase64Input, ctx: Context
) -> str:
    """Base64-encode a text string.

    Encodes UTF-8 text to a base64 ASCII string.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "encode_base64", _encode_base64_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }
)
async def decode_base64(
    params: DecodeBase64Input, ctx: Context
) -> str:
    """Base64-decode a value with clean error handling.

    Decodes a base64 string back to UTF-8 text. Returns error JSON for invalid input.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "decode_base64", _decode_base64_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


# ------------------------------------------------------------------
# PowerPoint creation tools — helpers
# ------------------------------------------------------------------

_DEFAULT_OUTPUT_DIR = os.getenv("PPTX_DEFAULT_OUTPUT_DIR", "./pptx_projects")

_SLIDE_FORMAT_MAP: dict[str, str] = {
    "16x9": "ppt169",
    "4x3": "ppt43",
    "1080p": "ppt1080p",
    "a4": "a4",
    "1080x1920": "ppt1080x1920",
}


def _resolve_output_dir(output_dir: str | None) -> str:
    return output_dir if output_dir else _DEFAULT_OUTPUT_DIR


def _find_project_dir(project_name: str, base_dir: str) -> Path | None:
    base = Path(base_dir)
    if not base.exists():
        return None
    sanitized = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in project_name.strip())
    for entry in sorted(base.iterdir()):
        if entry.is_dir() and entry.name.startswith(sanitized):
            return entry
    return None


def _validate_project_name(name: str) -> str:
    if ".." in name or "/" in name or "\\" in name:
        raise ValueError(f"Invalid project name (no path traversal allowed): {name}")
    return name


def _validate_path_in_project(file_path: str, project_dir: Path) -> Path:
    target = (project_dir / file_path).resolve()
    if not str(target).startswith(str(project_dir.resolve())):
        raise ValueError(f"Path traversal blocked: {file_path}")
    return target


def _validate_svg_content(svg_content: str) -> None:
    if re.search(r'<img\s+[^>]*src\s*=\s*["\']https?://', svg_content, re.IGNORECASE):
        raise ValueError("SVG contains external HTTP image references — blocked for security")
    if re.search(r'<object\s+[^>]*data\s*=\s*["\']https?://', svg_content, re.IGNORECASE):
        raise ValueError("SVG contains external HTTP object references — blocked for security")


# ------------------------------------------------------------------
# PowerPoint tool implementation functions
# ------------------------------------------------------------------


def _pptx_create_project_impl(params: PptxCreateProjectInput) -> str:
    _validate_project_name(params.project_name)
    from server.ppt_engine.project_manager import ProjectManager
    from server.ppt_engine.project_utils import normalize_canvas_format

    output_dir = _resolve_output_dir(params.output_dir)
    canvas_format = _SLIDE_FORMAT_MAP.get(params.slide_format.lower(), params.slide_format)
    normalized = normalize_canvas_format(canvas_format)

    try:
        pm = ProjectManager(base_dir=output_dir)
        project_path = pm.init_project(params.project_name, canvas_format=normalized)
        return json.dumps({
            "status": "created",
            "project_name": params.project_name,
            "project_path": project_path,
            "canvas_format": normalized,
        }, indent=2)
    except (FileExistsError, ValueError, OSError) as e:
        return json.dumps({"error": str(e)}, indent=2)


def _pptx_import_sources_impl(params: PptxImportSourcesInput) -> str:
    _validate_project_name(params.project_name)
    from server.ppt_engine.project_manager import ProjectManager

    output_dir = _resolve_output_dir(params.output_dir)
    project_dir = _find_project_dir(params.project_name, output_dir)
    if project_dir is None:
        return json.dumps({"error": f"Project not found: {params.project_name} in {output_dir}"}, indent=2)

    pm = ProjectManager(base_dir=output_dir)
    imported: list[str] = []
    errors: list[str] = []

    for source in params.sources:
        try:
            source_path = Path(source)
            if source_path.exists():
                if source_path.is_dir():
                    for item in sorted(source_path.iterdir()):
                        dest = pm._copy_or_move_tree(item, project_dir / "sources" / item.name, move=False)
                        imported.append(str(dest))
                else:
                    dest = pm._copy_or_move_file(source_path, project_dir / "sources" / source_path.name, move=False)
                    imported.append(str(dest))
            else:
                errors.append(f"Source not found: {source}")
        except Exception as e:
            errors.append(f"Error importing {source}: {e}")

    return json.dumps({
        "status": "imported",
        "project_path": str(project_dir),
        "imported_count": len(imported),
        "imported": imported,
        "errors": errors,
    }, indent=2)


def _pptx_read_file_impl(params: PptxReadFileInput) -> str:
    _validate_project_name(params.project_name)
    output_dir = _resolve_output_dir(params.output_dir)
    project_dir = _find_project_dir(params.project_name, output_dir)
    if project_dir is None:
        return json.dumps({"error": f"Project not found: {params.project_name}"}, indent=2)

    try:
        target = _validate_path_in_project(params.file_path, project_dir)
    except ValueError as e:
        return json.dumps({"error": str(e)}, indent=2)

    if not target.exists():
        return json.dumps({"error": f"File not found: {target}"}, indent=2)
    if not target.is_file():
        return json.dumps({"error": f"Not a file: {target}"}, indent=2)

    try:
        content = target.read_text(encoding="utf-8", errors="replace")
        return json.dumps({
            "file": str(target),
            "size_bytes": target.stat().st_size,
            "content": content,
        }, indent=2)
    except OSError as e:
        return json.dumps({"error": f"Failed to read file: {e}"}, indent=2)


def _pptx_save_design_spec_impl(params: PptxSaveDesignSpecInput) -> str:
    _validate_project_name(params.project_name)
    output_dir = _resolve_output_dir(params.output_dir)
    project_dir = _find_project_dir(params.project_name, output_dir)
    if project_dir is None:
        return json.dumps({"error": f"Project not found: {params.project_name}"}, indent=2)

    ext = ".md" if params.format == "markdown" else ".txt"
    spec_file = project_dir / f"design_spec{ext}"
    try:
        spec_file.write_text(params.content, encoding="utf-8")
        return json.dumps({
            "status": "saved",
            "file": str(spec_file),
            "size_bytes": spec_file.stat().st_size,
        }, indent=2)
    except OSError as e:
        return json.dumps({"error": f"Failed to write file: {e}"}, indent=2)


def _pptx_save_speaker_notes_impl(params: PptxSaveSpeakerNotesInput) -> str:
    _validate_project_name(params.project_name)
    output_dir = _resolve_output_dir(params.output_dir)
    project_dir = _find_project_dir(params.project_name, output_dir)
    if project_dir is None:
        return json.dumps({"error": f"Project not found: {params.project_name}"}, indent=2)

    notes_dir = project_dir / "notes"
    notes_dir.mkdir(parents=True, exist_ok=True)
    total_md = notes_dir / "total.md"
    try:
        total_md.write_text(params.content, encoding="utf-8")
        return json.dumps({
            "status": "saved",
            "file": str(total_md),
            "size_bytes": total_md.stat().st_size,
        }, indent=2)
    except OSError as e:
        return json.dumps({"error": f"Failed to write file: {e}"}, indent=2)


def _pptx_save_svg_slides_impl(params: PptxSaveSvgSlidesInput) -> str:
    _validate_project_name(params.project_name)
    output_dir = _resolve_output_dir(params.output_dir)
    project_dir = _find_project_dir(params.project_name, output_dir)
    if project_dir is None:
        return json.dumps({"error": f"Project not found: {params.project_name}"}, indent=2)

    svg_output = project_dir / "svg_output"
    svg_output.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    errors: list[str] = []

    for slide in params.slides:
        try:
            _validate_svg_content(slave_svg := slide.svg_content)
            filename = f"slide_{slide.slide_number:02d}_content.svg"
            svg_file = svg_output / filename
            svg_file.write_text(slide.svg_content, encoding="utf-8")
            saved.append(filename)
        except ValueError as e:
            errors.append(f"Slide {slide.slide_number}: {e}")
        except OSError as e:
            errors.append(f"Slide {slide.slide_number}: {e}")

    return json.dumps({
        "status": "saved",
        "project_path": str(project_dir),
        "svg_output_dir": str(svg_output),
        "saved_count": len(saved),
        "saved": saved,
        "errors": errors,
    }, indent=2)


def _pptx_compile_impl(params: PptxCompileInput) -> str:
    _validate_project_name(params.project_name)
    output_dir = _resolve_output_dir(params.output_dir)
    project_dir = _find_project_dir(params.project_name, output_dir)
    if project_dir is None:
        return json.dumps({"error": f"Project not found: {params.project_name}"}, indent=2)

    # Check for SVG files
    svg_output = project_dir / "svg_output"
    if not svg_output.exists() or not list(svg_output.glob("*.svg")):
        return json.dumps({"error": "No SVG files found in svg_output/"}, indent=2)

    # Step 1: finalize SVG (post-processing)
    from server.ppt_engine.finalize_svg import finalize_project

    options = {
        "embed_icons": True,
        "align_images": True,
        "flatten_text": True,
        "fix_rounded": True,
    }
    finalize_ok = finalize_project(project_dir, options, quiet=True)
    if not finalize_ok:
        return json.dumps({"error": "SVG finalization failed — check svg_output/ has valid SVG files"}, indent=2)

    # Step 2: split speaker notes if total.md exists
    total_md = project_dir / "notes" / "total.md"
    if total_md.exists():
        from server.ppt_engine.total_md_split import find_svg_files, parse_total_md, split_notes

        svg_files = find_svg_files(project_dir)
        svg_stems = [p.stem for p in svg_files]
        notes = parse_total_md(total_md, svg_stems, verbose=False)
        if notes:
            split_notes(notes, project_dir / "notes", verbose=False)

    # Step 3: convert SVG to PPTX
    from server.ppt_engine.svg_to_pptx.pptx_dimensions import get_project_info as get_pptx_project_info
    from server.ppt_engine.svg_to_pptx.pptx_discovery import find_svg_files as find_svg_for_pptx
    from server.ppt_engine.svg_to_pptx.pptx_builder import create_pptx_with_native_svg
    from server.ppt_engine.svg_to_pptx.pptx_discovery import find_notes_files

    try:
        project_info = get_pptx_project_info(str(project_dir))
        project_name = project_info.get("name", project_dir.name)
        detected_format = project_info.get("format")
        canvas_format = detected_format if detected_format and detected_format != "unknown" else None

        svg_files, source_dir = find_svg_for_pptx(project_dir, "final")
        if not svg_files:
            return json.dumps({"error": "No SVG files in svg_final/ after finalization"}, indent=2)

        notes_map = find_notes_files(project_dir, svg_files)

        exports_dir = project_dir / "exports"
        exports_dir.mkdir(parents=True, exist_ok=True)

        from datetime import datetime
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_stem = params.output_filename or f"{project_name}_{timestamp}"
        output_path = exports_dir / f"{out_stem}.pptx"

        create_pptx_with_native_svg(
            svg_files=svg_files,
            output_path=output_path,
            canvas_format=canvas_format,
            notes=notes_map,
            transition="fade",
            transition_duration=0.4,
            use_compat_mode=True,
            verbose=False,
        )

        return json.dumps({
            "status": "compiled",
            "output_file": str(output_path),
            "slide_count": len(svg_files),
            "canvas_format": canvas_format or "auto",
        }, indent=2)
    except Exception as e:
        return json.dumps({"error": f"Compilation failed: {e}"}, indent=2)


# ------------------------------------------------------------------
# PowerPoint MCP tool definitions
# ------------------------------------------------------------------


@mcp.tool(
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": False,
    }
)
async def pptx_create_project(
    params: PptxCreateProjectInput, ctx: Context
) -> str:
    """Create a new PowerPoint project directory with the standard folder structure.

    Initializes a project folder with subdirectories for SVG output, images,
    sources, notes, templates, and exports. Returns the project path.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "pptx_create_project", _pptx_create_project_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": False,
    }
)
async def pptx_import_sources(
    params: PptxImportSourcesInput, ctx: Context
) -> str:
    """Import source files into an existing project's sources/ directory.

    Copies files or directories from the given paths into the project's
    sources/ folder. Supports local file paths and directories.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "pptx_import_sources", _pptx_import_sources_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }
)
async def pptx_read_file(
    params: PptxReadFileInput, ctx: Context
) -> str:
    """Read a file from within a project directory.

    Returns the file content as text. Path traversal is blocked — only
    files within the project directory can be read.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "pptx_read_file", _pptx_read_file_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }
)
async def pptx_save_design_spec(
    params: PptxSaveDesignSpecInput, ctx: Context
) -> str:
    """Save a design specification file to the project.

    Writes the design spec (markdown or text) to the project root as
    design_spec.md or design_spec.txt.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "pptx_save_design_spec", _pptx_save_design_spec_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }
)
async def pptx_save_speaker_notes(
    params: PptxSaveSpeakerNotesInput, ctx: Context
) -> str:
    """Save speaker notes to the project's notes/total.md file.

    Writes the speaker notes content to notes/total.md within the project.
    The notes are later split per-slide during compilation.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "pptx_save_speaker_notes", _pptx_save_speaker_notes_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": False,
    }
)
async def pptx_save_svg_slides(
    params: PptxSaveSvgSlidesInput, ctx: Context
) -> str:
    """Save SVG slide content files to the project's svg_output/ directory.

    Each slide is saved as slide_XX_content.svg. External HTTP references
    in SVG content are blocked for security.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "pptx_save_svg_slides", _pptx_save_svg_slides_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


@mcp.tool(
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": False,
    }
)
async def pptx_compile(
    params: PptxCompileInput, ctx: Context
) -> str:
    """Compile the project into a final .pptx file.

    Runs the full pipeline: SVG finalization, speaker notes splitting,
    and SVG-to-PPTX conversion. Output is placed in the project's exports/
    directory.
    """
    try:
        return await run_mcp_hub_authorized(ctx, "pptx_compile", _pptx_compile_impl, params)
    except McpHubAuthorizationError as e:
        return json.dumps({"error": "Authorization denied", "reason": e.reason}, indent=2)


# ------------------------------------------------------------------
# Entrypoint
# ------------------------------------------------------------------


def main() -> None:
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()
