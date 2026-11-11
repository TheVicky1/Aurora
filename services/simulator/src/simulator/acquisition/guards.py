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
        "data.lroc.im-ldi.com",
        "wms.lroc.asu.edu",
        "lroc.sese.asu.edu",
        "naif.jpl.nasa.gov",
        "zenodo.org",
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
    "kaguya",
    "chandrayaan",
    "mini-sar",
    "robbins",
    "usgs",
)

LROC_WEB_MEDIA_PREFIXES: tuple[str, ...] = (
    "/gallery",
    "/featured",
    "/news",
    "/curated",
    "/posts",
    "/about",
)

HTML_XML_CONTENT_TYPES: frozenset[str] = frozenset(
    {
        "text/html",
        "application/xhtml+xml",
        "text/xml",
        "application/xml",
    }
)


def validate_acquisition_url(url: str, *, allow_conditional_zenodo: bool = False) -> str:
    """Enforce HTTPS, NASA host allowlist, and G2 excluded-dataset URL blocking."""
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        raise AcquisitionGovernanceError("Acquisition requires a valid https:// URL.")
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

    raw_lower = url.lower()
    unquoted_lower = unquote(url).lower()
    normalized_url = re.sub(r"[_\s]+", "-", unquoted_lower)
    for blocked in BLOCKED_URL_SUBSTRINGS:
        blocked_norm = re.sub(r"[_\s]+", "-", blocked)
        if blocked in raw_lower or blocked in unquoted_lower or blocked_norm in normalized_url:
            raise AcquisitionGovernanceError(
                f"URL blocked by G2-DEC-001..008 policy: matches excluded pattern '{blocked}'."
            )

    path_lower = unquote(parsed.path).lower()
    if host in {"lroc.sese.asu.edu", "wms.lroc.asu.edu", "data.lroc.im-ldi.com"}:
        if any(path_lower.startswith(prefix) for prefix in LROC_WEB_MEDIA_PREFIXES):
            raise AcquisitionGovernanceError(
                "G2-DEC-008 violation: LROC curated web/gallery media URLs are excluded."
            )
        if "/data/" not in path_lower:
            raise AcquisitionGovernanceError(
                "G2-DEC-008 requirement: LROC scientific inputs must originate under PDS /data/."
            )
    return parsed.geturl()


def validate_redirect_chain(urls: Sequence[str], *, allow_conditional_zenodo: bool = False) -> None:
    """Validate every URL along an HTTP redirect chain against G2 governance rules."""
    if not urls:
        raise AcquisitionGovernanceError("Redirect chain cannot be empty.")
    for hop in urls:
        validate_acquisition_url(hop, allow_conditional_zenodo=allow_conditional_zenodo)


def validate_http_response_preflight(
    status_code: int,
    content_type: str | None,
    content_length: int | None,
    *,
    expect_binary_raster: bool = True,
    max_bytes: int | None = None,
) -> None:
    """Reject HTTP errors and soft-404 HTML/XML error pages prior to writing destination files."""
    if status_code not in {200, 206}:
        raise AcquisitionGovernanceError(
            f"Unexpected HTTP status {status_code}; expected 200 or 206."
        )
    if content_type is not None and expect_binary_raster:
        mime = content_type.split(";", 1)[0].strip().lower()
        if mime in HTML_XML_CONTENT_TYPES or mime.startswith("text/html"):
            raise AcquisitionGovernanceError(
                f"Soft-404 / deceptive payload blocked: Content-Type '{mime}' for binary target."
            )
    if max_bytes is not None and content_length is not None and content_length > max_bytes:
        raise AcquisitionGovernanceError(
            f"Payload size {content_length} B exceeds configured maximum {max_bytes} B."
        )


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
