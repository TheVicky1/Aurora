from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from rasterio.transform import from_origin

from simulator.data_validation.compatibility import (
    compare_aligned_values,
    validate_aligned_layers,
    validate_multiscale,
)
from simulator.data_validation.inspector import inspect_raster
from simulator.data_validation.integrity import sha256_file, validate_integrity
from simulator.data_validation.models import (
    CoverageState,
    DatasetManifest,
    RasterExpectations,
    Severity,
    ValidationReport,
    ValidationStatus,
    finding,
)
from simulator.data_validation.validators import validate_raster
from tests.terrain_factory import write_raster


def statuses(report: ValidationReport) -> list[ValidationStatus]:
    return [item.status for item in report.findings]


def test_inspection_and_valid_raster(tmp_path: Path) -> None:
    path = write_raster(tmp_path / "valid.tif")
    metadata = inspect_raster(path)
    report = validate_raster(
        path,
        "valid",
        RasterExpectations(
            width=4,
            height=4,
            dtypes=("float32",),
            required_tags={"VERTICAL_REFERENCE": "synthetic_test_datum"},
        ),
    )
    assert metadata.valid_data_fraction == 1
    assert ValidationStatus.FAIL not in statuses(report)
    assert report.to_dict()["findings"][0]["status"] == "PASS"


def test_wrong_shape_dtype_missing_crs_and_nodata_are_failures(tmp_path: Path) -> None:
    path = write_raster(tmp_path / "invalid.tif", crs=None, nodata=None, dtype="int16")
    report = validate_raster(path, "invalid", RasterExpectations(width=5, dtypes=("float32",)))
    assert report.has_errors
    assert len([item for item in report.findings if item.status == ValidationStatus.FAIL]) >= 4


def test_nan_is_a_coverage_gap_but_infinity_is_an_error(tmp_path: Path) -> None:
    nan_values = np.arange(16, dtype="float32").reshape(4, 4)
    nan_values[0, 0] = np.nan
    valid = validate_raster(write_raster(tmp_path / "nan.tif", nan_values), "nan")
    assert not valid.has_errors
    infinite = nan_values.copy()
    infinite[1, 1] = np.inf
    invalid = validate_raster(write_raster(tmp_path / "inf.tif", infinite), "inf")
    assert invalid.has_errors


@pytest.mark.parametrize(
    ("name", "values", "nodata", "expected_valid_fraction"),
    [
        ("finite-nodata", [[-9999.0, 1.0], [2.0, 3.0]], -9999.0, 3 / 4),
        ("nan-without-finite-nodata", [[np.nan, 1.0], [2.0, 3.0]], None, 3 / 4),
        ("positive-infinity", [[np.inf, 1.0], [2.0, 3.0]], -9999.0, 3 / 4),
        ("negative-infinity", [[-np.inf, 1.0], [2.0, 3.0]], -9999.0, 3 / 4),
        (
            "mixed-invalid",
            [[-9999.0, np.nan, np.inf], [-np.inf, 1.0, 2.0], [3.0, 4.0, 5.0]],
            -9999.0,
            5 / 9,
        ),
        ("fully-valid", [[1.0, 2.0], [3.0, 4.0]], -9999.0, 1.0),
        ("fully-invalid", [[-9999.0, np.nan], [np.inf, -np.inf]], -9999.0, 0.0),
        ("all-nodata", [[-9999.0, -9999.0], [-9999.0, -9999.0]], -9999.0, 0.0),
        ("single-nan", [[np.nan]], -9999.0, 0.0),
    ],
)
def test_valid_data_fraction_excludes_each_unusable_pixel_kind(
    tmp_path: Path,
    name: str,
    values: list[list[float]],
    nodata: float | None,
    expected_valid_fraction: float,
) -> None:
    """All unusable cells are excluded once from total pixel coverage."""
    path = write_raster(
        tmp_path / f"{name}.tif",
        np.array(values, dtype="float32"),
        nodata=nodata,
    )
    metadata = inspect_raster(path)
    assert metadata.valid_data_fraction == pytest.approx(expected_valid_fraction)
    assert inspect_raster(path).valid_data_fraction == metadata.valid_data_fraction


