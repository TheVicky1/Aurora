from __future__ import annotations

import json
from pathlib import Path

import pytest
from rasterio.transform import from_origin

from simulator.data_validation.inspector import inspect_raster
from simulator.data_validation.integrity import sha256_file
from simulator.data_validation.manifests import (
    AcquisitionStatus,
    DatasetCategory,
    FileInformation,
    Governance,
    Provenance,
    RedistributionStatus,
    ScientificMetadata,
    SpatialMetadata,
    TerrainDatasetManifest,
    UsageStatus,
    VerificationStatus,
)
from simulator.data_validation.models import PixelRegistration, ValidationStatus
from simulator.data_validation.pipeline import TerrainDataPipeline
from simulator.data_validation.registry import RegistryError, TerrainDatasetRegistry
from tests.terrain_factory import write_raster


def manifest(
    path: Path, dataset_id: str = "synthetic-elevation", **changes: object
) -> TerrainDatasetManifest:
    values = {
        "schema_version": 1,
        "dataset_id": dataset_id,
        "name": "Synthetic elevation",
        "version": "1.0",
        "provider": "Synthetic test generator",
        "product_identifier": dataset_id,
        "description": "Synthetic test-only terrain.",
        "category": DatasetCategory.ELEVATION,
        "spatial": SpatialMetadata(
            "EPSG:3857",
            "synthetic_frame",
            "synthetic_datum",
            "synthetic_test_datum",
            "m",
            (0, 220, 20, 240),
            PixelRegistration.AREA,
            (5, 5),
            4,
            4,
            ("elevation",),
            "x,y",
        ),
        "file": FileInformation(
            path.name, "GeoTIFF", path.stat().st_size, sha256_file(path), "NaN", "float32"
        ),
        "scientific": ScientificMetadata("m"),
        "provenance": Provenance(
            "synthetic://fixture", None, None, ("generated",), {"fixture": "d1-04"}, None, None
        ),
        "governance": Governance(
            UsageStatus.CANDIDATE,
            RedistributionStatus.PRIVATE_ONLY,
            AcquisitionStatus.AVAILABLE_LOCALLY,
            VerificationStatus.UNVERIFIED,
        ),
        "synthetic": True,
    }
    values.update(changes)
    return TerrainDatasetManifest(**values)


def test_pipeline_discovers_validates_registers_and_writes_stable_report(tmp_path: Path) -> None:
    path = write_raster(tmp_path / "elevation.tif")
    pipeline = TerrainDataPipeline(tmp_path)
    result = pipeline.run(
        manifest(path),
        required_support_available=True,
        run_id="run-1",
        timestamp_utc="2026-01-01T00:00:00+00:00",
    )
    assert result.registered
    assert result.overall_status == ValidationStatus.PASS
    payload = result.to_dict()
    assert payload["coverage"] == "COMPLETE"
    assert str(tmp_path) not in json.dumps(payload)
    assert json.loads(result.write_json(tmp_path / "reports").read_text())["run_id"] == "run-1"


def test_missing_file_invalid_manifest_and_checksum_do_not_register(tmp_path: Path) -> None:
    pipeline = TerrainDataPipeline(tmp_path)
    missing = manifest(write_raster(tmp_path / "source.tif"), dataset_id="missing")
    (tmp_path / "source.tif").unlink()
    assert not pipeline.run(missing).registered
    corrupt = tmp_path / "corrupt.tif"
    corrupt.write_bytes(b"bad")
    bad = manifest(corrupt, dataset_id="corrupt")
    result = pipeline.run(bad)
    assert not result.registered and result.overall_status == ValidationStatus.FAIL
    checksum_path = write_raster(tmp_path / "checksum.tif")
    checksum_bad = manifest(
        checksum_path,
        dataset_id="checksum",
        file=FileInformation(
            checksum_path.name, "GeoTIFF", checksum_path.stat().st_size, "00", "NaN", "float32"
        ),
    )
    assert not pipeline.run(checksum_bad).registered


def test_pipeline_validates_referenced_uncertainty_layer(tmp_path: Path) -> None:
    elevation = write_raster(tmp_path / "elevation.tif")
    uncertainty = write_raster(tmp_path / "uncertainty.tif", role="uncertainty")
    uncertainty_manifest = manifest(
        uncertainty,
        "uncertainty",
        category=DatasetCategory.UNCERTAINTY,
        name="Synthetic uncertainty",
    )
    elevation_manifest = manifest(
        elevation,
        scientific=ScientificMetadata("m", uncertainty_dataset_id="uncertainty"),
    )
    result = TerrainDataPipeline(tmp_path).run(
        elevation_manifest, related_manifests=(uncertainty_manifest,)
    )
    assert result.registered
    assert any(item.validation_id == "pair.vertical_reference" for item in result.findings)


def test_registry_rejects_duplicate_and_conflicting_version(tmp_path: Path) -> None:
    path = write_raster(tmp_path / "elevation.tif")
    registry = TerrainDatasetRegistry()
    pipeline = TerrainDataPipeline(tmp_path, registry)
    first = manifest(path)
    assert pipeline.run(first).registered
    assert not pipeline.run(first).registered
    changed = manifest(path, version="2.0")
    with pytest.raises(RegistryError):
        registry.register(changed, pipeline.run(first))


def test_partial_unknown_and_invalid_coverage_states(tmp_path: Path) -> None:
    path = write_raster(tmp_path / "elevation.tif")
    pipeline = TerrainDataPipeline(tmp_path)
    assert (
        pipeline.run(
            manifest(path, dataset_id="partial"), required_support_available=False
        ).coverage.value
        == "PARTIAL"
    )
    assert (
        pipeline.run(
            manifest(path, dataset_id="unknown"), required_support_available=None
        ).coverage.value
        == "UNKNOWN"
    )
    bad = manifest(
        path,
        dataset_id="bad-crs",
        spatial=SpatialMetadata(
            None, None, None, None, "m", None, PixelRegistration.AREA, (5, 5), 4, 4
        ),
    )
    assert pipeline.run(bad).coverage.value == "INVALID"


def test_bigtiff_and_tiled_metadata_when_gdal_supports_creation(tmp_path: Path) -> None:
    path = write_raster(tmp_path / "tiled-bigtiff.tif", tiled=True, bigtiff=True)
    metadata = inspect_raster(path, inspect_content=False)
    assert metadata.tiled
    assert metadata.block_shapes
    assert metadata.driver == "GTiff"


def test_multiscale_overlap_diagnostics_keep_scientific_agreement_separate(tmp_path: Path) -> None:
    near = write_raster(tmp_path / "near.tif", transform=from_origin(0, 240, 5, 5))
    regional = write_raster(tmp_path / "regional.tif", transform=from_origin(0, 240, 80, 80))
    distant = write_raster(tmp_path / "distant.tif", transform=from_origin(0, 240, 240, 240))
    pipeline = TerrainDataPipeline(tmp_path)
    result = pipeline.run(
        manifest(near, "near"),
        related_manifests=(manifest(regional, "regional"), manifest(distant, "distant")),
    )
    assert any(
        item.validation_id == "multiscale.scientific_seam"
        and item.status == ValidationStatus.NOT_EVALUATED
        for item in result.findings
    )
