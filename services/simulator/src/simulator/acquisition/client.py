"""Streaming HTTP-range controlled NASA downloader with fail-closed checksum commit."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from simulator.acquisition.guards import (
    AcquisitionGovernanceError,
    validate_acquisition_url,
    validate_http_response_preflight,
    validate_redirect_chain,
)
from simulator.data_validation.inspector import RasterInspectionError, inspect_file_signature
from simulator.data_validation.manifests import OriginClass, RedistributionTier

_DEFAULT_CHUNK_BYTES = 4 * 1024 * 1024


@dataclass(frozen=True)
class HttpStreamResponse:
    """Minimal streamed HTTP response abstraction returned by a pluggable transport."""

    status_code: int
    final_url: str
    redirect_chain: tuple[str, ...]
    content_type: str | None
    content_length: int | None
    chunks: Iterator[bytes]


class HttpTransport(Protocol):
    """Transport boundary allowing mock/local tests without live external network requests."""

    def stream_get(self, url: str, *, range_start: int = 0) -> HttpStreamResponse:
        """Open a streaming GET request optionally resuming from byte offset `range_start`."""


@dataclass(frozen=True)
class AcquisitionRequest:
    """Explicit owner-governed download descriptor (HTTP 200 never implies reuse right)."""

    dataset_id: str
    product_identifier: str
    source_url: str
    expected_sha256: str
    origin_class: OriginClass
    redistribution_tier: RedistributionTier
    approved_for_private_acquisition: bool
    destination_path: Path
    allow_conditional_zenodo: bool = False
    expect_binary_raster: bool = True
    max_size_bytes: int | None = None

    def __post_init__(self) -> None:
        """Validate owner approval, NASA-sole origin, pinned checksum, and source URL."""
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
        if len(self.expected_sha256) != 64 or any(
            c not in "0123456789abcdef" for c in self.expected_sha256.lower()
        ):
            raise AcquisitionGovernanceError("Acquisition requires a pinned 64-char hex SHA-256.")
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


class ControlledNasaDownloader:
    """Fail-closed streaming downloader with HTTP 206 resume and magic-byte/SHA-256 verification."""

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

    def download(self, request: AcquisitionRequest) -> AcquisitionReceipt:
        """Stream payload into `.part`, verify magic bytes + SHA-256, then atomically commit."""
        if not self._network_execution_enabled or self._transport is None:
            raise AcquisitionGovernanceError(
                "Live acquisition disabled by default sandbox policy "
                "(enable explicitly with transport)."
            )

        dest = request.destination_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        part_path = dest.with_name(dest.name + ".part")
        resume_offset = part_path.stat().st_size if part_path.exists() else 0

        response = self._transport.stream_get(request.source_url, range_start=resume_offset)
        chain = (
            tuple(response.redirect_chain) + (response.final_url,)
            if response.redirect_chain
            else (response.final_url,)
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
            )
        except AcquisitionGovernanceError:
            part_path.unlink(missing_ok=True)
            raise

        # If server answered HTTP 200 instead of 206, restart cleanly from byte 0.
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

        if request.expect_binary_raster:
            try:
                sig = inspect_file_signature(part_path)
            except RasterInspectionError as error:
                part_path.unlink(missing_ok=True)
                raise AcquisitionGovernanceError(
                    f"Deceptive/invalid binary raster payload rejected: {error}"
                ) from error
            if sig not in {"TIFF", "BIGTIFF"}:
                part_path.unlink(missing_ok=True)
                raise AcquisitionGovernanceError(
                    f"Deceptive/non-TIFF binary raster signature rejected: '{sig}'."
                )
        else:
            sig = "RAW_NON_RASTER"

        hasher = hashlib.sha256()
        with part_path.open("rb") as verify_fh:
            while True:
                buf = verify_fh.read(self._chunk_bytes)
                if not buf:
                    break
                hasher.update(buf)
        digest = hasher.hexdigest().lower()
        if digest != request.expected_sha256.lower():
            part_path.unlink(missing_ok=True)
            raise AcquisitionGovernanceError(
                f"SHA-256 verification failed for '{request.dataset_id}': expected "
                f"{request.expected_sha256.lower()}, got {digest}."
            )

        part_path.replace(dest)
        return AcquisitionReceipt(
            dataset_id=request.dataset_id,
            product_identifier=request.product_identifier,
            source_url=request.source_url,
            sha256_hex=digest,
            total_bytes=written,
            resumed_from_bytes=effective_resume,
            signature=sig,
            redistribution_tier=request.redistribution_tier,
        )
