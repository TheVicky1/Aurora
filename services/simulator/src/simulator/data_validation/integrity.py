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


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file_handle:
        for chunk in iter(lambda: file_handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_integrity(path: Path, manifest: DatasetManifest) -> ValidationReport:
    """Validate local existence, optional size/hash, and mandatory provenance fields."""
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
        report.add(
            ValidationFinding(
                "file.sha256",
                manifest.dataset_id,
                "sha256",
                ValidationStatus.NOT_EVALUATED,
                Severity.INFO,
                "Checksum was not supplied by manifest.",
                source_reference=manifest.source_url,
            )
        )
    return report
