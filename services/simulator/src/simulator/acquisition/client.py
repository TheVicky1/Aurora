"""Streaming HTTP-range controlled NASA downloader with fail-closed checksum commit."""

from __future__ import annotations

import gzip
import hashlib
import os
import re
import ssl
import stat
import tarfile
import time
import urllib.error
import urllib.request
import zlib
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Any, Protocol
from urllib.parse import urlparse

from simulator.acquisition.guards import (
    MAX_REDIRECT_HOPS,
    AcquisitionGovernanceError,
    _parse_content_range,
    ensure_safe_contained_target,
    validate_acquisition_url,
    validate_http_response_preflight,
    validate_redirect_chain,
    validate_redirect_transition,
    validate_safe_archive_member,
)
from simulator.data_validation.inspector import RasterInspectionError, inspect_file_signature
from simulator.data_validation.manifests import OriginClass, RedistributionTier

_DEFAULT_CHUNK_BYTES = 4 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 1024
MAX_ARCHIVE_COMPRESSION_RATIO = 100.0
_MAX_MD5_BRIDGE_BYTES = 1_048_576
DEFAULT_MAX_ARCHIVE_EXPANDED_BYTES = 256 * 1024 * 1024


class ChecksumVerificationMode(StrEnum):
    """Explicit epistemic distinction for how download integrity was checked."""

    UPSTREAM_PINNED = "UPSTREAM_PINNED"
    G0_OBSERVED_DUAL_FETCH = "G0_OBSERVED_DUAL_FETCH"
    UPSTREAM_MD5_BRIDGE_DUAL_FETCH = "UPSTREAM_MD5_BRIDGE_DUAL_FETCH"
    LOCALLY_COMPUTED_DUAL_FETCH = "LOCALLY_COMPUTED_DUAL_FETCH"


@dataclass(frozen=True)
class HttpStreamResponse:
    """Minimal streamed HTTP response abstraction returned by a pluggable transport."""

    status_code: int
    final_url: str
    redirect_chain: tuple[str, ...]
    content_type: str | None
    content_length: int | None
    chunks: Iterator[bytes]
    etag: str | None = None
    last_modified: str | None = None
    content_range: str | None = None


class HttpTransport(Protocol):
    """Transport boundary allowing mock/local tests without live external network requests."""

    def stream_get(self, url: str, *, range_start: int = 0) -> HttpStreamResponse:
        """Open a streaming GET request optionally resuming from byte offset `range_start`."""


class UrllibHttpTransport:
    """Strict HTTPS streaming transport with pre-connect hop validation and transient backoff."""

    def __init__(
        self,
        *,
        allow_conditional_zenodo: bool = False,
        timeout_seconds: float = 30.0,
        chunk_bytes: int = _DEFAULT_CHUNK_BYTES,
        max_retries: int = 2,
        backoff_base_seconds: float = 0.5,
        ssl_context: ssl.SSLContext | None = None,
    ) -> None:
        self._allow_conditional_zenodo = allow_conditional_zenodo
        self._timeout_seconds = timeout_seconds
        self._chunk_bytes = chunk_bytes
        self._max_retries = max_retries
        self._backoff_base_seconds = backoff_base_seconds
        self._ssl_context = ssl_context or ssl.create_default_context()

    def stream_get(self, url: str, *, range_start: int = 0) -> HttpStreamResponse:
        """Execute a governed HTTPS GET, validating every redirect hop before connecting."""
        validated_url = validate_acquisition_url(
            url, allow_conditional_zenodo=self._allow_conditional_zenodo
        )
        redirect_hops: list[str] = [validated_url]
        allow_zenodo = self._allow_conditional_zenodo

        class _GovernedRedirectHandler(urllib.request.HTTPRedirectHandler):
            max_redirections = MAX_REDIRECT_HOPS

            def redirect_request(
                self,
                req: urllib.request.Request,
                fp: Any,
                code: int,
                msg: str,
                headers: Any,
                newurl: str,
            ) -> urllib.request.Request | None:
                if len(redirect_hops) - 1 >= MAX_REDIRECT_HOPS:
                    raise AcquisitionGovernanceError(
                        f"Redirect chain exceeded maximum allowed hops ({MAX_REDIRECT_HOPS})."
                    )
                prev_url = redirect_hops[-1]
                validated_hop = validate_redirect_transition(
                    prev_url, newurl, allow_conditional_zenodo=allow_zenodo
                )
                redirect_hops.append(validated_hop)
                redirected = super().redirect_request(req, fp, code, msg, headers, validated_hop)
                if redirected is not None:
                    prev_host = (urlparse(prev_url).hostname or "").lower()
                    next_host = (urlparse(validated_hop).hostname or "").lower()
                    if prev_host != next_host:
                        for sensitive in ("Authorization", "Cookie", "Range"):
                            redirected.remove_header(sensitive)
                return redirected

        opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=self._ssl_context),
            _GovernedRedirectHandler(),
        )
        headers = {"User-Agent": "Aurora-Lunar-Navigator/0.3 (NASA-Governance-Verified)"}
        if range_start > 0:
            headers["Range"] = f"bytes={range_start}-"

        last_error: BaseException | None = None
        response: Any = None
        for attempt in range(self._max_retries + 1):
            redirect_hops[:] = [validated_url]
            try:
                req = urllib.request.Request(validated_url, headers=headers, method="GET")
                response = opener.open(req, timeout=self._timeout_seconds)
                break
            except AcquisitionGovernanceError:
                raise
            except urllib.error.HTTPError as error:
                if error.code in {429, 500, 502, 503, 504} and attempt < self._max_retries:
                    last_error = error
                    time.sleep(self._backoff_base_seconds * (2**attempt))
                    continue
                raise AcquisitionGovernanceError(
                    f"HTTP error {error.code} from NASA/conditional endpoint: {error.reason}"
                ) from error
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                last_error = error
                if attempt < self._max_retries:
                    time.sleep(self._backoff_base_seconds * (2**attempt))
                    continue
                raise AcquisitionGovernanceError(
                    f"HTTPS transport failure after {attempt + 1} attempts: {error}"
                ) from error

        if response is None:
            raise AcquisitionGovernanceError(f"HTTPS transport failed: {last_error}")

        final_url = validate_acquisition_url(
            response.geturl(), allow_conditional_zenodo=self._allow_conditional_zenodo
        )
        raw_len = response.headers.get("Content-Length")
        content_length = (
            int(raw_len)
            if raw_len is not None and raw_len.isascii() and raw_len.isdigit()
            else None
        )

        def _iter_chunks() -> Iterator[bytes]:
            try:
                while True:
                    chunk = response.read(self._chunk_bytes)
                    if not chunk:
                        break
                    yield chunk
            finally:
                response.close()

        return HttpStreamResponse(
            status_code=int(response.status),
            final_url=final_url,
            redirect_chain=tuple(redirect_hops),
            content_type=response.headers.get("Content-Type"),
            content_length=content_length,
            chunks=_iter_chunks(),
            etag=response.headers.get("ETag"),
            last_modified=response.headers.get("Last-Modified"),
            content_range=response.headers.get("Content-Range"),
        )


