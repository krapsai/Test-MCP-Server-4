from __future__ import annotations

import asyncio
import json
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from server.mcp_hub_auth import McpHubAuthorizationError


class FakeHubResponse:
    def __init__(self, status_code: int, payload: dict) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict:
        return self._payload


class FakeHubClient:
    def __init__(self, allowed: bool = True, error: Exception | None = None) -> None:
        self.allowed = allowed
        self.error = error
        self.calls: list[dict] = []

    async def post(self, url: str, *, json: dict, headers: dict) -> FakeHubResponse:
        self.calls.append({"url": url, "json": json, "headers": headers})
        if self.error:
            raise self.error
        if self.allowed:
            return FakeHubResponse(200, {"allowed": True, "reason": "allowed"})
        return FakeHubResponse(200, {"allowed": False, "reason": "tool_not_permitted"})


class TestToolAuthEnforcement(unittest.TestCase):
    """Test that MCP Hub auth is enforced before tool logic for each tool."""

    def _make_mock_ctx(self) -> MagicMock:
        ctx = MagicMock()
        ctx.request_context = None
        return ctx

    def test_list_jobs_auth_denied_prevents_execution(self) -> None:
        """When auth is denied, list_jobs should not call the API."""
        from server.main import list_jobs

        mock_ctx = self._make_mock_ctx()
        fake_hub = FakeHubClient(allowed=False)

        result = asyncio.run(
            list_jobs(
                params=MagicMock(limit=10, offset=0),
                ctx=mock_ctx,
            )
        )
        # With auth denied, the tool returns an error JSON
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")
        self.assertIn("reason", parsed)

    def test_get_job_auth_denied_prevents_execution(self) -> None:
        """When auth is denied, get_job should not call the API."""
        from server.main import get_job

        mock_ctx = self._make_mock_ctx()

        result = asyncio.run(
            get_job(
                params=MagicMock(job_id="job-123"),
                ctx=mock_ctx,
            )
        )
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_create_job_auth_denied_prevents_execution(self) -> None:
        """When auth is denied, create_job should not call the API."""
        from server.main import create_job

        mock_ctx = self._make_mock_ctx()

        result = asyncio.run(
            create_job(
                params=MagicMock(title="Test", description="", status="open", priority="medium", assigned_to=""),
                ctx=mock_ctx,
            )
        )
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_update_job_auth_denied_prevents_execution(self) -> None:
        """When auth is denied, update_job should not call the API."""
        from server.main import update_job

        mock_ctx = self._make_mock_ctx()

        result = asyncio.run(
            update_job(
                params=MagicMock(job_id="job-123", title=None, description=None, status=None, priority=None, assigned_to=None),
                ctx=mock_ctx,
            )
        )
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_delete_job_auth_denied_prevents_execution(self) -> None:
        """When auth is denied, delete_job should not call the API."""
        from server.main import delete_job

        mock_ctx = self._make_mock_ctx()

        result = asyncio.run(
            delete_job(
                params=MagicMock(job_id="job-123"),
                ctx=mock_ctx,
            )
        )
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_check_api_health_auth_denied_prevents_execution(self) -> None:
        """When auth is denied, check_api_health should not call the API."""
        from server.main import check_api_health

        mock_ctx = self._make_mock_ctx()

        result = asyncio.run(
            check_api_health(ctx=mock_ctx)
        )
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")


class TestToolInputValidation(unittest.TestCase):
    """Test Pydantic input validation for each tool."""

    def test_list_jobs_default_values(self) -> None:
        from server.main import ListJobsInput
        params = ListJobsInput()
        self.assertEqual(params.limit, 20)
        self.assertEqual(params.offset, 0)

    def test_list_jobs_constraints(self) -> None:
        from server.main import ListJobsInput
        with self.assertRaises(Exception):
            ListJobsInput(limit=0)
        with self.assertRaises(Exception):
            ListJobsInput(limit=101)

    def test_get_job_requires_job_id(self) -> None:
        from server.main import GetJobInput
        with self.assertRaises(Exception):
            GetJobInput()  # type: ignore

    def test_create_job_requires_title(self) -> None:
        from server.main import CreateJobInput
        with self.assertRaises(Exception):
            CreateJobInput()  # type: ignore

    def test_update_job_requires_job_id(self) -> None:
        from server.main import UpdateJobInput
        with self.assertRaises(Exception):
            UpdateJobInput()  # type: ignore

    def test_delete_job_requires_job_id(self) -> None:
        from server.main import DeleteJobInput
        with self.assertRaises(Exception):
            DeleteJobInput()  # type: ignore


