from __future__ import annotations

import base64
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from mcp.server.fastmcp import Context, FastMCP
from mcp.server.fastmcp.server import ToolAnnotations
from pydantic import BaseModel, Field

from .mcp_hub_auth import run_mcp_hub_authorized

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True)

mcp = FastMCP("utility_mcp")


# ── Echo ──────────────────────────────────────────────────────────────
class EchoInput(BaseModel):
    message: str = Field(..., description="Text to echo back")
    prefix: str = Field("", description="String to prepend to the message")
    suffix: str = Field("", description="String to append to the message")
    transform: str = Field(
        "none",
        description="Case transformation: 'none', 'upper', 'lower', 'title', 'capitalize'",
    )


def _echo_impl(message: str, prefix: str, suffix: str, transform: str) -> str:
    result = f"{prefix}{message}{suffix}"
    if transform == "upper":
        result = result.upper()
    elif transform == "lower":
        result = result.lower()
    elif transform == "title":
        result = result.title()
    elif transform == "capitalize":
        result = result.capitalize()
    return result


@mcp.tool(
    description="Return the input text exactly as provided, with optional prefix, suffix, and case transformation.",
    annotations=READ_ONLY,
)
async def echo(
    message: str,
    prefix: str = "",
    suffix: str = "",
    transform: str = "none",
    ctx: Context = None,
) -> str:
    return await run_mcp_hub_authorized(
        ctx, "echo", _echo_impl, message, prefix, suffix, transform
    )


# ── Get Current Time ─────────────────────────────────────────────────
class GetCurrentTimeInput(BaseModel):
    timezone: str = Field(
        "UTC",
        description="IANA timezone name (e.g., 'America/New_York', 'Asia/Tokyo'). Defaults to UTC.",
    )
    format: str = Field(
        "iso",
        description="Output format: 'iso', 'unix', 'human', or 'custom'.",
    )
    custom_format: str = Field(
        "%Y-%m-%d %H:%M:%S",
        description="Format string when format='custom'. Uses Python strftime syntax.",
    )


def _get_current_time_impl(
    timezone_str: str, fmt: str, custom_fmt: str
) -> dict[str, Any]:
    try:
        target_tz = timezone_str  # pass name to ZoneInfo below
    except Exception:
        raise ValueError(
            f"Unknown timezone: '{timezone_str}'. Use a valid IANA timezone name like 'UTC', 'America/New_York', or 'Asia/Tokyo'."
        )

    from zoneinfo import ZoneInfo

    try:
        tz_obj = ZoneInfo(timezone_str)
    except Exception:
        raise ValueError(
            f"Unknown timezone: '{timezone_str}'. Use a valid IANA timezone name like 'UTC', 'America/New_York', or 'Asia/Tokyo'."
        )

    now = datetime.now(tz_obj)

    if fmt == "iso":
        formatted = now.isoformat()
    elif fmt == "unix":
        formatted = str(int(now.timestamp()))
    elif fmt == "human":
        formatted = now.strftime("%A, %B %d, %Y at %I:%M %p %Z")
    elif fmt == "custom":
        formatted = now.strftime(custom_fmt)
    else:
        raise ValueError(
            f"Unknown format: '{fmt}'. Use 'iso', 'unix', 'human', or 'custom'."
        )

    return {
        "timestamp": now.isoformat(),
        "timezone": timezone_str,
        "formatted": formatted,
    }


@mcp.tool(
    description="Return the current date and time in a specified timezone and format.",
    annotations=READ_ONLY,
)
async def get_current_time(
    timezone: str = "UTC",
    format: str = "iso",
    custom_format: str = "%Y-%m-%d %H:%M:%S",
    ctx: Context = None,
) -> dict[str, Any]:
    return await run_mcp_hub_authorized(
        ctx,
        "get_current_time",
        _get_current_time_impl,
        timezone,
        format,
        custom_format,
    )


# ── Generate UUID ────────────────────────────────────────────────────
class GenerateUUIDInput(BaseModel):
    version: int = Field(
        4,
        description="UUID version: 1 (time-based), 3 (name-based MD5), 4 (random), 5 (name-based SHA1).",
    )
    count: int = Field(
        1,
        description="Number of UUIDs to generate (1-100).",
        ge=1,
        le=100,
    )
    uppercase: bool = Field(
        False,
        description="Return UUIDs in uppercase hex (default: lowercase).",
    )


