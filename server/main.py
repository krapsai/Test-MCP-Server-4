from __future__ import annotations

import ast
import base64
import json
import os
import re
import time
import uuid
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
# Entrypoint
# ------------------------------------------------------------------


def main() -> None:
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()
