"""Compatibility checks for aligned terrain layers and resolution tiers."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import numpy as np
import rasterio
from rasterio.crs import CRS
from rasterio.windows import Window

from simulator.data_validation.inspector import (
    RasterInspectionError,
    inspect_raster,
    source_nodata_mask,
)
from simulator.data_validation.models import (
    PixelRegistration,
    Severity,
    ValidationReport,
    ValidationStatus,
    finding,
)


def _open_or_fail(path: Path, dataset_id: str, report: ValidationReport):
    """Inspect a raster path or record a critical open failure finding in `report`."""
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
    """Return whether two `(left, bottom, right, top)` bounding boxes have non-empty overlap."""
    left = max(first[0], second[0])
    bottom = max(first[1], second[1])
    right = min(first[2], second[2])
    top = min(first[3], second[3])
    return left < right and bottom < top


def _grid_origins_align(fine, coarse) -> bool:
    """Verify fine raster origin aligns to integer multiples of coarse pixel resolution."""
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
    """Compare aligned rasters window-by-window in bounded RAM; never resample implicitly."""
    report = validate_aligned_layers(reference_path, candidate_path, dataset_id)
    if report.has_errors:
        return report
    maximum: float | None = None
    has_common_finite = False
    with rasterio.open(reference_path) as reference, rasterio.open(candidate_path) as candidate:
        ref_dtype = np.dtype(reference.dtypes[0])
        cand_dtype = np.dtype(candidate.dtypes[0])
        for _, window in reference.block_windows(1):
            ref_block = np.empty((window.height, window.width), dtype=ref_dtype)
            cand_block = np.empty((window.height, window.width), dtype=cand_dtype)
            reference.read(1, window=window, out=ref_block, masked=False)
            candidate.read(1, window=window, out=cand_block, masked=False)
            mask = np.isfinite(ref_block) & np.isfinite(cand_block)
            if reference.nodata is not None:
                mask &= ~source_nodata_mask(ref_block, reference.nodata)
            if candidate.nodata is not None:
                mask &= ~source_nodata_mask(cand_block, candidate.nodata)
            if not np.any(mask):
                continue
            has_common_finite = True
            diff = float(
                np.max(
                    np.abs(ref_block[mask].astype(np.float64) - cand_block[mask].astype(np.float64))
                )
            )
            maximum = diff if maximum is None else max(maximum, diff)
    if not has_common_finite or maximum is None:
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


class MultiscaleOverlapStatus(str, Enum):
    """Compatibility outcome across overlapping multi-resolution terrain tiers."""

    COMPATIBLE_DIRECT = "COMPATIBLE_DIRECT"
    COMPATIBLE_REQUIRES_EXPLICIT_BLEND = "COMPATIBLE_REQUIRES_EXPLICIT_BLEND"
    INCOMPATIBLE_STEP_DISCONTINUITY = "INCOMPATIBLE_STEP_DISCONTINUITY"
    INCOMPATIBLE_CRS_OR_DATUM = "INCOMPATIBLE_CRS_OR_DATUM"
    INCOMPATIBLE_REGISTRATION = "INCOMPATIBLE_REGISTRATION"
    NO_OVERLAP = "NO_OVERLAP"


@dataclass(frozen=True)
class MultiscaleOverlapDiagnostics:
    """Measured overlap statistics between a fine tier and a coarse tier without blending."""

    status: MultiscaleOverlapStatus
    samples_evaluated: int
    valid_overlap_samples: int
    mean_signed_difference_m: float | None
    max_abs_difference_m: float | None
    rmse_m: float | None
    resolution_ratio: float | None
    pixel_registration_match: bool
    crs_equivalent: bool
    note: str


def validate_multiscale_overlap(
    fine_path: Path,
    coarse_path: Path,
    *,
    max_blend_step_m: float = 5.0,
    direct_tolerance_m: float = 0.05,
    grid_samples_per_axis: int = 16,
) -> MultiscaleOverlapDiagnostics:
    """Measure overlap agreement across two tiers using bounded point/window reads."""
    fine = inspect_raster(fine_path, inspect_content=False)
    coarse = inspect_raster(coarse_path, inspect_content=False)
    crs_ok = _crs_equivalent(fine.crs_wkt, coarse.crs_wkt)
    reg_ok = (
        fine.pixel_registration is not PixelRegistration.UNKNOWN
        and fine.pixel_registration == coarse.pixel_registration
    )
    res_ratio = fine.resolution[0] / coarse.resolution[0] if coarse.resolution[0] else None

    if not crs_ok:
        return MultiscaleOverlapDiagnostics(
            status=MultiscaleOverlapStatus.INCOMPATIBLE_CRS_OR_DATUM,
            samples_evaluated=0,
            valid_overlap_samples=0,
            mean_signed_difference_m=None,
            max_abs_difference_m=None,
            rmse_m=None,
            resolution_ratio=res_ratio,
            pixel_registration_match=reg_ok,
            crs_equivalent=False,
            note="Fine and coarse tiers do not share an equivalent CRS.",
        )

    left = max(fine.bounds[0], coarse.bounds[0])
    bottom = max(fine.bounds[1], coarse.bounds[1])
    right = min(fine.bounds[2], coarse.bounds[2])
    top = min(fine.bounds[3], coarse.bounds[3])
    if left >= right or bottom >= top:
        return MultiscaleOverlapDiagnostics(
            status=MultiscaleOverlapStatus.NO_OVERLAP,
            samples_evaluated=0,
            valid_overlap_samples=0,
            mean_signed_difference_m=None,
            max_abs_difference_m=None,
            rmse_m=None,
            resolution_ratio=res_ratio,
            pixel_registration_match=reg_ok,
            crs_equivalent=True,
            note="Tiers have disjoint projected bounding boxes.",
        )

    diffs: list[float] = []
    evaluated = 0
    xs = np.linspace(left, right, grid_samples_per_axis, endpoint=False) + (
        (right - left) / (2.0 * grid_samples_per_axis)
    )
    ys = np.linspace(bottom, top, grid_samples_per_axis, endpoint=False) + (
        (top - bottom) / (2.0 * grid_samples_per_axis)
    )
    with rasterio.open(fine_path) as f_ds, rasterio.open(coarse_path) as c_ds:
        f_buf = np.empty((1, 1), dtype=np.dtype(f_ds.dtypes[0]))
        c_buf = np.empty((1, 1), dtype=np.dtype(c_ds.dtypes[0]))
        for y in ys:
            for x in xs:
                evaluated += 1
                f_col = math.floor((x - f_ds.transform.c) / f_ds.transform.a)
                f_row = math.floor((y - f_ds.transform.f) / f_ds.transform.e)
                c_col = math.floor((x - c_ds.transform.c) / c_ds.transform.a)
                c_row = math.floor((y - c_ds.transform.f) / c_ds.transform.e)
                if not (
                    0 <= f_col < f_ds.width
                    and 0 <= f_row < f_ds.height
                    and 0 <= c_col < c_ds.width
                    and 0 <= c_row < c_ds.height
                ):
                    continue
                f_ds.read(1, window=Window(f_col, f_row, 1, 1), out=f_buf, masked=False)
                c_ds.read(1, window=Window(c_col, c_row, 1, 1), out=c_buf, masked=False)
                if bool(source_nodata_mask(f_buf, f_ds.nodata)[0, 0]):
                    continue
                if bool(source_nodata_mask(c_buf, c_ds.nodata)[0, 0]):
                    continue
                f_val = float(f_buf[0, 0])
                c_val = float(c_buf[0, 0])
                if not (math.isfinite(f_val) and math.isfinite(c_val)):
                    continue
                diffs.append(f_val - c_val)

    if not reg_ok:
        return MultiscaleOverlapDiagnostics(
            status=MultiscaleOverlapStatus.INCOMPATIBLE_REGISTRATION,
            samples_evaluated=evaluated,
            valid_overlap_samples=len(diffs),
            mean_signed_difference_m=float(np.mean(diffs)) if diffs else None,
            max_abs_difference_m=float(np.max(np.abs(diffs))) if diffs else None,
            rmse_m=float(np.sqrt(np.mean(np.square(diffs)))) if diffs else None,
            resolution_ratio=res_ratio,
            pixel_registration_match=False,
            crs_equivalent=True,
            note=(
                "Pixel registration differs between tiers; explicit tiepoint reconciliation "
                "is required."
            ),
        )

    if not diffs:
        return MultiscaleOverlapDiagnostics(
            status=MultiscaleOverlapStatus.NO_OVERLAP,
            samples_evaluated=evaluated,
            valid_overlap_samples=0,
            mean_signed_difference_m=None,
            max_abs_difference_m=None,
            rmse_m=None,
            resolution_ratio=res_ratio,
            pixel_registration_match=True,
            crs_equivalent=True,
            note="Overlap bounds intersect but contain no paired finite samples.",
        )

    mean_diff = float(np.mean(diffs))
    max_abs = float(np.max(np.abs(diffs)))
    rmse = float(np.sqrt(np.mean(np.square(diffs))))
    if max_abs <= direct_tolerance_m:
        status = MultiscaleOverlapStatus.COMPATIBLE_DIRECT
        note = "Overlap elevation residuals are negligible for direct tier handoff."
    elif max_abs <= max_blend_step_m:
        status = MultiscaleOverlapStatus.COMPATIBLE_REQUIRES_EXPLICIT_BLEND
        note = (
            f"Overlap step residual ({max_abs:.3f} m <= {max_blend_step_m:.3f} m) "
            "requires explicit annular cosine blend at transition."
        )
    else:
        status = MultiscaleOverlapStatus.INCOMPATIBLE_STEP_DISCONTINUITY
        note = (
            f"Overlap step discontinuity ({max_abs:.3f} m > {max_blend_step_m:.3f} m) "
            "exceeds blend gate; fallback/switch must flag discontinuity."
        )
    return MultiscaleOverlapDiagnostics(
        status=status,
        samples_evaluated=evaluated,
        valid_overlap_samples=len(diffs),
        mean_signed_difference_m=mean_diff,
        max_abs_difference_m=max_abs,
        rmse_m=rmse,
        resolution_ratio=res_ratio,
        pixel_registration_match=True,
        crs_equivalent=True,
        note=note,
    )
