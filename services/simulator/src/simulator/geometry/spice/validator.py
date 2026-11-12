"""Cryptographic integrity, size, and header validation for SPICE kernels."""

from __future__ import annotations

import hashlib
from pathlib import Path

from simulator.geometry.contracts import (
    KernelConfigurationError,
    KernelDependencyError,
    KernelIntegrityError,
    KernelMetadata,
)

# Canonical SPICE magic headers
SPICE_MAGIC_HEADERS: dict[str, bytes] = {
    ".tls": b"KPL/LSK",
    ".tf": b"KPL/FK",
    ".tpc": b"KPL/PCK",
    ".bpc": b"DAF/PCK",
    ".bsp": b"DAF/SPK",
}


def validate_kernel_file(kernel_meta: KernelMetadata, base_dir: Path) -> Path:
    """Validate a kernel's file existence, exact byte size, magic header, and SHA-256.

    Returns the absolute Path if valid; raises a structured GeometryError otherwise.
    """
    file_path = base_dir / kernel_meta.relative_path
    if not file_path.exists():
        raise KernelConfigurationError(
            f"Missing required SPICE kernel '{kernel_meta.name}' at {file_path}"
        )

    # 1. Exact byte size check
    actual_size = file_path.stat().st_size
    if actual_size != kernel_meta.file_bytes:
        raise KernelIntegrityError(
            f"Kernel size mismatch for '{kernel_meta.name}': "
            f"expected {kernel_meta.file_bytes} bytes, found {actual_size} bytes."
        )

    # 2. Magic header validation
    content_prefix = file_path.read_bytes()[:16]
    suffix = Path(kernel_meta.name).suffix.lower()
    expected_magic = SPICE_MAGIC_HEADERS.get(suffix)
    if expected_magic and not content_prefix.startswith(expected_magic):
        raise KernelIntegrityError(
            f"Corrupted or invalid SPICE header for '{kernel_meta.name}': "
            f"expected prefix {expected_magic!r}, found {content_prefix[:8]!r}"
        )

    # 3. Cryptographic SHA-256 verification
    hasher = hashlib.sha256()
    with file_path.open("rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    actual_sha256 = hasher.hexdigest().lower()

    if actual_sha256 != kernel_meta.sha256.lower():
        raise KernelIntegrityError(
            f"SHA-256 checksum failure for '{kernel_meta.name}': "
            f"expected {kernel_meta.sha256}, got {actual_sha256}."
        )

    return file_path


def validate_kernel_dependencies(
    kernel_meta: KernelMetadata, loaded_kernel_names: set[str]
) -> None:
    """Verify that all prerequisite kernels are already validated and loaded."""
    for dep in kernel_meta.dependencies:
        if dep not in loaded_kernel_names:
            raise KernelDependencyError(
                f"Kernel '{kernel_meta.name}' requires dependency '{dep}', "
                f"which has not been loaded into the SPICE pool."
            )
