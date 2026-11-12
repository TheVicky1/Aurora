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
    """Use Rasterio/GDAL CRS equivalence or lunar polar stereographic geodesy equivalence."""
    if not first_wkt or not second_wkt:
        return False
    try:
        if CRS.from_wkt(first_wkt) == CRS.from_wkt(second_wkt):
            return True
    except Exception:
        pass
    try:
        from simulator.geodesy import parse_lunar_polar_stereographic_crs

        p1 = parse_lunar_polar_stereographic_crs(first_wkt)
        p2 = parse_lunar_polar_stereographic_crs(second_wkt)
        return (
            p1.hemisphere == p2.hemisphere
            and abs(p1.latitude_of_origin_deg - p2.latitude_of_origin_deg) < 1e-6
            and abs(p1.central_meridian_deg - p2.central_meridian_deg) < 1e-6
            and abs(p1.scale_factor_k0 - p2.scale_factor_k0) < 1e-6
            and abs(p1.radius_m - p2.radius_m) < 1e-3
            and abs(p1.false_easting_m - p2.false_easting_m) < 1e-3
            and abs(p1.false_northing_m - p2.false_northing_m) < 1e-3
        )
    except Exception:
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
    p95_abs_difference_m: float | None = None
    fine_valid_fraction: float | None = None
    coarse_valid_fraction: float | None = None


_MAX_DENSE_OVERLAP_CELLS = 262_144


def _world_to_col_row(ds: rasterio.DatasetReader, x: float, y: float) -> tuple[float, float]:
    t = ds.transform
    det = t.a * t.e - t.b * t.d
    if det == 0.0:
        raise ValueError("Degenerate non-invertible raster affine transform.")
    dx = x - t.c
    dy = y - t.f
    return (t.e * dx - t.b * dy) / det, (-t.d * dx + t.a * dy) / det


def _sample_window_points(
    ds: rasterio.DatasetReader,
    left: float,
    bottom: float,
    right: float,
    top: float,
    xs: np.ndarray,
    ys: np.ndarray,
    *,
    pixel_registration: PixelRegistration = PixelRegistration.UNKNOWN,
) -> tuple[np.ndarray, np.ndarray]:
    """Read bounded overlap points without pulling huge rasters fully into RAM."""
    corner_cols_rows = [
        _world_to_col_row(ds, left, top),
        _world_to_col_row(ds, right, top),
        _world_to_col_row(ds, left, bottom),
        _world_to_col_row(ds, right, bottom),
    ]
    c_min = max(0, math.floor(min(c for c, _ in corner_cols_rows)) - 1)
    c_max = min(ds.width, math.ceil(max(c for c, _ in corner_cols_rows)) + 1)
    r_min = max(0, math.floor(min(r for _, r in corner_cols_rows)) - 1)
    r_max = min(ds.height, math.ceil(max(r for _, r in corner_cols_rows)) + 1)
    n_pts = len(ys) * len(xs)
    out_vals = np.full(n_pts, np.nan, dtype=np.float64)
    out_valid = np.zeros(n_pts, dtype=bool)
    if c_min >= c_max or r_min >= r_max:
        return out_vals, out_valid

    grid_geom = None
    if (
        pixel_registration is not PixelRegistration.UNKNOWN
        and ds.transform.b == 0.0
        and ds.transform.d == 0.0
        and ds.transform.a > 0.0
        and ds.transform.e < 0.0
    ):
        from simulator.geodesy.polar_stereographic import PixelGridGeometry

        grid_geom = PixelGridGeometry(ds.transform, ds.width, ds.height, pixel_registration)

    window_cells = (c_max - c_min) * (r_max - r_min)
    if window_cells <= _MAX_DENSE_OVERLAP_CELLS:
        raw = ds.read(1, window=Window(c_min, r_min, c_max - c_min, r_max - r_min), masked=False)
        nodata_mask = source_nodata_mask(raw, ds.nodata)
        idx = 0
        for y in ys:
            for x in xs:
                fx = float(x)
                fy = float(y)
                if grid_geom is not None:
                    px = grid_geom.projected_to_pixel_index(fx, fy)
                    col_g, row_g = (-1, -1) if px is None else px
                else:
                    col_f, row_f = _world_to_col_row(ds, fx, fy)
                    col_g, row_g = math.floor(col_f), math.floor(row_f)
                col_i = col_g - c_min
                row_i = row_g - r_min
                if 0 <= row_i < raw.shape[0] and 0 <= col_i < raw.shape[1]:
                    if not bool(nodata_mask[row_i, col_i]):
                        val = float(raw[row_i, col_i])
                        if math.isfinite(val):
                            out_vals[idx] = val
                            out_valid[idx] = True
                idx += 1
        return out_vals, out_valid

    # Large overlap windows read sparse 1x1 pixel windows to keep memory O(N_samples).
    pixel_cache: dict[tuple[int, int], float | None] = {}
    idx = 0
    for y in ys:
        for x in xs:
            fx = float(x)
            fy = float(y)
            if grid_geom is not None:
                px = grid_geom.projected_to_pixel_index(fx, fy)
                if px is None:
                    idx += 1
                    continue
                col_g, row_g = px
            else:
                col_f, row_f = _world_to_col_row(ds, fx, fy)
                col_g, row_g = math.floor(col_f), math.floor(row_f)
            if 0 <= row_g < ds.height and 0 <= col_g < ds.width:
                key = (col_g, row_g)
                if key not in pixel_cache:
                    cell = ds.read(1, window=Window(col_g, row_g, 1, 1), masked=False)
                    if bool(source_nodata_mask(cell, ds.nodata)[0, 0]):
                        pixel_cache[key] = None
                    else:
                        fval = float(cell[0, 0])
                        pixel_cache[key] = fval if math.isfinite(fval) else None
                cached = pixel_cache[key]
                if cached is not None:
                    out_vals[idx] = cached
                    out_valid[idx] = True
            idx += 1
    return out_vals, out_valid