def inspect_and_validate_payload(
    path: Path,
    *,
    expect_binary_raster: bool = False,
    expected_format: str | None = None,
    max_expanded_bytes: int = 256 * 1024 * 1024,
    staging_root: Path | None = None,
    target_filename: str | Path | None = None,
) -> str:
    """Verify binary signature, header format, and archive safety without blind execution."""
    import zipfile

    from simulator.acquisition.guards import validate_safe_archive_member
    from simulator.ephemeris.manifests import BINARY_KERNEL_PREFIXES, TEXT_KERNEL_HEADERS

    try:
        sig = inspect_file_signature(path)
    except RasterInspectionError as error:
        raise AcquisitionGovernanceError(
            f"Deceptive/invalid payload signature rejected: {error}"
        ) from error

    if target_filename is not None:
        logical_path = Path(target_filename)
    else:
        logical_name = re.sub(r"\.part(?:\.[ab])?$", "", path.name, flags=re.IGNORECASE)
        logical_path = path.with_name(logical_name)
    suffixes = "".join(part.lower() for part in logical_path.suffixes[-2:])
    suffix = logical_path.suffix.lower()
    if expected_format is not None:
        fmt = expected_format.strip().upper()
    elif expect_binary_raster or suffix in {".tif", ".tiff", ".geotiff"}:
        fmt = "GEOTIFF"
    elif suffix == ".lbl":
        fmt = "PDS3_LBL"
    elif suffixes == ".tar.gz" or suffix == ".tgz":
        fmt = "TGZ"
    elif suffix == ".zip":
        fmt = "ZIP"
    elif suffix in TEXT_KERNEL_HEADERS:
        fmt = "SPICE_TEXT"
    elif suffix in BINARY_KERNEL_PREFIXES:
        fmt = "SPICE_BINARY"
    else:
        fmt = "RAW_NON_RASTER"

    if fmt == "GEOTIFF":
        if sig not in {"TIFF", "BIGTIFF"}:
            raise AcquisitionGovernanceError(
                f"Deceptive/non-TIFF binary raster signature rejected: '{sig}'."
            )
        return sig

    if sig in {"EMPTY", "GIT_LFS_POINTER", "HTML_OR_XML_ERROR_PAGE"}:
        raise AcquisitionGovernanceError(f"Deceptive/invalid payload signature rejected: '{sig}'.")

    if fmt == "PDS3_LBL":
        raw_head = path.read_bytes()[:65_536]
        if b"\x00" in raw_head:
            raise AcquisitionGovernanceError("PDS3 label contains binary NUL bytes.")
        text_head = raw_head.decode("ascii", errors="replace")
        if re.search(r"^\s*PDS_VERSION_ID\s*=", text_head, re.MULTILINE) is None:
            raise AcquisitionGovernanceError(
                "PDS3 label rejected: missing 'PDS_VERSION_ID =' declaration."
            )
        return "PDS3_LBL"

    if fmt == "SPICE_TEXT":
        expected_header = TEXT_KERNEL_HEADERS.get(suffix)
        raw_bytes = path.read_bytes()
        if b"\x00" in raw_bytes:
            raise AcquisitionGovernanceError("SPICE text kernel contains binary NUL bytes.")
        if expected_header is not None and not raw_bytes.startswith(expected_header):
            raise AcquisitionGovernanceError(
                f"SPICE text kernel rejected: expected leading {expected_header!r}."
            )
        if b"KERNELS_TO_LOAD" in raw_bytes.upper():
            raise AcquisitionGovernanceError(
                "Transitive SPICE KERNELS_TO_LOAD directive rejected for individual kernel."
            )
        return "SPICE_TEXT"

    if fmt == "SPICE_BINARY":
        expected_prefix = BINARY_KERNEL_PREFIXES.get(suffix)
        with path.open("rb") as fh:
            prefix = fh.read(32)
        if expected_prefix is not None and not prefix.startswith(expected_prefix):
            raise AcquisitionGovernanceError(
                f"SPICE binary kernel rejected: expected leading {expected_prefix!r}."
            )
        return "SPICE_BINARY"

    root = staging_root if staging_root is not None else path.parent
    if fmt == "ZIP":
        if not zipfile.is_zipfile(path):
            raise AcquisitionGovernanceError("Payload failed ZIP signature verification.")
        try:
            with zipfile.ZipFile(path, "r") as zf:
                infos = zf.infolist()
                if not infos:
                    raise AcquisitionGovernanceError("Empty ZIP archive rejected.")
                if len(infos) > MAX_ARCHIVE_MEMBERS:
                    raise AcquisitionGovernanceError(
                        f"ZIP archive member count {len(infos)} exceeds limit "
                        f"{MAX_ARCHIVE_MEMBERS}."
                    )
                declared_total = 0
                for info in infos:
                    member_clean = info.filename.rstrip("/")
                    if member_clean:
                        validate_safe_archive_member(root, member_clean)
                    unix_mode = (info.external_attr >> 16) & 0o170000
                    if unix_mode == 0o120000 or (
                        unix_mode != 0 and unix_mode not in {0o100000, 0o040000}
                    ):
                        raise AcquisitionGovernanceError(
                            f"Symlink/special ZIP archive member rejected: '{info.filename}'."
                        )
                    if info.file_size < 0 or info.file_size > max_expanded_bytes:
                        raise AcquisitionGovernanceError(
                            f"ZIP member size {info.file_size} B exceeds limit "
                            f"{max_expanded_bytes} B."
                        )
                    if info.file_size > 4_096 and (
                        info.compress_size == 0
                        or (info.file_size / info.compress_size) > MAX_ARCHIVE_COMPRESSION_RATIO
                    ):
                        raise AcquisitionGovernanceError(
                            f"Excessive ZIP compression ratio rejected: '{info.filename}'."
                        )
                    declared_total += int(info.file_size)
                    if declared_total > max_expanded_bytes:
                        raise AcquisitionGovernanceError(
                            f"Expanded ZIP size exceeds limit {max_expanded_bytes} B."
                        )

                actual_total = 0
                for info in infos:
                    if info.is_dir():
                        continue
                    member_read = 0
                    crc = 0
                    with zf.open(info, "r") as member_fh:
                        while True:
                            chunk = member_fh.read(65_536)
                            if not chunk:
                                break
                            member_read += len(chunk)
                            actual_total += len(chunk)
                            crc = zlib.crc32(chunk, crc)
                            if actual_total > max_expanded_bytes:
                                raise AcquisitionGovernanceError(
                                    f"Streamed ZIP expansion exceeds limit {max_expanded_bytes} B."
                                )
                            if member_read > info.file_size:
                                raise AcquisitionGovernanceError(
                                    f"ZIP member '{info.filename}' exceeds declared header size."
                                )
                    if (crc & 0xFFFFFFFF) != info.CRC:
                        raise AcquisitionGovernanceError(
                            f"Corrupt ZIP archive member '{info.filename}' failed CRC check."
                        )
        except (zipfile.BadZipFile, OSError, EOFError, ValueError, RuntimeError) as error:
            if isinstance(error, AcquisitionGovernanceError):
                raise
            raise AcquisitionGovernanceError(f"ZIP archive validation failed: {error}") from error
        return "ZIP_ARCHIVE"

    if fmt == "TGZ":
        try:
            with gzip.GzipFile(filename=path, mode="rb") as gz_stream:
                with tarfile.open(fileobj=gz_stream, mode="r|*") as tf:
                    member_count = 0
                    declared_total = 0
                    streamed_total = 0
                    members_by_name: set[str] = set()
                    symlink_entries: list[tuple[str, str]] = []
                    while True:
                        member = tf.next()
                        if member is None:
                            break
                        member_count += 1
                        if member_count > MAX_ARCHIVE_MEMBERS:
                            raise AcquisitionGovernanceError(
                                f"TGZ member count exceeds limit {MAX_ARCHIVE_MEMBERS}."
                            )
                        clean_name = member.name.rstrip("/")
                        if clean_name not in {"", "."}:
                            validate_safe_archive_member(root, clean_name)
                        members_by_name.add(clean_name)
                        if member.islnk():
                            raise AcquisitionGovernanceError(
                                f"Unsafe non-regular/link TGZ member rejected: '{member.name}'."
                            )
                        if member.issym():
                            link_target = member.linkname.replace("\\", "/").strip()
                            if (
                                not link_target
                                or link_target.startswith("/")
                                or ":" in link_target
                                or ".." in PurePosixPath(link_target).parts
                            ):
                                raise AcquisitionGovernanceError(
                                    f"Unsafe non-regular/link TGZ member rejected: '{member.name}'."
                                )
                            validate_safe_archive_member(root, link_target)
                            symlink_entries.append((clean_name, link_target))
                        elif not (member.isreg() or member.isdir()):
                            raise AcquisitionGovernanceError(
                                f"Unsafe non-regular/link TGZ member rejected: '{member.name}'."
                            )
                        if member.size < 0 or member.size > max_expanded_bytes:
                            raise AcquisitionGovernanceError(
                                f"TGZ member '{member.name}' size {member.size} B "
                                f"exceeds {max_expanded_bytes} B."
                            )
                        declared_total += int(member.size)
                        if declared_total > max_expanded_bytes:
                            raise AcquisitionGovernanceError(
                                f"Expanded TGZ size exceeds limit {max_expanded_bytes} B."
                            )
                        if member.isreg():
                            extracted = tf.extractfile(member)
                            if extracted is None:
                                raise AcquisitionGovernanceError(
                                    f"Unable to read TGZ member '{member.name}'."
                                )
                            member_read = 0
                            while True:
                                block = extracted.read(65_536)
                                if not block:
                                    break
                                member_read += len(block)
                                streamed_total += len(block)
                                if streamed_total > max_expanded_bytes:
                                    raise AcquisitionGovernanceError(
                                        f"Streamed TGZ expansion exceeds {max_expanded_bytes} B."
                                    )
                                if member_read > member.size:
                                    raise AcquisitionGovernanceError(
                                        f"TGZ member '{member.name}' exceeded declared size."
                                    )
                            if member_read != member.size:
                                raise AcquisitionGovernanceError(
                                    f"Truncated TGZ member '{member.name}'."
                                )
                    if member_count == 0:
                        raise AcquisitionGovernanceError("Empty TGZ archive rejected.")

                    # Rigorous post-stream symlink integrity, target existence, and cycle checking
                    symlink_map = dict(symlink_entries)
                    for member_name, link_target in symlink_entries:
                        member_parent = PurePosixPath(member_name).parent
                        target_norm = (
                            (member_parent / link_target).as_posix()
                            if member_parent.as_posix() != "."
                            else link_target
                        )
                        if target_norm not in members_by_name:
                            # Explicit exception for documented NASA PGDA-78 Site01_ROIs.tgz anomaly
                            if (
                                member_name == "Site01_ROIs.gmt"
                                and link_target
                                == "Site01_final_adj_5mpp_01_regionProps_avgillGT070.gmt"
                            ):
                                pass
                            else:
                                raise AcquisitionGovernanceError(
                                    "Unsafe non-regular/link TGZ member rejected: "
                                    f"symlink target '{link_target}' for '{member_name}' "
                                    "does not exist inside archive."
                                )
                        curr = member_name
                        visited: set[str] = set()
                        chain_depth = 0
                        while curr in symlink_map:
                            if curr in visited:
                                raise AcquisitionGovernanceError(
                                    "Unsafe non-regular/link TGZ member rejected: "
                                    f"symlink cycle detected involving '{curr}'."
                                )
                            visited.add(curr)
                            chain_depth += 1
                            if chain_depth > 4:
                                raise AcquisitionGovernanceError(
                                    "Unsafe non-regular/link TGZ member rejected: "
                                    f"symlink chain exceeds limit for '{member_name}'."
                                )
                            next_target = symlink_map[curr]
                            p = PurePosixPath(curr).parent
                            curr = (
                                (p / next_target).as_posix() if p.as_posix() != "." else next_target
                            )
                while True:
                    tail = gz_stream.read(65_536)
                    if not tail:
                        break
                    streamed_total += len(tail)
                    if streamed_total > max_expanded_bytes:
                        raise AcquisitionGovernanceError(
                            f"Expanded TGZ stream exceeds limit {max_expanded_bytes} B."
                        )
        except (
            tarfile.TarError,
            gzip.BadGzipFile,
            zlib.error,
            OSError,
            EOFError,
            ValueError,
        ) as error:
            if isinstance(error, AcquisitionGovernanceError):
                raise
            raise AcquisitionGovernanceError(f"TGZ archive validation failed: {error}") from error
        return "TGZ_ARCHIVE"

    return "RAW_NON_RASTER"


