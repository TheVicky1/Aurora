"""URL governance allowlists/denylists, soft-404 preflight, and zip-slip guards."""

from __future__ import annotations

import os
import re
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlparse


class AcquisitionGovernanceError(ValueError):
    """Raised when a remote source, redirect, payload, or archive entry violates G2/G3 rules."""


APPROVED_NASA_HOSTS: frozenset[str] = frozenset(
    {
        "pgda.gsfc.nasa.gov",
        "pds-geosciences.wustl.edu",
        "pds-imaging.jpl.nasa.gov",
        "pds.nasa.gov",
        "pds.mcp.nasa.gov",
        "pds.lroc.im-ldi.com",
        "lroc.im-ldi.com",
        "data.lroc.im-ldi.com",
        "wms.lroc.asu.edu",
        "lroc.sese.asu.edu",
        "naif.jpl.nasa.gov",
        "zenodo.org",
    }
)

_LROC_HOSTS: frozenset[str] = frozenset(
    {
        "lroc.sese.asu.edu",
        "wms.lroc.asu.edu",
        "data.lroc.im-ldi.com",
        "pds.lroc.im-ldi.com",
        "lroc.im-ldi.com",
        "pds.mcp.nasa.gov",
    }
)

BLOCKED_HOSTS: frozenset[str] = frozenset(
    {
        "imbrium.mit.edu",
    }
)

BLOCKED_URL_SUBSTRINGS: tuple[str, ...] = (
    "sldem2015",
    "wac_gld100",
    "wac_cshade",
    "/clones/",
    "pgda-78-clones",
    "pgda_78_clones",
    "lrolen_",
    "lro-l-lend",
    "/lend/",
    "bistatic",
    "browse/lola_gdr",
    "gdrvis",
    "browinfo",
    "atlases/psr",
    "_0001_err",
    "kaguya",
    "selene",
    "chandrayaan",
    "mini-sar",
    "robbins",
    "usgs",
)

ALLOWED_CROSS_HOST_REDIRECTS: frozenset[tuple[str, str]] = frozenset(
    {
        ("pds.lroc.im-ldi.com", "pds.mcp.nasa.gov"),
        ("lroc.sese.asu.edu", "pds.lroc.im-ldi.com"),
        ("lroc.sese.asu.edu", "pds.mcp.nasa.gov"),
        ("www.lroc.asu.edu", "pds.lroc.im-ldi.com"),
        ("www.lroc.asu.edu", "pds.mcp.nasa.gov"),
    }
)

MAX_REDIRECT_HOPS: int = 5

LROC_WEB_MEDIA_PREFIXES: tuple[str, ...] = (
    "/gallery",
    "/featured",
    "/news",
    "/curated",
    "/posts",
    "/about",
    "/educat",
    "/press",
)

HTML_XML_CONTENT_TYPES: frozenset[str] = frozenset(
    {
        "text/html",
        "application/xhtml+xml",
        "text/xml",
        "application/xml",
    }
)

_ZENODO_RECORDS_RE = re.compile(r"^/(?:api/)?records/\d+/files/.+")


def _recursive_unquote(value: str, *, max_passes: int = 4) -> str:
    """Iteratively decode percent-encodings and fail closed on obfuscated nested encoding."""
    current = value
    for _ in range(max_passes):
        decoded = unquote(current)
        if decoded == current:
            return current
        current = decoded
    if unquote(current) != current:
        raise AcquisitionGovernanceError(
            "Obfuscated multi-layer percent-encoding rejected in acquisition URL."
        )
    return current