def validate_multiscale_overlap(
    fine_path: Path,
    coarse_path: Path,
    *,
    max_blend_step_m: float = 5.0,
    direct_tolerance_m: float = 0.05,
    grid_samples_per_axis: int = 16,
    min_valid_overlap_samples: int = 1,
    fine_registration_override: PixelRegistration | None = None,
    coarse_registration_override: PixelRegistration | None = None,
) -> MultiscaleOverlapDiagnostics:
    """Measure overlap agreement across two tiers using bounded window reads."""
    if grid_samples_per_axis < 1:
        raise ValueError("grid_samples_per_axis must be >= 1.")
    if min_valid_overlap_samples < 1:
        raise ValueError("min_valid_overlap_samples must be >= 1.")
    fine = inspect_raster(fine_path, inspect_content=False)
    coarse = inspect_raster(coarse_path, inspect_content=False)
    crs_ok = _crs_equivalent(fine.crs_wkt, coarse.crs_wkt)
    fine_reg = (
        fine_registration_override
        if fine_registration_override is not None
        else fine.pixel_registration
    )
    coarse_reg = (
        coarse_registration_override
        if coarse_registration_override is not None
        else coarse.pixel_registration
    )
    reg_ok = (
        fine_reg is not PixelRegistration.UNKNOWN
        and coarse_reg is not PixelRegistration.UNKNOWN
        and fine_reg == coarse_reg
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

    xs = np.linspace(left, right, grid_samples_per_axis, endpoint=False) + (
        (right - left) / (2.0 * grid_samples_per_axis)
    )
    ys = np.linspace(bottom, top, grid_samples_per_axis, endpoint=False) + (
        (top - bottom) / (2.0 * grid_samples_per_axis)
    )
    evaluated = len(xs) * len(ys)
    with rasterio.open(fine_path) as f_ds, rasterio.open(coarse_path) as c_ds:
        f_vals, f_valid = _sample_window_points(
            f_ds, left, bottom, right, top, xs, ys, pixel_registration=fine_reg
        )
        c_vals, c_valid = _sample_window_points(
            c_ds, left, bottom, right, top, xs, ys, pixel_registration=coarse_reg
        )

    both_valid = f_valid & c_valid
    diffs = (f_vals[both_valid] - c_vals[both_valid]).tolist()
    fine_frac = float(np.mean(f_valid)) if evaluated > 0 else None
    coarse_frac = float(np.mean(c_valid)) if evaluated > 0 else None
    p95 = float(np.percentile(np.abs(diffs), 95)) if diffs else None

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
            p95_abs_difference_m=p95,
            fine_valid_fraction=fine_frac,
            coarse_valid_fraction=coarse_frac,
        )

    min_required = min_valid_overlap_samples
    if len(diffs) < min_required:
        return MultiscaleOverlapDiagnostics(
            status=MultiscaleOverlapStatus.NO_OVERLAP,
            samples_evaluated=evaluated,
            valid_overlap_samples=len(diffs),
            mean_signed_difference_m=float(np.mean(diffs)) if diffs else None,
            max_abs_difference_m=float(np.max(np.abs(diffs))) if diffs else None,
            rmse_m=float(np.sqrt(np.mean(np.square(diffs)))) if diffs else None,
            resolution_ratio=res_ratio,
            pixel_registration_match=True,
            crs_equivalent=True,
            note=(
                f"Overlap bounds produced {len(diffs)} paired finite samples "
                f"(< required {min_required})."
            ),
            p95_abs_difference_m=p95,
            fine_valid_fraction=fine_frac,
            coarse_valid_fraction=coarse_frac,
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
        p95_abs_difference_m=p95,
        fine_valid_fraction=fine_frac,
        coarse_valid_fraction=coarse_frac,
    )
