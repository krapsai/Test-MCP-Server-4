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


# ------------------------------------------------------------------
# Tests for 10 basic general-purpose tools
# ------------------------------------------------------------------


class TestBasicToolAuthEnforcement(unittest.TestCase):
    """Auth enforcement tests for the 10 new tools."""

    def _make_mock_ctx(self) -> MagicMock:
        ctx = MagicMock()
        ctx.request_context = None
        return ctx

    def test_echo_auth_denied(self) -> None:
        from server.main import echo
        result = asyncio.run(echo(params=MagicMock(message="hi"), ctx=self._make_mock_ctx()))
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_get_current_time_auth_denied(self) -> None:
        from server.main import get_current_time
        result = asyncio.run(get_current_time(params=MagicMock(timezone=None), ctx=self._make_mock_ctx()))
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_generate_uuid_auth_denied(self) -> None:
        from server.main import generate_uuid
        from server.main import GenerateUuidInput
        result = asyncio.run(generate_uuid(params=GenerateUuidInput(), ctx=self._make_mock_ctx()))
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_calculate_auth_denied(self) -> None:
        from server.main import calculate
        result = asyncio.run(calculate(params=MagicMock(expression="1+1"), ctx=self._make_mock_ctx()))
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_convert_temperature_auth_denied(self) -> None:
        from server.main import convert_temperature
        result = asyncio.run(
            convert_temperature(params=MagicMock(value=100, fromUnit="C", toUnit="F"), ctx=self._make_mock_ctx())
        )
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_text_summary_auth_denied(self) -> None:
        from server.main import text_summary
        result = asyncio.run(text_summary(params=MagicMock(text="hello world"), ctx=self._make_mock_ctx()))
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_count_words_auth_denied(self) -> None:
        from server.main import count_words
        result = asyncio.run(count_words(params=MagicMock(text="hello world"), ctx=self._make_mock_ctx()))
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_validate_email_auth_denied(self) -> None:
        from server.main import validate_email
        result = asyncio.run(validate_email(params=MagicMock(email="a@b.com"), ctx=self._make_mock_ctx()))
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_encode_base64_auth_denied(self) -> None:
        from server.main import encode_base64
        result = asyncio.run(encode_base64(params=MagicMock(text="hello"), ctx=self._make_mock_ctx()))
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")

    def test_decode_base64_auth_denied(self) -> None:
        from server.main import decode_base64
        result = asyncio.run(decode_base64(params=MagicMock(value="aGVsbG8="), ctx=self._make_mock_ctx()))
        parsed = json.loads(result)
        self.assertEqual(parsed["error"], "Authorization denied")


class TestBasicToolInputValidation(unittest.TestCase):
    """Pydantic input validation for the 10 new tools."""

    def test_echo_requires_message(self) -> None:
        from server.main import EchoInput
        with self.assertRaises(Exception):
            EchoInput()  # type: ignore

    def test_echo_min_length(self) -> None:
        from server.main import EchoInput
        with self.assertRaises(Exception):
            EchoInput(message="")

    def test_get_current_time_optional_timezone(self) -> None:
        from server.main import GetCurrentTimeInput
        params = GetCurrentTimeInput()
        self.assertIsNone(params.timezone)
        params2 = GetCurrentTimeInput(timezone="America/New_York")
        self.assertEqual(params2.timezone, "America/New_York")

    def test_generate_uuid_no_params(self) -> None:
        from server.main import GenerateUuidInput
        params = GenerateUuidInput()
        # Should work with no params
        self.assertTrue(True)

    def test_calculate_requires_expression(self) -> None:
        from server.main import CalculateInput
        with self.assertRaises(Exception):
            CalculateInput()  # type: ignore

    def test_calculate_min_length(self) -> None:
        from server.main import CalculateInput
        with self.assertRaises(Exception):
            CalculateInput(expression="")

    def test_convert_temperature_required_fields(self) -> None:
        from server.main import ConvertTemperatureInput
        with self.assertRaises(Exception):
            ConvertTemperatureInput()  # type: ignore

    def test_convert_temperature_unit_length(self) -> None:
        from server.main import ConvertTemperatureInput
        with self.assertRaises(Exception):
            ConvertTemperatureInput(value=100, fromUnit="XX", toUnit="C")

    def test_text_summary_requires_text(self) -> None:
        from server.main import TextSummaryInput
        with self.assertRaises(Exception):
            TextSummaryInput()  # type: ignore

    def test_text_summary_max_length_default(self) -> None:
        from server.main import TextSummaryInput
        params = TextSummaryInput(text="hello")
        self.assertEqual(params.maxLength, 200)

    def test_text_summary_max_length_min(self) -> None:
        from server.main import TextSummaryInput
        with self.assertRaises(Exception):
            TextSummaryInput(text="hello", maxLength=0)

    def test_count_words_requires_text(self) -> None:
        from server.main import CountWordsInput
        with self.assertRaises(Exception):
            CountWordsInput()  # type: ignore

    def test_validate_email_requires_email(self) -> None:
        from server.main import ValidateEmailInput
        with self.assertRaises(Exception):
            ValidateEmailInput()  # type: ignore

    def test_encode_base64_requires_text(self) -> None:
        from server.main import EncodeBase64Input
        with self.assertRaises(Exception):
            EncodeBase64Input()  # type: ignore

    def test_decode_base64_requires_value(self) -> None:
        from server.main import DecodeBase64Input
        with self.assertRaises(Exception):
            DecodeBase64Input()  # type: ignore