def validate_acquisition_url(url: str, *, allow_conditional_zenodo: bool = False) -> str:
    """Enforce HTTPS, NASA host allowlists, narrow host paths, and G2 excluded-dataset blocks."""
    cleaned = url.strip()
    if any(ch in cleaned for ch in ("\x00", "\r", "\n", "\\")):
        raise AcquisitionGovernanceError(
            "Unsafe control characters or backslash in acquisition URL."
        )

    parsed = urlparse(cleaned)
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        raise AcquisitionGovernanceError("Acquisition requires a valid https:// URL.")
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise AcquisitionGovernanceError("Userinfo credentials are prohibited in acquisition URLs.")
    try:
        port = parsed.port
    except ValueError as error:
        raise AcquisitionGovernanceError("Malformed port in acquisition URL.") from error
    if port not in {None, 443}:
        raise AcquisitionGovernanceError(f"Non-standard HTTPS port {port} is prohibited.")

    host = (parsed.hostname or "").lower()
    if host in BLOCKED_HOSTS:
        raise AcquisitionGovernanceError(f"Host '{host}' is explicitly blocked by G2 governance.")
    if host not in APPROVED_NASA_HOSTS:
        raise AcquisitionGovernanceError(
            f"Host '{host}' is outside the G2 approved NASA/conditional source allowlist."
        )
    if host == "zenodo.org" and not allow_conditional_zenodo:
        raise AcquisitionGovernanceError(
            "Zenodo host requires explicit conditional PGDA-104 review authorization (G2-DEC-007)."
        )

    raw_lower = cleaned.lower()
    unquoted_lower = _recursive_unquote(cleaned).lower()
    normalized_url = re.sub(r"[_\s]+", "-", unquoted_lower)
    for blocked in BLOCKED_URL_SUBSTRINGS:
        blocked_norm = re.sub(r"[_\s]+", "-", blocked)
        if blocked in raw_lower or blocked in unquoted_lower or blocked_norm in normalized_url:
            raise AcquisitionGovernanceError(
                f"URL blocked by G2-DEC-001..008 policy: matches excluded pattern '{blocked}'."
            )

    path_decoded = _recursive_unquote(parsed.path)
    if "\\" in path_decoded or "\x00" in path_decoded:
        raise AcquisitionGovernanceError("Illegal path delimiter in decoded acquisition URL path.")
    path_lower = path_decoded.lower()
    segments = [seg for seg in path_decoded.split("/") if seg]
    if any(seg in {".", ".."} for seg in segments):
        raise AcquisitionGovernanceError("Path traversal segment rejected in acquisition URL.")

    if host in _LROC_HOSTS:
        if any(path_lower.startswith(prefix) for prefix in LROC_WEB_MEDIA_PREFIXES):
            raise AcquisitionGovernanceError(
                "G2-DEC-008 violation: LROC curated web/gallery media URLs are excluded."
            )
        if "/data/" not in path_lower:
            raise AcquisitionGovernanceError(
                "G2-DEC-008 requirement: LROC scientific inputs must originate under PDS /data/."
            )
    elif host == "pgda.gsfc.nasa.gov":
        if not (path_lower.startswith("/data/") or path_lower.startswith("/products/")):
            raise AcquisitionGovernanceError(
                "PGDA acquisition URLs must target /data/ or /products/ scientific releases."
            )
    elif host in {"pds-geosciences.wustl.edu", "pds.nasa.gov"}:
        if not (
            path_lower.startswith("/lro/")
            or path_lower.startswith("/missions/lro/")
            or path_lower.startswith("/data/")
        ):
            raise AcquisitionGovernanceError(
                f"Host '{host}' URL must target approved /lro/ or /data/ directories."
            )
    elif host == "pds-imaging.jpl.nasa.gov":
        if not (
            path_lower.startswith("/data/")
            or path_lower.startswith("/volumes/")
            or path_lower.startswith("/holdings/")
        ):
            raise AcquisitionGovernanceError(
                "PDS Imaging URL must target /data/, /volumes/, or /holdings/."
            )
    elif host == "naif.jpl.nasa.gov":
        if not path_lower.startswith("/pub/naif/"):
            raise AcquisitionGovernanceError("NAIF SPICE acquisition URL must target /pub/naif/.")
    elif host == "zenodo.org" and not _ZENODO_RECORDS_RE.match(path_lower):
        raise AcquisitionGovernanceError(
            "Conditional Zenodo acquisition must target explicit /records/<id>/files/... artifacts."
        )
    return parsed.geturl()