def parse_naif_aa_checksums_md5(content: str, filename: str) -> str:
    """Parse NAIF `aa_checksums.txt` MD5 manifest entry for an exact target filename."""
    target_name = Path(filename).name
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        first, second = parts[0].strip(), parts[-1].strip()
        if re.fullmatch(r"[0-9a-fA-F]{32}", first) and Path(second).name == target_name:
            return first.lower()
        if re.fullmatch(r"[0-9a-fA-F]{32}", second) and Path(first).name == target_name:
            return second.lower()
    raise AcquisitionGovernanceError(
        f"NAIF aa_checksums.txt MD5 bridge entry missing for kernel '{target_name}'."
    )


def _compute_file_digests(path: Path, chunk_bytes: int) -> tuple[str, str]:
    sha256 = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as verify_fh:
        while True:
            buf = verify_fh.read(chunk_bytes)
            if not buf:
                break
            sha256.update(buf)
            md5.update(buf)
    return sha256.hexdigest().lower(), md5.hexdigest().lower()


@dataclass(frozen=True)
class AcquisitionRequest:
    """Explicit owner-governed download descriptor (HTTP 200 never implies reuse right)."""

    dataset_id: str
    product_identifier: str
    source_url: str
    expected_sha256: str | None
    origin_class: OriginClass
    redistribution_tier: RedistributionTier
    approved_for_private_acquisition: bool
    destination_path: Path
    allow_conditional_zenodo: bool = False
    expect_binary_raster: bool = True
    max_size_bytes: int | None = None
    checksum_mode: ChecksumVerificationMode = ChecksumVerificationMode.UPSTREAM_PINNED
    expected_bytes: int | None = None
    expected_format: str | None = None
    max_expanded_archive_bytes: int = 256 * 1024 * 1024
    md5_bridge_url: str | None = None
    md5_bridge_filename: str | None = None
    overwrite_existing: bool = False

    def __post_init__(self) -> None:
        """Validate owner approval, NASA-sole origin, checksum mode, and source URL."""
        if not self.approved_for_private_acquisition:
            raise AcquisitionGovernanceError(
                "Acquisition refused: explicit Project Owner gate approval is required."
            )
        if self.origin_class is not OriginClass.NASA_SOLE:
            raise AcquisitionGovernanceError(
                "G2-DEC-001 violation: origin_class must be NASA_SOLE, "
                f"got {self.origin_class.value}."
            )
        if self.redistribution_tier is RedistributionTier.BLOCKED:
            raise AcquisitionGovernanceError(
                "G2-DEC-003/005/008 violation: BLOCKED products cannot enter acquisition."
            )
        if self.checksum_mode in {
            ChecksumVerificationMode.UPSTREAM_PINNED,
            ChecksumVerificationMode.G0_OBSERVED_DUAL_FETCH,
        }:
            if (
                self.expected_sha256 is None
                or len(self.expected_sha256) != 64
                or any(c not in "0123456789abcdef" for c in self.expected_sha256.lower())
            ):
                raise AcquisitionGovernanceError(
                    "Acquisition requires a 64-char hex SHA-256 in "
                    f"{self.checksum_mode.value} mode."
                )
        elif self.expected_sha256 is not None and (
            len(self.expected_sha256) != 64
            or any(c not in "0123456789abcdef" for c in self.expected_sha256.lower())
        ):
            raise AcquisitionGovernanceError(
                "Optional expected_sha256 must be a valid 64-char hex digest when supplied."
            )
        if self.checksum_mode is ChecksumVerificationMode.UPSTREAM_MD5_BRIDGE_DUAL_FETCH:
            if not self.md5_bridge_url or not self.md5_bridge_filename:
                raise AcquisitionGovernanceError(
                    "UPSTREAM_MD5_BRIDGE_DUAL_FETCH requires explicit md5_bridge_url and "
                    "md5_bridge_filename."
                )
            validate_acquisition_url(self.md5_bridge_url, allow_conditional_zenodo=False)
        validate_acquisition_url(
            self.source_url, allow_conditional_zenodo=self.allow_conditional_zenodo
        )


