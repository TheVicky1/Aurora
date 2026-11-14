"""M6 Sensitive Log, Telemetry, and Exception Sanitizer.

Prevents leakage of:
- Local filesystem paths (Windows drive letters, /home, /private, /tmp, /Users).
- Presigned URLs, credentials, tokens, and query authentication signatures.
- Raw raster elevation arrays, point arrays, and high-density terrain profile samples.
- Restricted dataset URLs (PGDA Products 78, 81, 90, 69, 104).
"""

from __future__ import annotations

import logging
import re
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse

# Regex for Windows and Unix filesystem paths
_PATH_REGEX = re.compile(
    r"(?:[A-Za-z]:\\(?:[^\s\"'<>:;,|*?]+\\?)*|\/(?:home|Users|private|tmp|var|usr)\/(?:[^\s\"'<>:;,|*?]+\/?)*)",
    re.IGNORECASE,
)

# Regex for Presigned / Authenticated URLs with tokens or signatures
_PRESIGNED_URL_REGEX = re.compile(
    r"https?:\/\/[^\s\"'<>]+\?(?:[^\s\"'<>]*?(?:Signature|AWSAccessKeyId|token|key|Expires|X-Amz-[^\s\"'&=]+)=[^\s\"'&]+[^\s\"'<>]*)",
    re.IGNORECASE,
)

# Regex for restricted PGDA raw URLs
_RESTRICTED_URL_REGEX = re.compile(
    r"https?:\/\/[^\s\"'<>]*pgda[^\s\"'<>]*\.(?:tif|dem|img|lbl|csv)",
    re.IGNORECASE,
)

_SENSITIVE_ARRAY_KEYS = {
    "elevation_grid",
    "samples",
    "raw_data",
    "horizon_elevations",
    "elevation_samples",
    "raster_buffer",
    "ray_elevations",
}


def sanitize_text(text: str) -> str:
    """Redact host file paths, presigned URLs, and restricted URLs from string text."""
    if not isinstance(text, str):
        return text

    # Redact presigned URLs first (before path matchers touch URL segments)
    redacted = _PRESIGNED_URL_REGEX.sub("[REDACTED_SECURE_URL]", text)
    # Redact restricted PGDA URLs
    redacted = _RESTRICTED_URL_REGEX.sub("[REDACTED_RESTRICTED_URL]", redacted)
    # Redact host paths
    redacted = _PATH_REGEX.sub("[REDACTED_LOCAL_PATH]", redacted)
    return redacted


def sanitize_data_structure(data: Any, *, max_depth: int = 15) -> Any:
    """Recursively scrub sensitive paths, arrays, and URLs from dictionaries or lists."""
    if max_depth <= 0:
        return "[DEPTH_EXCEEDED]"

    if isinstance(data, str):
        return sanitize_text(data)

    if isinstance(data, dict):
        sanitized_dict: dict[str, Any] = {}
        for key, value in data.items():
            clean_key = sanitize_text(str(key))
            if key in _SENSITIVE_ARRAY_KEYS and isinstance(value, (list, tuple)):
                sanitized_dict[clean_key] = f"[REDACTED_RASTER_DATA: count={len(value)}]"
            elif (
                isinstance(value, (list, tuple))
                and len(value) > 25
                and all(isinstance(x, (int, float)) for x in value[:5])
            ):
                sanitized_dict[clean_key] = f"[REDACTED_NUMERIC_ARRAY: count={len(value)}]"
            else:
                sanitized_dict[clean_key] = sanitize_data_structure(value, max_depth=max_depth - 1)
        return sanitized_dict

    if isinstance(data, (list, tuple)):
        # If homogenous long numeric array, summarize
        if len(data) > 25 and all(isinstance(x, (int, float)) for x in data[:5]):
            return f"[REDACTED_NUMERIC_ARRAY: count={len(data)}]"
        return [sanitize_data_structure(item, max_depth=max_depth - 1) for item in data]

    return data


class SanitizingLogFilter(logging.Filter):
    """Logging filter scrubbing paths, presigned URLs, and raw arrays from all log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = sanitize_text(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = sanitize_data_structure(record.args)
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    sanitize_text(a) if isinstance(a, str) else sanitize_data_structure(a)
                    for a in record.args
                )
        return True


def install_sanitizing_logger() -> None:
    """Install SanitizingLogFilter onto the root and aurora logger handlers."""
    filt = SanitizingLogFilter()
    root_logger = logging.getLogger()
    for handler in root_logger.handlers:
        handler.addFilter(filt)
    aurora_logger = logging.getLogger("aurora")
    aurora_logger.addFilter(filt)


async def sanitized_unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Sanitized global exception handler preventing stack traces or local paths from egressing."""
    error_type = exc.__class__.__name__
    clean_message = sanitize_text(str(exc))
    logging.getLogger("aurora.api").error(
        "Unhandled exception in %s: %s: %s", request.url.path, error_type, clean_message
    )
    return JSONResponse(
        status_code=500,
        content={
            "detail": {
                "code": "internal_server_error",
                "message": (
                    "An internal server error occurred. Telemetry has been safely sanitized per M6."
                ),
                "error_type": error_type,
            }
        },
        headers={
            "Cache-Control": "no-store, private",
            "X-Content-Type-Options": "nosniff",
            "X-Aurora-Provenance-Verified": "false",
        },
    )