def _generate_uuid_impl(version: int, count: int, uppercase: bool) -> list[str]:
    if version not in (1, 3, 4, 5):
        raise ValueError(
            f"Invalid UUID version: {version}. Valid versions are 1, 3, 4, 5."
        )
    results = []
    for _ in range(count):
        if version == 1:
            u = uuid.uuid1()
        elif version == 3:
            u = uuid.uuid3(uuid.NAMESPACE_DNS, "utility-mcp")
        elif version == 4:
            u = uuid.uuid4()
        elif version == 5:
            u = uuid.uuid5(uuid.NAMESPACE_DNS, "utility-mcp")
        s = str(u)
        results.append(s.upper() if uppercase else s)
    return results


@mcp.tool(
    description="Generate a random UUID (version 4 by default) with optional variant specification.",
    annotations=READ_ONLY,
)
async def generate_uuid(
    version: int = 4,
    count: int = 1,
    uppercase: bool = False,
    ctx: Context = None,
) -> list[str]:
    return await run_mcp_hub_authorized(
        ctx, "generate_uuid", _generate_uuid_impl, version, count, uppercase
    )


# ── Calculate ────────────────────────────────────────────────────────
class CalculateInput(BaseModel):
    operation: str = Field(
        ...,
        description="Arithmetic operation: 'add', 'subtract', 'multiply', 'divide', 'power', 'modulo', 'floor_divide'.",
    )
    a: float = Field(..., description="First operand")
    b: float = Field(..., description="Second operand")


def _calculate_impl(operation: str, a: float, b: float) -> dict[str, Any]:
    if operation == "add":
        result = a + b
    elif operation == "subtract":
        result = a - b
    elif operation == "multiply":
        result = a * b
    elif operation == "divide":
        if b == 0:
            raise ValueError("Division by zero is not allowed.")
        result = a / b
    elif operation == "power":
        result = a**b
    elif operation == "modulo":
        if b == 0:
            raise ValueError("Modulo by zero is not allowed.")
        result = a % b
    elif operation == "floor_divide":
        if b == 0:
            raise ValueError("Floor division by zero is not allowed.")
        result = a // b
    else:
        raise ValueError(
            f"Unknown operation: '{operation}'. Valid operations: add, subtract, multiply, divide, power, modulo, floor_divide."
        )

    # Round to avoid floating-point noise
    if isinstance(result, float):
        result = round(result, 10)

    return {
        "operation": operation,
        "a": a,
        "b": b,
        "result": result,
    }


@mcp.tool(
    description="Perform arithmetic operations on numbers: add, subtract, multiply, divide, power, modulo, floor_divide.",
    annotations=READ_ONLY,
)
async def calculate(
    operation: str,
    a: float,
    b: float,
    ctx: Context = None,
) -> dict[str, Any]:
    return await run_mcp_hub_authorized(
        ctx, "calculate", _calculate_impl, operation, a, b
    )


# ── Convert Temperature ──────────────────────────────────────────────
class ConvertTemperatureInput(BaseModel):
    value: float = Field(..., description="Temperature value to convert")
    from_unit: str = Field(
        ..., description="Source unit: 'celsius', 'fahrenheit', or 'kelvin'"
    )
    to_unit: str = Field(
        ..., description="Target unit: 'celsius', 'fahrenheit', or 'kelvin'"
    )


def _convert_temperature_impl(value: float, from_unit: str, to_unit: str) -> dict[str, Any]:
    # Convert to Celsius first
    if from_unit == "celsius":
        celsius = value
    elif from_unit == "fahrenheit":
        celsius = (value - 32) * 5 / 9
    elif from_unit == "kelvin":
        celsius = value - 273.15
    else:
        raise ValueError(
            f"Unknown unit: '{from_unit}'. Valid units: celsius, fahrenheit, kelvin."
        )

    # Check absolute zero
    if celsius < -273.15:
        raise ValueError(
            f"Temperature below absolute zero: {celsius:.2f}°C. Absolute zero is -273.15°C (0 K)."
        )

    # Convert from Celsius to target
    if to_unit == "celsius":
        result = celsius
    elif to_unit == "fahrenheit":
        result = celsius * 9 / 5 + 32
    elif to_unit == "kelvin":
        result = celsius + 273.15
    else:
        raise ValueError(
            f"Unknown unit: '{to_unit}'. Valid units: celsius, fahrenheit, kelvin."
        )

    result = round(result, 4)

    return {
        "input_value": value,
        "from_unit": from_unit,
        "output_value": result,
        "to_unit": to_unit,
    }