def validate_redirect_transition(
    source_url: str,
    target_url: str,
    *,
    allow_conditional_zenodo: bool = False,
) -> str:
    """Validate a single HTTP redirect hop and block unexpected cross-host redirects."""
    validated_src = validate_acquisition_url(
        source_url, allow_conditional_zenodo=allow_conditional_zenodo
    )
    validated_dst = validate_acquisition_url(
        target_url, allow_conditional_zenodo=allow_conditional_zenodo
    )
    src_host = (urlparse(validated_src).hostname or "").lower()
    dst_host = (urlparse(validated_dst).hostname or "").lower()
    if dst_host != src_host and (src_host, dst_host) not in ALLOWED_CROSS_HOST_REDIRECTS:
        raise AcquisitionGovernanceError(
            f"Unexpected cross-host redirect blocked by governance: '{src_host}' -> '{dst_host}'."
        )
    return validated_dst


def validate_redirect_chain(
    urls: Sequence[str],
    *,
    allow_conditional_zenodo: bool = False,
    max_hops: int = MAX_REDIRECT_HOPS,
) -> None:
    """Validate every URL, hop count, and cross-host transition along an HTTP redirect chain."""
    if not urls:
        raise AcquisitionGovernanceError("Redirect chain cannot be empty.")
    if max_hops < 0:
        raise AcquisitionGovernanceError("max_hops cannot be negative.")
    if len(urls) - 1 > max_hops:
        raise AcquisitionGovernanceError(
            f"Redirect chain exceeded maximum allowed hops ({max_hops})."
        )
    validate_acquisition_url(urls[0], allow_conditional_zenodo=allow_conditional_zenodo)
    for idx in range(1, len(urls)):
        validate_redirect_transition(
            urls[idx - 1],
            urls[idx],
            allow_conditional_zenodo=allow_conditional_zenodo,
        )


def _parse_content_range(content_range: str) -> tuple[int, int, int]:
    match = re.match(r"^bytes\s+(\d+)-(\d+)/(\d+)$", content_range.strip(), flags=re.IGNORECASE)
    if match is None:
        raise AcquisitionGovernanceError(
            f"Malformed HTTP 206 Content-Range header: '{content_range}'."
        )
    start, end, total = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
    if start > end or end >= total or total <= 0:
        raise AcquisitionGovernanceError(
            f"Inconsistent HTTP 206 Content-Range bounds: '{content_range}'."
        )
    return start, end, total


def validate_http_response_preflight(
    status_code: int,
    content_type: str | None,
    content_length: int | None,
    *,
    expect_binary_raster: bool = True,
    max_bytes: int | None = None,
    content_range: str | None = None,
    expected_range_start: int = 0,
    expected_bytes: int | None = None,
    allow_xml_response: bool = False,
) -> None:
    """Reject HTTP errors, soft-404 HTML/XML, and range/size mismatches prior to disk writes."""
    if status_code not in {200, 206}:
        raise AcquisitionGovernanceError(
            f"Unexpected HTTP status {status_code}; expected 200 or 206."
        )
    if content_type is not None:
        mime = content_type.split(";", 1)[0].strip().lower()
        # Reject soft-404 HTML portals even for text assets (e.g. Site01 README portal errors).
        if mime in {"text/html", "application/xhtml+xml"} or mime.startswith("text/html"):
            raise AcquisitionGovernanceError(
                f"Soft-404 / deceptive payload blocked: Content-Type '{mime}'."
            )
        if not allow_xml_response and mime in HTML_XML_CONTENT_TYPES:
            raise AcquisitionGovernanceError(
                f"Soft-404 / deceptive XML payload blocked: Content-Type '{mime}'."
            )
        if expect_binary_raster and mime in HTML_XML_CONTENT_TYPES:
            raise AcquisitionGovernanceError(
                f"Soft-404 / deceptive payload blocked: Content-Type '{mime}' for binary target."
            )
    if status_code == 206:
        if expected_range_start > 0 and not content_range:
            raise AcquisitionGovernanceError(
                "HTTP 206 Partial Content response missing required Content-Range header."
            )
        if content_range is not None:
            start, end, total = _parse_content_range(content_range)
            if expected_range_start > 0 and start != expected_range_start:
                raise AcquisitionGovernanceError(
                    f"HTTP 206 Content-Range '{content_range}' does not match "
                    f"resumed offset {expected_range_start}."
                )
            if content_length is not None and (end - start + 1) != content_length:
                raise AcquisitionGovernanceError(
                    f"HTTP 206 Content-Range '{content_range}' disagrees with "
                    f"Content-Length {content_length}."
                )
            if expected_bytes is not None and total != expected_bytes:
                raise AcquisitionGovernanceError(
                    f"HTTP 206 total size {total} B disagrees with expected {expected_bytes} B."
                )
    elif expected_bytes is not None and content_length is not None and expected_range_start == 0:
        if content_length != expected_bytes:
            raise AcquisitionGovernanceError(
                f"HTTP 200 Content-Length {content_length} B disagrees with "
                f"expected {expected_bytes} B."
            )
    if max_bytes is not None and content_length is not None and content_length > max_bytes:
        raise AcquisitionGovernanceError(
            f"Payload size {content_length} B exceeds configured maximum {max_bytes} B."
        )


