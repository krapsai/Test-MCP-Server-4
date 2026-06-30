from __future__ import annotations

import json
import os
from typing import Any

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
    import time

    client = _get_client()
    start = time.monotonic()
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
# Entrypoint
# ------------------------------------------------------------------


def main() -> None:
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()