@mcp.tool(
    description="Convert temperature between Celsius, Fahrenheit, and Kelvin scales.",
    annotations=READ_ONLY,
)
async def convert_temperature(
    value: float,
    from_unit: str,
    to_unit: str,
    ctx: Context = None,
) -> dict[str, Any]:
    return await run_mcp_hub_authorized(
        ctx, "convert_temperature", _convert_temperature_impl, value, from_unit, to_unit
    )


# ── Text Summary ─────────────────────────────────────────────────────
class TextSummaryInput(BaseModel):
    text: str = Field(..., description="Input text to summarize", min_length=1)
    max_length: int = Field(
        200,
        description="Maximum length of the summary (10-5000 characters).",
        ge=10,
        le=5000,
    )
    strategy: str = Field(
        "truncate",
        description="Summarization strategy: 'truncate' (cut at max_length), 'first_n_sentences' (keep first N sentences), 'first_n_words' (keep first N words).",
    )


def _text_summary_impl(text: str, max_length: int, strategy: str) -> dict[str, Any]:
    if strategy == "truncate":
        summary = text[:max_length]
        if len(text) > max_length:
            summary += "..."
    elif strategy == "first_n_sentences":
        sentences = re.split(r"(?<=[.!?])\s+", text)
        words = []
        for s in sentences:
            candidate = " ".join(words + [s]) if words else s
            if len(candidate) > max_length:
                break
            words.append(s)
        summary = " ".join(words)
    elif strategy == "first_n_words":
        words = text.split()
        summary = " ".join(words[: max_length // 4]) if max_length // 4 > 0 else ""
        if len(words) > max_length // 4:
            summary += "..."
    else:
        raise ValueError(
            f"Unknown strategy: '{strategy}'. Valid strategies: truncate, first_n_sentences, first_n_words."
        )

    return {
        "original_length": len(text),
        "summary_length": len(summary),
        "summary": summary,
    }


@mcp.tool(
    description="Provide a concise summary of input text with configurable maximum length.",
    annotations=READ_ONLY,
)
async def text_summary(
    text: str,
    max_length: int = 200,
    strategy: str = "truncate",
    ctx: Context = None,
) -> dict[str, Any]:
    return await run_mcp_hub_authorized(
        ctx, "text_summary", _text_summary_impl, text, max_length, strategy
    )


# ── Count Words ──────────────────────────────────────────────────────
class CountWordsInput(BaseModel):
    text: str = Field(..., description="Input text to analyze", min_length=1)
    language: str = Field(
        "en",
        description="Language for word counting: 'en' (English), 'vi' (Vietnamese), 'zh' (Chinese), 'ja' (Japanese).",
    )


def _count_words_impl(text: str, language: str) -> dict[str, Any]:
    if language == "en":
        words = text.split()
    elif language == "vi":
        # Vietnamese word segmentation approximation
        words = re.findall(r"[^\s]+", text)
    elif language == "zh":
        # Chinese: each character is roughly a word; use simple approach
        words = list(text)
    elif language == "ja":
        # Japanese: approximate by removing spaces and counting segments
        words = re.findall(r"[^\s]+", text)
    else:
        words = text.split()

    sentences = len(re.findall(r"[.!?]+\s*", text)) or (1 if text.strip() else 0)
    paragraphs = len([p for p in text.split("\n\n") if p.strip()]) or (1 if text.strip() else 0)

    return {
        "words": len(words),
        "characters": len(text),
        "characters_no_spaces": len(text.replace(" ", "")),
        "sentences": sentences,
        "paragraphs": paragraphs,
        "reading_time_minutes": max(1, len(words) / 200),
    }


@mcp.tool(
    description="Count words, characters, sentences, and paragraphs in input text with optional language-specific handling.",
    annotations=READ_ONLY,
)
async def count_words(
    text: str,
    language: str = "en",
    ctx: Context = None,
) -> dict[str, Any]:
    return await run_mcp_hub_authorized(
        ctx, "count_words", _count_words_impl, text, language
    )


# ── Validate Email ───────────────────────────────────────────────────
class ValidateEmailInput(BaseModel):
    email: str = Field(..., description="Email address to validate")
    check_dns: bool = Field(
        False,
        description="Also check if the domain has MX records (requires network access).",
    )


def _validate_email_impl(email: str, check_dns: bool) -> dict[str, Any]:
    reasons = []

    # Basic format check
    if not email:
        reasons.append("empty_email")
        return {
            "valid": False,
            "reasons": reasons,
            "suggestions": [],
        }

    # RFC 5322 simplified pattern
    pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
    if re.match(pattern, email):
        reasons.append("valid_format")
    else:
        reasons.append("invalid_format")
        # Provide suggestions
        suggestions = []
        if "@" not in email:
            suggestions.append("Add an '@' symbol between local part and domain")
        else:
            local, _, domain = email.partition("@")
            if not local:
                suggestions.append("Add a local part before '@'")
            if not domain:
                suggestions.append("Add a domain after '@'")
            elif "." not in domain:
                suggestions.append("Domain must contain a dot (e.g., example.com)")
            elif domain.endswith("."):
                suggestions.append("Domain should not end with a dot")
        return {
            "valid": False,
            "reasons": reasons,
            "suggestions": suggestions,
        }

    # Check DNS
    domain_mx_exists = None
    if check_dns:
        try:
            import socket

            domain = email.split("@")[1]
            mx_records = socket.getmxrr(domain)
            domain_mx_exists = bool(mx_records)
            if domain_mx_exists:
                reasons.append("mx_record_exists")
            else:
                reasons.append("no_mx_record")
        except Exception:
            domain_mx_exists = None
            reasons.append("error_dns_lookup")

    return {
        "valid": True,
        "reasons": reasons,
        "suggestions": [],
        "domain_mx_exists": domain_mx_exists,
    }


@mcp.tool(
    description="Validate an email address format and optionally check domain existence via DNS MX record lookup.",
    annotations=READ_ONLY,
)
async def validate_email(
    email: str,
    check_dns: bool = False,
    ctx: Context = None,
) -> dict[str, Any]:
    return await run_mcp_hub_authorized(
        ctx, "validate_email", _validate_email_impl, email, check_dns
    )


# ── Encode Base64 ────────────────────────────────────────────────────
class EncodeBase64Input(BaseModel):
    input: str = Field(..., description="Text to encode to Base64")
    encoding: str = Field(
        "utf-8",
        description="Character encoding for the input text (e.g., 'utf-8', 'ascii', 'latin-1').",
    )


def _encode_base64_impl(input_text: str, encoding: str) -> dict[str, Any]:
    try:
        encoded_bytes = base64.b64encode(input_text.encode(encoding))
    except (LookupError, UnicodeEncodeError) as exc:
        raise ValueError(
            f"Invalid encoding '{encoding}': {exc}. Try 'utf-8', 'ascii', 'latin-1', or another standard encoding."
        )

    return {
        "original_length": len(input_text),
        "encoded": encoded_bytes.decode("ascii"),
        "encoding": encoding,
    }


@mcp.tool(
    description="Encode text or binary data to Base64 representation.",
    annotations=READ_ONLY,
)
async def encode_base64(
    input: str,
    encoding: str = "utf-8",
    ctx: Context = None,
) -> dict[str, Any]:
    return await run_mcp_hub_authorized(
        ctx, "encode_base64", _encode_base64_impl, input, encoding
    )


# ── Decode Base64 ────────────────────────────────────────────────────
class DecodeBase64Input(BaseModel):
    input: str = Field(..., description="Base64-encoded string to decode")
    encoding: str = Field(
        "utf-8",
        description="Character encoding for the decoded output (e.g., 'utf-8', 'ascii', 'latin-1').",
    )


def _decode_base64_impl(input_text: str, encoding: str) -> dict[str, Any]:
    try:
        decoded_bytes = base64.b64decode(input_text)
    except Exception as exc:
        raise ValueError(
            f"Invalid Base64 input: {exc}. Ensure the string contains only valid Base64 characters (A-Z, a-z, 0-9, +, /) and proper padding (=)."
        )

    try:
        decoded_text = decoded_bytes.decode(encoding)
    except (LookupError, UnicodeDecodeError) as exc:
        raise ValueError(
            f"Cannot decode with encoding '{encoding}': {exc}. Try 'utf-8', 'ascii', or 'latin-1'."
        )

    return {
        "decoded": decoded_text,
        "decoded_length": len(decoded_text),
        "encoding": encoding,
    }


@mcp.tool(
    description="Decode a Base64-encoded string back to original text or binary data.",
    annotations=READ_ONLY,
)
async def decode_base64(
    input: str,
    encoding: str = "utf-8",
    ctx: Context = None,
) -> dict[str, Any]:
    return await run_mcp_hub_authorized(
        ctx, "decode_base64", _decode_base64_impl, input, encoding
    )


def main() -> None:
    """Entry point for running the utility MCP server."""
    mcp.run()


if __name__ == "__main__":
    main()