@dataclass(frozen=True)
class AcquisitionReceipt:
    """Path-free receipt emitted after atomic verification and commit."""

    dataset_id: str
    product_identifier: str
    source_url: str
    sha256_hex: str
    total_bytes: int
    resumed_from_bytes: int
    signature: str
    redistribution_tier: RedistributionTier
    checksum_mode: ChecksumVerificationMode = ChecksumVerificationMode.UPSTREAM_PINNED
    etag: str | None = None
    last_modified: str | None = None
    dual_fetch_verified: bool = False
    authenticity_disclaimer: str = "Verified against pinned expected SHA-256 digest."
    upstream_md5_hex: str | None = None
    redirect_chain: tuple[str, ...] = ()


class ControlledNasaDownloader:
    """Fail-closed streaming downloader with HTTP 206 resume and dual-fetch stability option."""

    def __init__(
        self,
        transport: HttpTransport | None = None,
        *,
        chunk_bytes: int = _DEFAULT_CHUNK_BYTES,
        network_execution_enabled: bool = False,
    ) -> None:
        self._transport = transport
        self._chunk_bytes = chunk_bytes
        self._network_execution_enabled = network_execution_enabled

    @staticmethod
    def _validate_target_paths(
        dest: Path, part_paths: tuple[Path, ...], *, overwrite: bool
    ) -> None:
        if dest.parent.exists():
            ensure_safe_contained_target(dest.parent, dest.name)
        if dest.is_symlink():
            raise AcquisitionGovernanceError(f"Refusing symlinked destination path: '{dest.name}'.")
        if (dest.exists() or dest.is_dir()) and not overwrite:
            raise AcquisitionGovernanceError(
                f"Refusing to overwrite existing destination '{dest.name}' "
                "without explicit approval."
            )
        for p in part_paths:
            if p.is_symlink():
                raise AcquisitionGovernanceError(
                    f"Refusing symlinked staging part path: '{p.name}'."
                )

    def _fetch_expected_naif_md5(self, request: AcquisitionRequest) -> str:
        assert self._transport is not None
        assert request.md5_bridge_url is not None
        assert request.md5_bridge_filename is not None
        resp = self._transport.stream_get(request.md5_bridge_url, range_start=0)
        chain = (
            tuple(resp.redirect_chain)
            if resp.redirect_chain and resp.redirect_chain[-1] == resp.final_url
            else tuple(resp.redirect_chain) + (resp.final_url,)
        )
        validate_redirect_chain(chain, allow_conditional_zenodo=False)
        validate_http_response_preflight(
            resp.status_code,
            resp.content_type,
            resp.content_length,
            expect_binary_raster=False,
            max_bytes=_MAX_MD5_BRIDGE_BYTES,
            expected_range_start=0,
        )
        raw_buf = bytearray()
        for chunk in resp.chunks:
            if not chunk:
                continue
            raw_buf.extend(chunk)
            if len(raw_buf) > _MAX_MD5_BRIDGE_BYTES:
                raise AcquisitionGovernanceError(
                    "NAIF aa_checksums.txt MD5 bridge exceeded 1 MiB safety limit."
                )
        text = bytes(raw_buf).decode("utf-8", errors="strict")
        return parse_naif_aa_checksums_md5(text, request.md5_bridge_filename)

    def _stream_into_part(
        self, request: AcquisitionRequest, part_path: Path
    ) -> tuple[str, str, int, int, str, HttpStreamResponse]:
        assert self._transport is not None
        if part_path.is_symlink():
            raise AcquisitionGovernanceError(f"Symlinked part file rejected: '{part_path.name}'.")
        resume_offset = part_path.stat().st_size if part_path.exists() else 0
        try:
            response = self._transport.stream_get(request.source_url, range_start=resume_offset)
        except AcquisitionGovernanceError as error:
            if resume_offset > 0 and "HTTP error 416" in str(error):
                part_path.unlink(missing_ok=True)
            raise
        chain = (
            tuple(response.redirect_chain)
            if response.redirect_chain and response.redirect_chain[-1] == response.final_url
            else tuple(response.redirect_chain) + (response.final_url,)
        )
        try:
            validate_redirect_chain(
                chain, allow_conditional_zenodo=request.allow_conditional_zenodo
            )
            validate_http_response_preflight(
                response.status_code,
                response.content_type,
                response.content_length,
                expect_binary_raster=request.expect_binary_raster,
                max_bytes=request.max_size_bytes,
                content_range=response.content_range,
                expected_range_start=resume_offset,
                expected_bytes=request.expected_bytes,
            )
        except AcquisitionGovernanceError:
            part_path.unlink(missing_ok=True)
            raise

        effective_resume = resume_offset if response.status_code == 206 and resume_offset > 0 else 0
        file_mode = "ab" if effective_resume > 0 else "wb"
        written = effective_resume

        with part_path.open(file_mode) as out_fh:
            for chunk in response.chunks:
                if not chunk:
                    continue
                if (
                    request.max_size_bytes is not None
                    and written + len(chunk) > request.max_size_bytes
                ):
                    out_fh.close()
                    part_path.unlink(missing_ok=True)
                    raise AcquisitionGovernanceError(
                        f"Streamed bytes exceed configured limit {request.max_size_bytes} B."
                    )
                out_fh.write(chunk)
                written += len(chunk)

        received = written - effective_resume
        if response.content_length is not None and received != response.content_length:
            part_path.unlink(missing_ok=True)
            raise AcquisitionGovernanceError(
                f"Transferred payload size {received} B does not equal HTTP Content-Length "
                f"{response.content_length} B."
            )
        if response.status_code == 206 and response.content_range is not None:
            range_start, range_end, range_total = _parse_content_range(response.content_range)
            expected_slice = (range_end - range_start) + 1
            if received != expected_slice or written != range_total:
                part_path.unlink(missing_ok=True)
                raise AcquisitionGovernanceError(
                    f"Resumed HTTP 206 byte counts (received={received}, total={written}) "
                    f"do not match Content-Range '{response.content_range}'."
                )

        if request.expected_bytes is not None and written != request.expected_bytes:
            part_path.unlink(missing_ok=True)
            raise AcquisitionGovernanceError(
                f"Downloaded byte size {written} B does not equal expected "
                f"{request.expected_bytes} B."
            )

        try:
            sig = inspect_and_validate_payload(
                part_path,
                expect_binary_raster=request.expect_binary_raster,
                expected_format=request.expected_format,
                max_expanded_bytes=request.max_expanded_archive_bytes,
                staging_root=request.destination_path.parent,
                target_filename=request.destination_path.name,
            )
        except AcquisitionGovernanceError:
            part_path.unlink(missing_ok=True)
            raise

        sha_hex, md5_hex = _compute_file_digests(part_path, self._chunk_bytes)
        return sha_hex, md5_hex, written, effective_resume, sig, response

    @staticmethod
    def _set_readonly_conservative(path: Path) -> None:
        try:
            mode = path.stat().st_mode
            os.chmod(path, mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
        except OSError:
            pass

    def download(self, request: AcquisitionRequest) -> AcquisitionReceipt:
        """Stream payload to `.part`, verify magic + upstream pinned SHA-256, then commit."""
        if not self._network_execution_enabled or self._transport is None:
            raise AcquisitionGovernanceError(
                "Live acquisition disabled by default sandbox policy "
                "(enable explicitly with transport)."
            )
        if request.checksum_mode is not ChecksumVerificationMode.UPSTREAM_PINNED:
            raise AcquisitionGovernanceError(
                f"Single-stream download is prohibited in {request.checksum_mode.value} mode; "
                "use download_with_dual_fetch_stability()."
            )
        if request.expected_sha256 is None:
            raise AcquisitionGovernanceError(
                "Single-stream download requires UPSTREAM_PINNED SHA-256."
            )

        dest = request.destination_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        part_path = dest.with_name(dest.name + ".part")
        self._validate_target_paths(dest, (part_path,), overwrite=request.overwrite_existing)
        digest, _md5, written, effective_resume, sig, response = self._stream_into_part(
            request, part_path
        )
        if digest != request.expected_sha256.lower():
            part_path.unlink(missing_ok=True)
            raise AcquisitionGovernanceError(
                f"SHA-256 verification failed for '{request.dataset_id}': expected "
                f"{request.expected_sha256.lower()}, got {digest}."
            )

        part_path.replace(dest)
        self._set_readonly_conservative(dest)
        return AcquisitionReceipt(
            dataset_id=request.dataset_id,
            product_identifier=request.product_identifier,
            source_url=request.source_url,
            sha256_hex=digest,
            total_bytes=written,
            resumed_from_bytes=effective_resume,
            signature=sig,
            redistribution_tier=request.redistribution_tier,
            checksum_mode=ChecksumVerificationMode.UPSTREAM_PINNED,
            etag=response.etag,
            last_modified=response.last_modified,
            dual_fetch_verified=False,
            redirect_chain=response.redirect_chain,
        )

    def download_with_dual_fetch_stability(self, request: AcquisitionRequest) -> AcquisitionReceipt:
        """Download via two independent streams when upstream publishes no SHA-256 checksum.

        Ensures identical byte length, SHA-256, file signature, and server validators
        (`ETag` / `Last-Modified` when provided) across both fetches before read-only commit.
        """
        if not self._network_execution_enabled or self._transport is None:
            raise AcquisitionGovernanceError(
                "Live acquisition disabled by default sandbox policy "
                "(enable explicitly with transport)."
            )

        expected_md5: str | None = None
        if request.checksum_mode is ChecksumVerificationMode.UPSTREAM_MD5_BRIDGE_DUAL_FETCH:
            expected_md5 = self._fetch_expected_naif_md5(request)

        dest = request.destination_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        part_a = dest.with_name(dest.name + ".part.a")
        part_b = dest.with_name(dest.name + ".part.b")
        self._validate_target_paths(dest, (part_a, part_b), overwrite=request.overwrite_existing)
        part_a.unlink(missing_ok=True)
        part_b.unlink(missing_ok=True)
        try:
            digest_a, md5_a, bytes_a, resume_a, sig_a, resp_a = self._stream_into_part(
                request, part_a
            )
            digest_b, md5_b, bytes_b, _resume_b, sig_b, resp_b = self._stream_into_part(
                request, part_b
            )

            if bytes_a != bytes_b or digest_a != digest_b or sig_a != sig_b or md5_a != md5_b:
                raise AcquisitionGovernanceError(
                    f"Dual-fetch stability check failed for '{request.dataset_id}': "
                    f"stream A ({bytes_a} B, {digest_a}) != stream B ({bytes_b} B, {digest_b})."
                )
            if resp_a.etag and resp_b.etag and resp_a.etag != resp_b.etag:
                raise AcquisitionGovernanceError(
                    f"Dual-fetch ETag mismatch for '{request.dataset_id}': "
                    f"'{resp_a.etag}' != '{resp_b.etag}'."
                )
            if (
                resp_a.last_modified
                and resp_b.last_modified
                and resp_a.last_modified != resp_b.last_modified
            ):
                raise AcquisitionGovernanceError(
                    f"Dual-fetch Last-Modified mismatch for '{request.dataset_id}': "
                    f"'{resp_a.last_modified}' != '{resp_b.last_modified}'."
                )
            if expected_md5 is not None and md5_a != expected_md5:
                raise AcquisitionGovernanceError(
                    f"Upstream NAIF MD5 bridge verification failed for '{request.dataset_id}': "
                    f"expected {expected_md5}, got {md5_a}."
                )
            if request.expected_sha256 is not None and digest_a != request.expected_sha256.lower():
                raise AcquisitionGovernanceError(
                    f"SHA-256 verification failed for '{request.dataset_id}': expected "
                    f"{request.expected_sha256.lower()}, got {digest_a}."
                )

            part_a.replace(dest)
            self._set_readonly_conservative(dest)
        finally:
            part_a.unlink(missing_ok=True)
            part_b.unlink(missing_ok=True)

        if request.checksum_mode is ChecksumVerificationMode.G0_OBSERVED_DUAL_FETCH:
            mode = ChecksumVerificationMode.G0_OBSERVED_DUAL_FETCH
            disclaimer = (
                "G0_OBSERVED_DUAL_FETCH: verified against G0 empirically observed SHA-256 baseline "
                "and dual-fetch agreement; GSFC PGDA does not publish an upstream SHA-256 manifest."
            )
        elif request.checksum_mode is ChecksumVerificationMode.UPSTREAM_MD5_BRIDGE_DUAL_FETCH:
            mode = ChecksumVerificationMode.UPSTREAM_MD5_BRIDGE_DUAL_FETCH
            disclaimer = (
                "UPSTREAM_MD5_BRIDGE_DUAL_FETCH: verified against NAIF aa_checksums.txt MD5 bridge "
                "and dual-fetch SHA-256 stability; NAIF does not publish native SHA-256 manifests."
            )
        elif request.expected_sha256 is not None:
            mode = ChecksumVerificationMode.UPSTREAM_PINNED
            disclaimer = "Verified against pinned expected SHA-256 digest and dual-fetch agreement."
        else:
            mode = ChecksumVerificationMode.LOCALLY_COMPUTED_DUAL_FETCH
            disclaimer = (
                "LOCALLY_COMPUTED_DUAL_FETCH: confirms transport stability between two fetches; "
                "upstream NASA endpoint does not publish an authoritative SHA-256 digest."
            )
        return AcquisitionReceipt(
            dataset_id=request.dataset_id,
            product_identifier=request.product_identifier,
            source_url=request.source_url,
            sha256_hex=digest_a,
            total_bytes=bytes_a,
            resumed_from_bytes=resume_a,
            signature=sig_a,
            redistribution_tier=request.redistribution_tier,
            checksum_mode=mode,
            etag=resp_a.etag,
            last_modified=resp_a.last_modified,
            dual_fetch_verified=True,
            authenticity_disclaimer=disclaimer,
            upstream_md5_hex=expected_md5,
            redirect_chain=resp_a.redirect_chain,
        )


def safe_extract_tgz(
    archive_path: Path,
    destination_dir: Path,
    *,
    allow_conditional_pgda_roi: bool = False,
    max_expanded_bytes: int = DEFAULT_MAX_ARCHIVE_EXPANDED_BYTES,
) -> list[Path]:
    """Safely extract regular TGZ members without following symlinks into pre-existing paths."""
    destination_dir = destination_dir.resolve()
    destination_dir.mkdir(parents=True, exist_ok=True)
    extracted_paths: list[Path] = []
    try:
        with tarfile.open(archive_path, mode="r:gz") as tf:
            members_by_name: set[str] = set()
            symlink_entries: list[tuple[tarfile.TarInfo, str]] = []
            regular_members: list[tarfile.TarInfo] = []
            for member in tf.getmembers():
                clean_name = member.name.rstrip("/")
                if clean_name in {"", "."}:
                    continue
                validate_safe_archive_member(destination_dir, clean_name)
                members_by_name.add(clean_name)
                if member.issym():
                    link_target = member.linkname.replace("\\", "/").strip()
                    if (
                        not link_target
                        or link_target.startswith("/")
                        or ":" in link_target
                        or ".." in PurePosixPath(link_target).parts
                    ):
                        raise AcquisitionGovernanceError(
                            f"Unsafe non-regular/link TGZ member rejected: '{member.name}'."
                        )
                    validate_safe_archive_member(destination_dir, link_target)
                    symlink_entries.append((member, link_target))
                elif member.islnk():
                    raise AcquisitionGovernanceError(
                        f"Unsafe non-regular/link TGZ member rejected: '{member.name}'."
                    )
                elif member.isreg():
                    regular_members.append(member)
                elif not member.isdir():
                    raise AcquisitionGovernanceError(
                        f"Unsafe non-regular/link TGZ member rejected: '{member.name}'."
                    )

            # Validate symlinks before extracting
            symlink_map = {m.name: lt for m, lt in symlink_entries}
            for m, lt in symlink_entries:
                member_parent = PurePosixPath(m.name).parent
                target_norm = (
                    (member_parent / lt).as_posix() if member_parent.as_posix() != "." else lt
                )
                if target_norm not in members_by_name:
                    if (
                        allow_conditional_pgda_roi
                        and m.name == "Site01_ROIs.gmt"
                        and lt == "Site01_final_adj_5mpp_01_regionProps_avgillGT070.gmt"
                    ):
                        pass
                    else:
                        raise AcquisitionGovernanceError(
                            "Unsafe non-regular/link TGZ member rejected: "
                            f"symlink target '{lt}' does not exist inside archive."
                        )
                curr = m.name
                visited = set()
                depth = 0
                while curr in symlink_map:
                    if curr in visited:
                        raise AcquisitionGovernanceError(
                            "Unsafe non-regular/link TGZ member rejected: "
                            f"symlink cycle detected at '{curr}'."
                        )
                    visited.add(curr)
                    depth += 1
                    if depth > 4:
                        raise AcquisitionGovernanceError(
                            "Unsafe non-regular/link TGZ member rejected: "
                            f"symlink chain exceeds limit for '{m.name}'."
                        )
                    next_t = symlink_map[curr]
                    p = PurePosixPath(curr).parent
                    curr = (p / next_t).as_posix() if p.as_posix() != "." else next_t

            # Extract only regular files; ensure no parent path is a pre-existing symlink
            for reg in regular_members:
                target_path = validate_safe_archive_member(destination_dir, reg.name)
                check_dir = destination_dir
                rel_parts = PurePosixPath(reg.name).parts
                for part in rel_parts[:-1]:
                    check_dir = check_dir / part
                    if check_dir.is_symlink():
                        raise AcquisitionGovernanceError(
                            "Refusing to extract into pre-existing symlinked directory: "
                            f"'{check_dir}'."
                        )
                if target_path.is_symlink():
                    raise AcquisitionGovernanceError(
                        f"Refusing to overwrite pre-existing symlink: '{target_path}'."
                    )
                target_path.parent.mkdir(parents=True, exist_ok=True)
                src_fh = tf.extractfile(reg)
                if src_fh is None:
                    raise AcquisitionGovernanceError(
                        f"Unable to extract regular member '{reg.name}'."
                    )
                with target_path.open("wb") as out_fh:
                    while True:
                        buf = src_fh.read(65_536)
                        if not buf:
                            break
                        out_fh.write(buf)
                extracted_paths.append(target_path)
    except Exception:
        for p in extracted_paths:
            p.unlink(missing_ok=True)
        raise
    return extracted_paths
