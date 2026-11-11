"""Deterministic discovery-to-registration terrain validation pipeline."""

from __future__ import annotations

import stat
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from simulator.data_validation.compatibility import validate_aligned_layers, validate_multiscale
from simulator.data_validation.integrity import validate_integrity
from simulator.data_validation.manifests import TerrainDatasetManifest, validate_manifest
from simulator.data_validation.models import (
    CoverageState,
    DatasetManifest,
    RasterExpectations,
    Severity,
    ValidationFinding,
    ValidationReport,
    ValidationStatus,
    finding,
)
from simulator.data_validation.registry import RegistryError, TerrainDatasetRegistry
from simulator.data_validation.validators import validate_raster

PIPELINE_VERSION = "d1-04"


@dataclass
class PipelineReport:
    run_id: str
    timestamp_utc: str
    pipeline_version: str
    validator_version: str
    dataset_id: str
    dataset_version: str
    manifest_schema_version: int
    manifest_reference: str
    input_sha256: str | None
    findings: list[ValidationFinding] = field(default_factory=list)
    coverage: CoverageState = CoverageState.UNKNOWN
    registered: bool = False
    limitations: tuple[str, ...] = ()

    @property
    def overall_status(self) -> ValidationStatus:
        """Aggregate worst validation status across all findings (FAIL > WARNING > PASS)."""
        if any(item.status == ValidationStatus.FAIL for item in self.findings):
            return ValidationStatus.FAIL
        if any(item.status == ValidationStatus.WARNING for item in self.findings):
            return ValidationStatus.WARNING
        return ValidationStatus.PASS

    def to_dict(self) -> dict[str, object]:
        """Serialize the pipeline validation report into a path-free JSON dictionary."""

        def finding_dict(item: ValidationFinding) -> dict[str, object]:
            """Convert one finding into JSON-safe fields with local file paths redacted."""
            return {
                "validation_id": item.validation_id,
                "dataset_id": item.dataset_id,
                "check_name": item.check_name,
                "status": item.status.value,
                "severity": item.severity.value,
                "message": item.message,
                "observed": {key: value for key, value in item.observed.items() if key != "path"},
                "expected": item.expected,
                "source_reference": item.source_reference,
            }

        return {
            "run_id": self.run_id,
            "timestamp_utc": self.timestamp_utc,
            "pipeline_version": self.pipeline_version,
            "validator_version": self.validator_version,
            "dataset_id": self.dataset_id,
            "dataset_version": self.dataset_version,
            "manifest_schema_version": self.manifest_schema_version,
            "manifest_reference": self.manifest_reference,
            "input_sha256": self.input_sha256,
            "overall_status": self.overall_status.value,
            "coverage": self.coverage.value,
            "registered": self.registered,
            "findings": [finding_dict(item) for item in self.findings],
            "limitations": list(self.limitations),
        }

    def write_json(self, output_directory: Path) -> Path:
        import json

        output_directory.mkdir(parents=True, exist_ok=True)
        destination = output_directory / f"{self.dataset_id}-{self.run_id}.json"
        destination.write_text(
            json.dumps(self.to_dict(), indent=2, sort_keys=True), encoding="utf-8"
        )
        return destination