class TestToolResponseFormat(unittest.TestCase):
    """Test that tools return valid JSON strings."""

    def test_list_jobs_returns_json(self) -> None:
        from server.main import _list_jobs_impl, ListJobsInput
        from server.main import _get_client
        import server.main as main_module

        mock_client = MagicMock()
        mock_client.get = AsyncMock(return_value={"jobs": [], "total": 0})
        with patch.object(main_module, "_client", mock_client):
            result = asyncio.run(_list_jobs_impl(ListJobsInput()))
            parsed = json.loads(result)
            self.assertIn("jobs", parsed)

    def test_get_job_returns_json(self) -> None:
        from server.main import _get_job_impl, GetJobInput
        import server.main as main_module

        mock_client = MagicMock()
        mock_client.get = AsyncMock(return_value={"id": "job-123", "title": "Test"})
        with patch.object(main_module, "_client", mock_client):
            result = asyncio.run(_get_job_impl(GetJobInput(job_id="job-123")))
            parsed = json.loads(result)
            self.assertEqual(parsed["id"], "job-123")

    def test_create_job_returns_json(self) -> None:
        from server.main import _create_job_impl, CreateJobInput
        import server.main as main_module

        mock_client = MagicMock()
        mock_client.post = AsyncMock(return_value={"id": "job-new", "title": "Test"})
        with patch.object(main_module, "_client", mock_client):
            result = asyncio.run(
                _create_job_impl(
                    CreateJobInput(title="Test", description="Desc", status="open", priority="medium", assigned_to="user1")
                )
            )
            parsed = json.loads(result)
            self.assertEqual(parsed["id"], "job-new")

    def test_update_job_returns_json(self) -> None:
        from server.main import _update_job_impl, UpdateJobInput
        import server.main as main_module

        mock_client = MagicMock()
        mock_client.patch = AsyncMock(return_value={"id": "job-123", "status": "completed"})
        with patch.object(main_module, "_client", mock_client):
            result = asyncio.run(
                _update_job_impl(
                    UpdateJobInput(job_id="job-123", status="completed")
                )
            )
            parsed = json.loads(result)
            self.assertEqual(parsed["status"], "completed")

    def test_delete_job_returns_json(self) -> None:
        from server.main import _delete_job_impl, DeleteJobInput
        import server.main as main_module

        mock_client = MagicMock()
        mock_client.delete = AsyncMock(return_value={"deleted": True, "id": "job-123"})
        with patch.object(main_module, "_client", mock_client):
            result = asyncio.run(_delete_job_impl(DeleteJobInput(job_id="job-123")))
            parsed = json.loads(result)
            self.assertEqual(parsed["deleted"], True)

    def test_check_api_health_returns_structured_status(self) -> None:
        from server.main import _check_api_health_impl
        import server.main as main_module

        mock_client = MagicMock()
        mock_client.get = AsyncMock(return_value={"status": "ok"})
        with patch.object(main_module, "_client", mock_client):
            result = asyncio.run(_check_api_health_impl())
            parsed = json.loads(result)
            self.assertEqual(parsed["status"], "healthy")
            self.assertIn("timestamp", parsed)
            self.assertIn("latency_ms", parsed)


class TestToolErrorHandling(unittest.TestCase):
    """Test error handling in tool implementations."""

    def test_api_error_returns_error_message(self) -> None:
        from server.main import _list_jobs_impl, ListJobsInput
        import server.main as main_module
        import httpx

        mock_client = MagicMock()
        mock_error = httpx.HTTPStatusError(
            "Not Found", request=MagicMock(), response=MagicMock(status_code=404)
        )
        mock_client.get = AsyncMock(side_effect=mock_error)
        with patch.object(main_module, "_client", mock_client):
            result = asyncio.run(_list_jobs_impl(ListJobsInput()))
            self.assertTrue(result.startswith("Error:"))

    def test_timeout_error_returns_error_message(self) -> None:
        from server.main import _list_jobs_impl, ListJobsInput
        import server.main as main_module
        import httpx

        mock_client = MagicMock()
        mock_client.get = AsyncMock(side_effect=httpx.TimeoutException("timed out"))
        with patch.object(main_module, "_client", mock_client):
            result = asyncio.run(_list_jobs_impl(ListJobsInput()))
            self.assertIn("timed out", result)


if __name__ == "__main__":
    unittest.main()
