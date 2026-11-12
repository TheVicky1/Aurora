"""Kernel manifest models and serialization for G4 SPICE infrastructure."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from simulator.geometry.contracts import (
    KernelConfigurationError,
    KernelIntegrityError,
    KernelManifest,
    KernelMetadata,
)


def compute_manifest_sha256(kernels: tuple[KernelMetadata, ...]) -> str:
    """Compute deterministic SHA-256 hash over an ordered tuple of kernel metadata."""
    hasher = hashlib.sha256()
    for k in sorted(kernels, key=lambda x: (x.load_stage, x.name)):
        entry_str = f"{k.name}:{k.role}:{k.file_bytes}:{k.sha256}:{k.load_stage}"
        hasher.update(entry_str.encode("utf-8"))
    return hasher.hexdigest()


def load_manifest_from_file(manifest_path: Path) -> KernelManifest:
    """Load, parse, and cryptographically verify a KernelManifest JSON file."""
    if not manifest_path.exists():
        raise KernelConfigurationError(f"Kernel manifest not found: {manifest_path}")

    try:
        raw_text = manifest_path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
        manifest = KernelManifest.model_validate(data)
    except Exception as err:
        raise KernelConfigurationError(f"Failed to parse kernel manifest: {err}") from err

    # Cryptographically verify the manifest hash matches the kernel content
    expected_hash = compute_manifest_sha256(manifest.kernels)
    if manifest.manifest_sha256 != expected_hash:
        raise KernelIntegrityError(
            f"Manifest SHA-256 mismatch: recorded {manifest.manifest_sha256} "
            f"!= computed {expected_hash}"
        )

    return manifest