class TerrainDataPipeline:
    """Orchestrate local validation; no acquisition, network, merge, or resampling."""

    def __init__(self, data_root: Path, registry: TerrainDatasetRegistry | None = None) -> None:
        """Initialize the local validation pipeline rooted at a trusted data directory."""
        self.data_root = data_root.resolve()
        self.registry = registry or TerrainDatasetRegistry()

    def discover(self, manifest: TerrainDatasetManifest) -> Path | None:
        """Safely resolve a manifest storage reference inside `data_root` without symlink escape."""
        raw_ref = manifest.file.storage_reference.replace("\\", "/")
        candidate = Path(manifest.file.storage_reference)
        if (
            not manifest.file.storage_reference
            or "\x00" in manifest.file.storage_reference
            or candidate.is_absolute()
            or any(part in {"", ".", ".."} for part in raw_ref.split("/"))
        ):
            return None
        current = self.data_root
        for part in candidate.parts:
            current = current / part
            try:
                meta = current.lstat()
            except OSError:
                return None
            if stat.S_ISLNK(meta.st_mode):
                return None
        try:
            resolved = current.resolve(strict=True)
            resolved.relative_to(self.data_root)
            resolved_meta = resolved.lstat()
            if stat.S_ISLNK(resolved_meta.st_mode) or not stat.S_ISREG(resolved_meta.st_mode):
                return None
        except (OSError, ValueError):
            return None
        return resolved

    def run(
        self,
        manifest: TerrainDatasetManifest,
        *,
        required_support_available: bool | None = None,
        related_manifests: tuple[TerrainDatasetManifest, ...] = (),
        run_id: str | None = None,
        timestamp_utc: str | None = None,
    ) -> PipelineReport:
        """Execute fail-closed governance, integrity, metadata, and compatibility validation."""
        report = PipelineReport(
            run_id=run_id or str(uuid4()),
            timestamp_utc=timestamp_utc or datetime.now(UTC).isoformat(),
            pipeline_version=PIPELINE_VERSION,
            validator_version=PIPELINE_VERSION,
            dataset_id=manifest.dataset_id,
            dataset_version=manifest.version,
            manifest_schema_version=manifest.schema_version,
            manifest_reference=f"manifest:{manifest.dataset_id}:{manifest.version}",
            input_sha256=manifest.file.sha256,
            limitations=(
                "Structural validation does not establish scientific suitability or "
                "redistribution permission.",
                "No DEM merging, resampling, or horizon calculation is performed.",
            ),
        )
        manifest_validation = validate_manifest(manifest)
        report.findings.extend(manifest_validation.findings)
        path = self.discover(manifest)
        if path is None:
            report.findings.append(
                finding(
                    "pipeline.discovery",
                    manifest.dataset_id,
                    "discovery",
                    ValidationStatus.FAIL,
                    Severity.ERROR,
                    "Storage reference must be a relative path under the configured data root.",
                )
            )
            report.coverage = CoverageState.INVALID
            return report
        if not path.is_file():
            report.findings.append(
                finding(
                    "pipeline.discovery",
                    manifest.dataset_id,
                    "discovery",
                    ValidationStatus.FAIL,
                    Severity.CRITICAL,
                    "Declared raster file was not discovered.",
                    {"storage_reference": manifest.file.storage_reference},
                )
            )
            report.coverage = CoverageState.INVALID
            return report
        report.findings.append(
            finding(
                "pipeline.discovery",
                manifest.dataset_id,
                "discovery",
                ValidationStatus.PASS,
                Severity.INFO,
                "Declared raster file was discovered.",
                {"storage_reference": manifest.file.storage_reference},
            )
        )
        integrity = validate_integrity(
            path,
            DatasetManifest(
                manifest.dataset_id,
                manifest.version,
                manifest.provenance.source_url,
                manifest.file.size_bytes,
                manifest.file.sha256,
                manifest.spatial.vertical_datum,
                manifest.synthetic,
            ),
        )
        report.findings.extend(integrity.findings)
        is_stereographic_real = (
            not manifest.synthetic
            and manifest.spatial.coordinate_reference_frame != "MOON_ME_LONGLAT_DEG"
        )
        expectations = RasterExpectations(
            width=manifest.spatial.width,
            height=manifest.spatial.height,
            dtypes=(manifest.file.data_type,) if manifest.file.data_type else None,
            expected_pixel_registration=manifest.spatial.pixel_registration,
            required_tags={"VERTICAL_REFERENCE": manifest.spatial.vertical_datum}
            if (manifest.synthetic and manifest.spatial.vertical_datum)
            else {},
            require_lunar_polar_stereographic=is_stereographic_real,
            require_moon_me=not manifest.synthetic,
        )
        raster = validate_raster(path, manifest.dataset_id, expectations)
        report.findings.extend(raster.findings)
        self._validate_relationships(manifest, path, related_manifests, report)
        aggregate = ValidationReport(manifest.dataset_id, report.findings)
        report.coverage = aggregate.coverage_state(required_support_available)
        if not aggregate.has_errors:
            try:
                self.registry.register(manifest, aggregate)
                report.registered = True
            except RegistryError as error:
                report.findings.append(
                    finding(
                        "registry.registration",
                        manifest.dataset_id,
                        "registration",
                        ValidationStatus.FAIL,
                        Severity.ERROR,
                        str(error),
                    )
                )
                report.coverage = CoverageState.INVALID
        return report

    def _validate_relationships(
        self,
        manifest: TerrainDatasetManifest,
        path: Path,
        related: tuple[TerrainDatasetManifest, ...],
        report: PipelineReport,
    ) -> None:
        """Validate declared paired uncertainty and multi-scale parent dataset compatibility."""
        uncertainty = next(
            (
                item
                for item in related
                if item.dataset_id == manifest.scientific.uncertainty_dataset_id
            ),
            None,
        )
        if manifest.scientific.uncertainty_dataset_id and uncertainty:
            uncertainty_path = self.discover(uncertainty)
            if uncertainty_path:
                report.findings.extend(
                    validate_aligned_layers(path, uncertainty_path, manifest.dataset_id).findings
                )
        elif manifest.scientific.uncertainty_dataset_id:
            report.findings.append(
                finding(
                    "pipeline.uncertainty",
                    manifest.dataset_id,
                    "uncertainty_relationship",
                    ValidationStatus.NOT_EVALUATED,
                    Severity.INFO,
                    "Referenced uncertainty manifest was not supplied to this run.",
                )
            )
        tiers = [item for item in related if item.category.value == "ELEVATION"]
        if len(tiers) >= 2 and manifest.category.value == "ELEVATION":
            paths = [self.discover(item) for item in (manifest, *tiers[:2])]
            if all(paths):
                report.findings.extend(
                    validate_multiscale(paths[0], paths[1], paths[2], manifest.dataset_id).findings
                )
        else:
            report.findings.append(
                finding(
                    "pipeline.multiscale",
                    manifest.dataset_id,
                    "multiscale",
                    ValidationStatus.NOT_EVALUATED,
                    Severity.INFO,
                    "Three elevation tiers were not supplied for multi-scale validation.",
                )
            )