def ensure_safe_contained_target(root_dir: Path, relative_path: str) -> Path:
    """Resolve `root_dir / relative_path` safely while rejecting symlinks on every segment."""
    if "\x00" in relative_path or not relative_path.strip():
        raise AcquisitionGovernanceError("Unsafe empty or null-byte relative path.")
    normalized = relative_path.replace("\\", "/")
    if normalized.startswith("/") or (len(normalized) >= 2 and normalized[1] == ":"):
        raise AcquisitionGovernanceError(
            f"Absolute/drive relative path rejected: '{relative_path}'."
        )
    posix = PurePosixPath(normalized)
    if not posix.parts or any(part in {"", ".", ".."} for part in posix.parts):
        raise AcquisitionGovernanceError(
            f"Path-traversal or empty segment rejected: '{relative_path}'."
        )
    if root_dir.exists() and root_dir.is_symlink():
        raise AcquisitionGovernanceError(f"Symlinked root directory rejected: {root_dir}.")

    base_resolved = root_dir.resolve()
    cursor = base_resolved
    for part in posix.parts:
        cursor = cursor / part
        if cursor.exists() or cursor.is_symlink():
            if cursor.is_symlink():
                raise AcquisitionGovernanceError(
                    f"Symlink component rejected in contained path: '{relative_path}'."
                )
    resolved_target = cursor.resolve()
    try:
        resolved_target.relative_to(base_resolved)
    except ValueError as error:
        raise AcquisitionGovernanceError(
            f"Contained path escapes root directory: '{relative_path}'."
        ) from error
    return resolved_target


def validate_safe_archive_member(staging_root: Path, member_name: str) -> Path:
    """Prevent zip-slip, backslash/drive traversal, null bytes, and escaping staging_root."""
    if "\x00" in member_name or not member_name.strip():
        raise AcquisitionGovernanceError("Unsafe empty or null-byte archive member name.")
    normalized = member_name.replace("\\", "/")
    if normalized.startswith("/") or (len(normalized) >= 2 and normalized[1] == ":"):
        raise AcquisitionGovernanceError(f"Absolute/drive archive path rejected: '{member_name}'.")
    posix = PurePosixPath(normalized)
    if ".." in posix.parts:
        raise AcquisitionGovernanceError(
            f"Path-traversal archive member rejected: '{member_name}'."
        )

    root_resolved = staging_root.resolve()
    target = (root_resolved / Path(*posix.parts)).resolve()
    try:
        target.relative_to(root_resolved)
    except ValueError as error:
        raise AcquisitionGovernanceError(
            f"Archive member escapes staging root: '{member_name}'."
        ) from error
    if os.path.isabs(member_name):
        raise AcquisitionGovernanceError(f"Absolute archive member rejected: '{member_name}'.")
    return target