def test_finite_nodata_and_nan_use_correct_nodata_fraction(tmp_path: Path) -> None:
    values = np.array(
        [[-9999.0, np.nan, np.inf], [-np.inf, 1.0, 2.0], [3.0, 4.0, 5.0]],
        dtype="float32",
    )
    report = validate_raster(
        write_raster(tmp_path / "finite-nodata-plus-nan.tif", values, nodata=-9999.0),
        "finite-nodata-plus-nan",
        RasterExpectations(max_nodata_fraction=0.4),
    )
    nodata_fraction = next(
        item for item in report.findings if item.validation_id == "content.nodata_fraction"
    )
    assert nodata_fraction.status == ValidationStatus.FAIL
    assert nodata_fraction.observed["fraction"] == pytest.approx(4 / 9)


def test_empty_raster_and_corrupt_payload_fail_closed(tmp_path: Path) -> None:
    empty = np.full((4, 4), np.nan, dtype="float32")
    assert validate_raster(write_raster(tmp_path / "empty.tif", empty), "empty").has_errors
    corrupt = tmp_path / "corrupt.tif"
    corrupt.write_bytes(b"not a tiff")
    report = validate_raster(corrupt, "corrupt")
    assert report.has_errors
    assert report.findings[0].severity == Severity.CRITICAL


def test_manifest_integrity_and_provenance(tmp_path: Path) -> None:
    path = write_raster(tmp_path / "integrity.tif")
    manifest = DatasetManifest(
        "fixture",
        "d1-03",
        "synthetic://fixture",
        path.stat().st_size,
        sha256_file(path),
        synthetic=True,
    )
    assert not validate_integrity(path, manifest).has_errors
    mismatch = DatasetManifest("fixture", "d1-03", "synthetic://fixture", 1, "00", synthetic=True)
    assert validate_integrity(path, mismatch).has_errors


def test_aligned_uncertainty_pair_and_mismatch(tmp_path: Path) -> None:
    elevation = write_raster(tmp_path / "elevation.tif")
    uncertainty = write_raster(tmp_path / "uncertainty.tif", role="uncertainty")
    assert not validate_aligned_layers(elevation, uncertainty).has_errors
    shifted = write_raster(
        tmp_path / "shifted.tif", transform=from_origin(1, 240, 5, 5), role="uncertainty"
    )
    assert validate_aligned_layers(elevation, shifted).has_errors
    different_vertical = write_raster(
        tmp_path / "vertical.tif", role="uncertainty", vertical_reference="different_datum"
    )
    assert validate_aligned_layers(elevation, different_vertical).has_errors


def test_multiscale_grid_and_bounds_validation(tmp_path: Path) -> None:
    near = write_raster(tmp_path / "near.tif", transform=from_origin(0, 240, 5, 5))
    regional = write_raster(tmp_path / "regional.tif", transform=from_origin(0, 240, 80, 80))
    distant = write_raster(tmp_path / "distant.tif", transform=from_origin(0, 240, 240, 240))
    assert not validate_multiscale(near, regional, distant).has_errors
    shifted = write_raster(tmp_path / "shifted.tif", transform=from_origin(1, 240, 80, 80))
    assert validate_multiscale(near, shifted, distant).has_errors
    disjoint = write_raster(tmp_path / "disjoint.tif", transform=from_origin(10_000, 240, 80, 80))
    assert validate_multiscale(near, disjoint, distant).has_errors


def test_controlled_value_comparison_and_coverage_states(tmp_path: Path) -> None:
    reference = write_raster(tmp_path / "reference.tif", role="uncertainty")
    candidate = write_raster(tmp_path / "candidate.tif", role="uncertainty")
    assert not compare_aligned_values(reference, candidate, 0).has_errors
    report = ValidationReport("coverage")
    assert report.coverage_state(True) == CoverageState.COMPLETE
    assert report.coverage_state(False) == CoverageState.PARTIAL
    assert report.coverage_state(None) == CoverageState.UNKNOWN
    report.add(finding("x", "coverage", "x", ValidationStatus.FAIL, Severity.ERROR, "bad"))
    assert report.coverage_state(True) == CoverageState.INVALID
