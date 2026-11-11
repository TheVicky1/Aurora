"""File and provenance integrity checks for terrain inputs."""

from __future__ import annotations

import hashlib
from pathlib import Path

from simulator.data_validation.models import (
    DatasetManifest,
    Severity,
    ValidationFinding,
    ValidationReport,
    ValidationStatus,
)

_TIFF_MAGICS = (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+")


def inspect_file_signature(path: Path) -> str:
    """Classify local binary header without relying solely on filename extensions."""
    with path.open("rb") as handle:
        head = handle.read(4096)
    if not head:
        return "EMPTY"
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return "TIFF"
    if head[:4] in (b"II+\x00", b"MM\x00+"):
        return "BIGTIFF"
    if head.startswith(b"version https://git-lfs.github.com/spec/v1"):
        return "GIT_LFS_POINTER"
    if head.startswith(b"PK\x03\x04"):
        return "ZIP_ARCHIVE"
    lowered = head.lstrip().lower()
    if (
        lowered.startswith(b"<!doctype")
        or lowered.startswith(b"<html")
        or lowered.startswith(b"<head")
        or lowered.startswith(b"<?xml")
    ):
        return "HTML_OR_XML_ERROR_PAGE"
    return "UNKNOWN"


def sha256_file(path: Path) -> str:
    """Compute lowercase hexadecimal SHA-256 checksum for a local file using 1 MiB chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as file_handle:
        for chunk in iter(lambda: file_handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_integrity(path: Path, manifest: DatasetManifest) -> ValidationReport:
    """Validate local existence, TIFF signature, byte size, SHA-256, and provenance."""
    report = ValidationReport(dataset_id=manifest.dataset_id)
    if not path.is_file():
        report.add(
            ValidationFinding(
                "file.exists",
                manifest.dataset_id,
                "file_exists",
                ValidationStatus.FAIL,
                Severity.CRITICAL,
                "Required raster file does not exist.",
                {"path": str(path)},
            )
        )
        return report

    report.add(
        ValidationFinding(
            "file.exists",
            manifest.dataset_id,
            "file_exists",
            ValidationStatus.PASS,
            Severity.INFO,
            "Raster file exists.",
            {"path": str(path)},
        )
    )
    signature = inspect_file_signature(path)
    is_tiff_target = path.suffix.lower() in {".tif", ".tiff", ".geotiff"} or not manifest.synthetic
    signature_ok = signature in {"TIFF", "BIGTIFF"} if is_tiff_target else True
    report.add(
        ValidationFinding(
            "file.signature",
            manifest.dataset_id,
            "file_signature",
            ValidationStatus.PASS if signature_ok else ValidationStatus.FAIL,
            Severity.INFO if signature_ok else Severity.CRITICAL,
            "Valid TIFF/BigTIFF binary signature detected."
            if signature_ok
            else f"Invalid or deceptive payload signature detected: {signature}.",
            {"signature": signature},
            {"expected": ["TIFF", "BIGTIFF"]} if is_tiff_target else {},
            manifest.source_url,
        )
    )
    if not manifest.version or not manifest.source_url:
        report.add(
            ValidationFinding(
                "provenance.required",
                manifest.dataset_id,
                "provenance",
                ValidationStatus.FAIL,
                Severity.ERROR,
                "Dataset version and source URL are required provenance fields.",
            )
        )
    else:
        report.add(
            ValidationFinding(
                "provenance.required",
                manifest.dataset_id,
                "provenance",
                ValidationStatus.PASS,
                Severity.INFO,
                "Required provenance fields are present.",
                source_reference=manifest.source_url,
            )
        )
    observed_size = path.stat().st_size
    if manifest.expected_size_bytes is not None:
        status = (
            ValidationStatus.PASS
            if observed_size == manifest.expected_size_bytes
            else ValidationStatus.FAIL
        )
        report.add(
            ValidationFinding(
                "file.size",
                manifest.dataset_id,
                "file_size",
                status,
                Severity.ERROR if status == ValidationStatus.FAIL else Severity.INFO,
                "File size matches manifest."
                if status == ValidationStatus.PASS
                else "File size differs from manifest.",
                {"bytes": observed_size},
                {"bytes": manifest.expected_size_bytes},
                manifest.source_url,
            )
        )
    elif not manifest.synthetic:
        report.add(
            ValidationFinding(
                "file.size",
                manifest.dataset_id,
                "file_size",
                ValidationStatus.FAIL,
                Severity.CRITICAL,
                "Declared byte size is mandatory for non-synthetic datasets.",
                {"bytes": observed_size},
                source_reference=manifest.source_url,
            )
        )
    if manifest.sha256:
        digest = sha256_file(path)
        status = (
            ValidationStatus.PASS
            if digest.lower() == manifest.sha256.lower()
            else ValidationStatus.FAIL
        )
        report.add(
            ValidationFinding(
                "file.sha256",
                manifest.dataset_id,
                "sha256",
                status,
                Severity.CRITICAL if status == ValidationStatus.FAIL else Severity.INFO,
                "SHA-256 matches manifest."
                if status == ValidationStatus.PASS
                else "SHA-256 differs from manifest.",
                {"sha256": digest},
                {"sha256": manifest.sha256},
                manifest.source_url,
            )
        )
    else:
        status = ValidationStatus.NOT_EVALUATED if manifest.synthetic else ValidationStatus.FAIL
        severity = Severity.INFO if manifest.synthetic else Severity.CRITICAL
        report.add(
            ValidationFinding(
                "file.sha256",
                manifest.dataset_id,
                "sha256",
                status,
                severity,
                "Checksum was not supplied by manifest."
                if manifest.synthetic
                else "SHA-256 checksum verification is mandatory for non-synthetic datasets.",
                source_reference=manifest.source_url,
            )
        )
    return report
