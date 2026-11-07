"""Compatibility checks for aligned terrain layers and resolution tiers."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from rasterio.crs import CRS

from simulator.data_validation.inspector import RasterInspectionError, inspect_raster
from simulator.data_validation.models import Severity, ValidationReport, ValidationStatus, finding


def _open_or_fail(path: Path, dataset_id: str, report: ValidationReport):
    try:
        return inspect_raster(path)
    except RasterInspectionError as error:
        report.add(
            finding(
                "raster.open",
                dataset_id,
                "open",
                ValidationStatus.FAIL,
                Severity.CRITICAL,
                str(error),
                {"path": str(path)},
            )
        )
        return None


def _same_bounds(first: tuple[float, ...], second: tuple[float, ...]) -> bool:
    return bool(np.allclose(first, second, rtol=0, atol=1e-9))


def _crs_equivalent(first_wkt: str | None, second_wkt: str | None) -> bool:
    """Use Rasterio/GDAL CRS equivalence instead of textual WKT equality."""
    if not first_wkt or not second_wkt:
        return False
    try:
        return CRS.from_wkt(first_wkt) == CRS.from_wkt(second_wkt)
    except ValueError:
        return False


def validate_aligned_layers(
    elevation_path: Path, uncertainty_path: Path, dataset_id: str = "terrain-pair"
) -> ValidationReport:
    """Require elevation and uncertainty to share a grid; do not resample silently."""
    report = ValidationReport(dataset_id)
    elevation = _open_or_fail(elevation_path, dataset_id, report)
    uncertainty = _open_or_fail(uncertainty_path, dataset_id, report)
    if elevation is None or uncertainty is None:
        return report
    comparisons = {
        "dimensions": (elevation.width, elevation.height)
        == (uncertainty.width, uncertainty.height),
        "crs": _crs_equivalent(elevation.crs_wkt, uncertainty.crs_wkt),
        "transform": _same_bounds(elevation.transform, uncertainty.transform),
        "bounds": _same_bounds(elevation.bounds, uncertainty.bounds),
        "pixel_registration": elevation.pixel_registration == uncertainty.pixel_registration,
        "vertical_reference": elevation.tags.get("VERTICAL_REFERENCE")
        == uncertainty.tags.get("VERTICAL_REFERENCE"),
    }
    for name, matched in comparisons.items():
        report.add(
            finding(
                f"pair.{name}",
                dataset_id,
                name,
                ValidationStatus.PASS if matched else ValidationStatus.FAIL,
                Severity.INFO if matched else Severity.ERROR,
                "Layers are compatible." if matched else "Layers are not compatible.",
            )
        )
    role = uncertainty.tags.get("LAYER_ROLE", "").lower()
    units = uncertainty.tags.get("UNITS", "")
    uncertainty_metadata = "uncertainty" in role and bool(units)
    report.add(
        finding(
            "pair.uncertainty_metadata",
            dataset_id,
            "uncertainty_metadata",
            ValidationStatus.PASS if uncertainty_metadata else ValidationStatus.FAIL,
            Severity.INFO if uncertainty_metadata else Severity.ERROR,
            "Uncertainty role and units are declared."
            if uncertainty_metadata
            else "Uncertainty role or units are missing.",
        )
    )
    return report


def _intersects(first: tuple[float, ...], second: tuple[float, ...]) -> bool:
    left = max(first[0], second[0])
    bottom = max(first[1], second[1])
    right = min(first[2], second[2])
    top = min(first[3], second[3])
    return left < right and bottom < top


def _grid_origins_align(fine, coarse) -> bool:
    x_ratio = (fine.transform[2] - coarse.transform[2]) / coarse.resolution[0]
    y_ratio = (fine.transform[5] - coarse.transform[5]) / coarse.resolution[1]
    return bool(np.isclose(x_ratio, round(x_ratio)) and np.isclose(y_ratio, round(y_ratio)))


def validate_multiscale(
    near_path: Path, regional_path: Path, distant_path: Path, dataset_id: str = "terrain-multiscale"
) -> ValidationReport:
    """Check grid compatibility only; it does not certify a merged terrain surface."""
    report = ValidationReport(dataset_id)
    tiers = [
        ("near", _open_or_fail(near_path, dataset_id, report)),
        ("regional", _open_or_fail(regional_path, dataset_id, report)),
        ("distant", _open_or_fail(distant_path, dataset_id, report)),
    ]
    if any(metadata is None for _, metadata in tiers):
        return report
    near, regional, distant = (metadata for _, metadata in tiers)
    for name, metadata in tiers[1:]:
        matched = _crs_equivalent(metadata.crs_wkt, near.crs_wkt)
        report.add(
            finding(
                f"multiscale.crs.{name}",
                dataset_id,
                "crs",
                ValidationStatus.PASS if matched else ValidationStatus.FAIL,
                Severity.INFO if matched else Severity.ERROR,
                "Tier CRS matches." if matched else "Tier CRS differs.",
            )
        )
    resolutions = [tier.resolution[0] for _, tier in tiers]
    ordered = resolutions[0] < resolutions[1] < resolutions[2]
    report.add(
        finding(
            "multiscale.resolution_order",
            dataset_id,
            "resolution_order",
            ValidationStatus.PASS if ordered else ValidationStatus.FAIL,
            Severity.INFO if ordered else Severity.ERROR,
            "Tier resolutions increase from near to distant."
            if ordered
            else "Tier resolution ordering is invalid.",
            {"meters_per_pixel": resolutions},
        )
    )
    for first_name, first, second_name, second in (
        ("near", near, "regional", regional),
        ("regional", regional, "distant", distant),
    ):
        overlap = _intersects(first.bounds, second.bounds)
        aligned = _grid_origins_align(first, second)
        report.add(
            finding(
                f"multiscale.overlap.{first_name}.{second_name}",
                dataset_id,
                "overlap",
                ValidationStatus.PASS if overlap else ValidationStatus.FAIL,
                Severity.INFO if overlap else Severity.ERROR,
                "Tier bounds overlap." if overlap else "Tier bounds do not overlap.",
            )
        )
        report.add(
            finding(
                f"multiscale.grid.{first_name}.{second_name}",
                dataset_id,
                "grid_alignment",
                ValidationStatus.PASS if aligned else ValidationStatus.FAIL,
                Severity.INFO if aligned else Severity.ERROR,
                "Tier grid origins align." if aligned else "Tier grid origins do not align.",
            )
        )
    report.add(
        finding(
            "multiscale.scientific_seam",
            dataset_id,
            "scientific_seam",
            ValidationStatus.NOT_EVALUATED,
            Severity.INFO,
            "Metadata checks do not certify resampling, seams, or scientific agreement.",
        )
    )
    return report


def compare_aligned_values(
    reference_path: Path,
    candidate_path: Path,
    maximum_absolute_difference: float | None = None,
    dataset_id: str = "terrain-comparison",
) -> ValidationReport:
    """Compare values only after exact shape/grid equality; never resample implicitly."""
    report = validate_aligned_layers(reference_path, candidate_path, dataset_id)
    if report.has_errors:
        return report
    with rasterio.open(reference_path) as reference, rasterio.open(candidate_path) as candidate:
        reference_values = reference.read(1)
        candidate_values = candidate.read(1)
    mask = np.isfinite(reference_values) & np.isfinite(candidate_values)
    if not np.any(mask):
        report.add(
            finding(
                "comparison.valid_cells",
                dataset_id,
                "valid_cells",
                ValidationStatus.FAIL,
                Severity.ERROR,
                "No common finite cells are available for comparison.",
            )
        )
        return report
    maximum = float(np.max(np.abs(reference_values[mask] - candidate_values[mask])))
    if maximum_absolute_difference is None:
        report.add(
            finding(
                "comparison.absolute_difference",
                dataset_id,
                "absolute_difference",
                ValidationStatus.NOT_EVALUATED,
                Severity.INFO,
                "No scientific difference threshold was declared.",
                {"maximum": maximum},
            )
        )
    else:
        status = (
            ValidationStatus.PASS
            if maximum <= maximum_absolute_difference
            else ValidationStatus.FAIL
        )
        report.add(
            finding(
                "comparison.absolute_difference",
                dataset_id,
                "absolute_difference",
                status,
                Severity.INFO if status == ValidationStatus.PASS else Severity.ERROR,
                "Difference is within threshold."
                if status == ValidationStatus.PASS
                else "Difference exceeds threshold.",
                {"maximum": maximum},
                {"maximum": maximum_absolute_difference},
            )
        )
    return report