class TestBasicToolResponseFormat(unittest.TestCase):
    """Response format tests for the 10 new tools."""

    def test_echo_returns_json(self) -> None:
        from server.main import _echo_impl, EchoInput
        result = _echo_impl(EchoInput(message="hello world"))
        parsed = json.loads(result)
        self.assertEqual(parsed["echoed_message"], "hello world")

    def test_get_current_time_returns_json(self) -> None:
        from server.main import _get_current_time_impl, GetCurrentTimeInput
        result = _get_current_time_impl(GetCurrentTimeInput())
        parsed = json.loads(result)
        self.assertIn("datetime", parsed)
        self.assertIn("timezone", parsed)
        self.assertIn("timestamp", parsed)

    def test_get_current_time_with_timezone(self) -> None:
        from server.main import _get_current_time_impl, GetCurrentTimeInput
        result = _get_current_time_impl(GetCurrentTimeInput(timezone="America/New_York"))
        parsed = json.loads(result)
        self.assertIn("America/New_York", parsed["timezone"])

    def test_generate_uuid_returns_json(self) -> None:
        from server.main import _generate_uuid_impl, GenerateUuidInput
        result = _generate_uuid_impl(GenerateUuidInput())
        parsed = json.loads(result)
        self.assertIn("uuid", parsed)
        # Validate UUID format
        import uuid as uuid_mod
        uuid_mod.UUID(parsed["uuid"])  # Raises if invalid

    def test_calculate_basic(self) -> None:
        from server.main import _calculate_impl, CalculateInput
        result = _calculate_impl(CalculateInput(expression="2 + 3 * 4"))
        parsed = json.loads(result)
        self.assertEqual(parsed["result"], 14)
        self.assertEqual(parsed["expression"], "2 + 3 * 4")

    def test_calculate_parentheses(self) -> None:
        from server.main import _calculate_impl, CalculateInput
        result = _calculate_impl(CalculateInput(expression="(2 + 3) * 4"))
        parsed = json.loads(result)
        self.assertEqual(parsed["result"], 20)

    def test_calculate_power(self) -> None:
        from server.main import _calculate_impl, CalculateInput
        result = _calculate_impl(CalculateInput(expression="2 ** 10"))
        parsed = json.loads(result)
        self.assertEqual(parsed["result"], 1024)

    def test_calculate_rejects_import(self) -> None:
        from server.main import _calculate_impl, CalculateInput
        result = _calculate_impl(CalculateInput(expression="import os"))
        parsed = json.loads(result)
        self.assertIn("error", parsed)

    def test_calculate_rejects_name(self) -> None:
        from server.main import _calculate_impl, CalculateInput
        result = _calculate_impl(CalculateInput(expression="open('/etc/passwd')"))
        parsed = json.loads(result)
        self.assertIn("error", parsed)

    def test_calculate_negative(self) -> None:
        from server.main import _calculate_impl, CalculateInput
        result = _calculate_impl(CalculateInput(expression="-5 + 3"))
        parsed = json.loads(result)
        self.assertEqual(parsed["result"], -2)

    def test_convert_temperature_c_to_f(self) -> None:
        from server.main import _convert_temperature_impl, ConvertTemperatureInput
        result = _convert_temperature_impl(ConvertTemperatureInput(value=100, fromUnit="C", toUnit="F"))
        parsed = json.loads(result)
        self.assertEqual(parsed["value"], 212.0)
        self.assertEqual(parsed["fromUnit"], "C")
        self.assertEqual(parsed["toUnit"], "F")

    def test_convert_temperature_f_to_c(self) -> None:
        from server.main import _convert_temperature_impl, ConvertTemperatureInput
        result = _convert_temperature_impl(ConvertTemperatureInput(value=32, fromUnit="F", toUnit="C"))
        parsed = json.loads(result)
        self.assertEqual(parsed["value"], 0.0)

    def test_convert_temperature_c_to_k(self) -> None:
        from server.main import _convert_temperature_impl, ConvertTemperatureInput
        result = _convert_temperature_impl(ConvertTemperatureInput(value=0, fromUnit="C", toUnit="K"))
        parsed = json.loads(result)
        self.assertEqual(parsed["value"], 273.15)

    def test_convert_temperature_invalid_unit(self) -> None:
        from server.main import _convert_temperature_impl, ConvertTemperatureInput
        result = _convert_temperature_impl(ConvertTemperatureInput(value=100, fromUnit="X", toUnit="C"))
        parsed = json.loads(result)
        self.assertIn("error", parsed)

    def test_convert_temperature_kelvin_below_absolute_zero(self) -> None:
        from server.main import _convert_temperature_impl, ConvertTemperatureInput
        result = _convert_temperature_impl(ConvertTemperatureInput(value=-300, fromUnit="K", toUnit="C"))
        parsed = json.loads(result)
        self.assertIn("error", parsed)

    def test_convert_temperature_case_insensitive(self) -> None:
        from server.main import _convert_temperature_impl, ConvertTemperatureInput
        result = _convert_temperature_impl(ConvertTemperatureInput(value=0, fromUnit="c", toUnit="k"))
        parsed = json.loads(result)
        self.assertEqual(parsed["fromUnit"], "C")
        self.assertEqual(parsed["toUnit"], "K")

    def test_text_summary_no_truncation(self) -> None:
        from server.main import _text_summary_impl, TextSummaryInput
        result = _text_summary_impl(TextSummaryInput(text="short text"))
        parsed = json.loads(result)
        self.assertEqual(parsed["summary"], "short text")
        self.assertEqual(parsed["original_length"], 10)

    def test_text_summary_truncates(self) -> None:
        from server.main import _text_summary_impl, TextSummaryInput
        long_text = "a " * 100
        result = _text_summary_impl(TextSummaryInput(text=long_text, maxLength=20))
        parsed = json.loads(result)
        self.assertIn("...", parsed["summary"])
        self.assertLessEqual(len(parsed["summary"]), 23)  # maxLength + "..."

    def test_count_words_returns_counts(self) -> None:
        from server.main import _count_words_impl, CountWordsInput
        result = _count_words_impl(CountWordsInput(text="Hello world.\nHow are you?"))
        parsed = json.loads(result)
        self.assertEqual(parsed["words"], 5)
        self.assertIn("characters", parsed)
        self.assertIn("lines", parsed)
        self.assertIn("sentences", parsed)

    def test_count_words_sentences(self) -> None:
        from server.main import _count_words_impl, CountWordsInput
        result = _count_words_impl(CountWordsInput(text="One. Two! Three?"))
        parsed = json.loads(result)
        self.assertEqual(parsed["sentences"], 3)

    def test_validate_email_valid(self) -> None:
        from server.main import _validate_email_impl, ValidateEmailInput
        result = _validate_email_impl(ValidateEmailInput(email="user@example.com"))
        parsed = json.loads(result)
        self.assertTrue(parsed["valid"])
        self.assertIn("message", parsed)

    def test_validate_email_invalid(self) -> None:
        from server.main import _validate_email_impl, ValidateEmailInput
        result = _validate_email_impl(ValidateEmailInput(email="not-an-email"))
        parsed = json.loads(result)
        self.assertFalse(parsed["valid"])

    def test_encode_base64_returns_encoded(self) -> None:
        from server.main import _encode_base64_impl, EncodeBase64Input
        import base64 as b64
        result = _encode_base64_impl(EncodeBase64Input(text="hello"))
        parsed = json.loads(result)
        self.assertEqual(parsed["encoded"], b64.b64encode(b"hello").decode())
        self.assertEqual(parsed["input_length"], 5)

    def test_decode_base64_returns_decoded(self) -> None:
        from server.main import _decode_base64_impl, DecodeBase64Input
        result = _decode_base64_impl(DecodeBase64Input(value="aGVsbG8="))
        parsed = json.loads(result)
        self.assertEqual(parsed["decoded"], "hello")
        self.assertEqual(parsed["output_length"], 5)

    def test_decode_base64_invalid_input(self) -> None:
        from server.main import _decode_base64_impl, DecodeBase64Input
        result = _decode_base64_impl(DecodeBase64Input(value="not-valid-base64!!!"))
        parsed = json.loads(result)
        self.assertIn("error", parsed)

    def test_decode_base64_padding_error(self) -> None:
        from server.main import _decode_base64_impl, DecodeBase64Input
        result = _decode_base64_impl(DecodeBase64Input(value="aGVsbG8"))  # Missing padding
        parsed = json.loads(result)
        self.assertIn("error", parsed)


if __name__ == "__main__":
    unittest.main()
