"""Metadata and finite-content validation for a single raster."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from simulator.data_validation.inspector import RasterInspectionError, inspect_raster
from simulator.data_validation.models import (
    BandRole,
    RasterExpectations,
    Severity,
    ValidationReport,
    ValidationStatus,
    finding,
)


def check_band_role_dtype(role: BandRole, dtypes: tuple[str, ...]) -> list[str]:
    """Validate declared sample dtype compatibility for categorical/mask band roles."""
    if role is BandRole.MASK and dtypes:
        dtype0 = np.dtype(dtypes[0])
        if not (np.issubdtype(dtype0, np.integer) or dtype0 == np.bool_):
            return [f"Mask raster requires integer/categorical dtype, observed '{dtype0}'."]
    return []


def check_band_role_domain(
    role: BandRole,
    dtypes: tuple[str, ...],
    min_val: float | None,
    max_val: float | None,
) -> tuple[list[str], list[str]]:
    """Return physical-domain errors and caveats for a specific non-DEM or DEM band role."""
    errors: list[str] = []
    warnings: list[str] = []
    if min_val is not None and max_val is not None:
        if role is BandRole.SLOPE and (min_val < 0.0 or max_val > 90.0):
            errors.append(f"Slope values [{min_val}, {max_val}] outside [0, 90] deg.")
        elif role is BandRole.EFFRES and min_val <= 0.0:
            errors.append(f"Non-positive effective resolution ({min_val}) forbidden.")
        elif role is BandRole.LDEC and min_val < 0.0:
            errors.append(f"Negative values ({min_val}) forbidden for LDEC raster.")
        elif role is BandRole.UNCERTAINTY and min_val < 0.0:
            errors.append(f"Negative values ({min_val}) forbidden for UNCERTAINTY raster.")
        elif role is BandRole.MASK:
            if min_val < 0.0:
                if min_val == -20000.0 and max_val <= 20000.0:
                    warnings.append(
                        f"Signed mask DN domain [{min_val}, {max_val}] observed "
                        "(PGDA PSR encoding); PDS3 scaling ((DN * 0.000025) + 0.5) "
                        "converts to binary [0, 1]."
                    )
                else:
                    errors.append(f"Negative mask class ({min_val}) in MASK raster.")
    if role is BandRole.LDEC and dtypes and np.issubdtype(np.dtype(dtypes[0]), np.floating):
        warnings.append(
            "LDEC companion stored as floating-point; "
            "fractional values require integer/count caveat."
        )
    elif role is BandRole.UNCERTAINTY:
        warnings.append(
            "UNCERTAINTY companion represents RMS uncertainty residuals, not terrain elevation."
        )
    return errors, warnings


def validate_raster(
    path: Path, dataset_id: str, expectations: RasterExpectations | None = None
) -> ValidationReport:
    """Validate explicit expectations without inventing scientific thresholds."""
    expectations = expectations or RasterExpectations()
    report = ValidationReport(dataset_id)
    try:
        metadata = inspect_raster(path, band_role=expectations.band_role)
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
        return report

    report.add(
        finding(
            "raster.open",
            dataset_id,
            "open",
            ValidationStatus.PASS,
            Severity.INFO,
            "Raster opened successfully.",
        )
    )
    for name, observed, expected in (
        ("width", metadata.width, expectations.width),
        ("height", metadata.height, expectations.height),
        ("band_count", metadata.band_count, expectations.band_count),
        ("dtypes", metadata.dtypes, expectations.dtypes),
    ):
        if expected is None:
            report.add(
                finding(
                    f"metadata.{name}",
                    dataset_id,
                    name,
                    ValidationStatus.NOT_EVALUATED,
                    Severity.INFO,
                    "No expected value was declared.",
                    {name: observed},
                )
            )
            continue
        status = ValidationStatus.PASS if observed == expected else ValidationStatus.FAIL
        report.add(
            finding(
                f"metadata.{name}",
                dataset_id,
                name,
                status,
                Severity.INFO if status == ValidationStatus.PASS else Severity.ERROR,
                "Metadata matches expectation."
                if status == ValidationStatus.PASS
                else "Metadata differs from expectation.",
                {name: observed},
                {name: expected},
            )
        )

    crs_status = ValidationStatus.PASS if metadata.crs_wkt else ValidationStatus.FAIL
    if not expectations.require_crs and not metadata.crs_wkt:
        crs_status = ValidationStatus.WARNING
    report.add(
        finding(
            "metadata.crs",
            dataset_id,
            "crs",
            crs_status,
            Severity.ERROR if crs_status == ValidationStatus.FAIL else Severity.INFO,
            "CRS metadata is present." if metadata.crs_wkt else "CRS metadata is missing.",
        )
    )
    nodata_status = ValidationStatus.PASS if metadata.nodata is not None else ValidationStatus.FAIL
    if not expectations.require_nodata and metadata.nodata is None:
        nodata_status = ValidationStatus.WARNING
    report.add(
        finding(
            "metadata.nodata",
            dataset_id,
            "nodata",
            nodata_status,
            Severity.ERROR if nodata_status == ValidationStatus.FAIL else Severity.INFO,
            "Nodata metadata is present."
            if metadata.nodata is not None
            else "Nodata metadata is missing.",
        )
    )

    transform_valid = all(math.isfinite(value) for value in metadata.transform)
    transform_valid = transform_valid and metadata.resolution[0] > 0 and metadata.resolution[1] > 0
    bounds_valid = all(math.isfinite(value) for value in metadata.bounds)
    bounds_valid = bounds_valid and metadata.bounds[0] < metadata.bounds[2]
    bounds_valid = bounds_valid and metadata.bounds[1] < metadata.bounds[3]
    for name, valid in (("transform", transform_valid), ("bounds", bounds_valid)):
        report.add(
            finding(
                f"metadata.{name}",
                dataset_id,
                name,
                ValidationStatus.PASS if valid else ValidationStatus.FAIL,
                Severity.INFO if valid else Severity.ERROR,
                f"Raster {name} is valid." if valid else f"Raster {name} is invalid.",
            )
        )

    if expectations.expected_pixel_registration is None:
        registration_status = (
            ValidationStatus.WARNING
            if metadata.pixel_registration.value == "UNKNOWN"
            else ValidationStatus.PASS
        )
        registration_message = (
            "Pixel registration is not declared."
            if registration_status == ValidationStatus.WARNING
            else "Pixel registration is declared."
        )
    else:
        registration_status = (
            ValidationStatus.PASS
            if metadata.pixel_registration == expectations.expected_pixel_registration
            else ValidationStatus.FAIL
        )
        registration_message = (
            "Pixel registration matches expectation."
            if registration_status == ValidationStatus.PASS
            else "Pixel registration differs from expectation."
        )
    report.add(
        finding(
            "metadata.pixel_registration",
            dataset_id,
            "pixel_registration",
            registration_status,
            Severity.WARNING
            if registration_status == ValidationStatus.WARNING
            else Severity.ERROR
            if registration_status == ValidationStatus.FAIL
            else Severity.INFO,
            registration_message,
            {"value": metadata.pixel_registration.value},
        )
    )

    for name, count in (
        ("positive_infinity", metadata.positive_infinity_count),
        ("negative_infinity", metadata.negative_infinity_count),
    ):
        report.add(
            finding(
                f"content.{name}",
                dataset_id,
                name,
                ValidationStatus.PASS if count == 0 else ValidationStatus.FAIL,
                Severity.INFO if count == 0 else Severity.ERROR,
                "No infinite values found." if count == 0 else "Infinite values found.",
                {"count": count},
            )
        )
    if metadata.valid_data_fraction == 0:
        report.add(
            finding(
                "content.valid_coverage",
                dataset_id,
                "valid_coverage",
                ValidationStatus.FAIL,
                Severity.ERROR,
                "Raster has no valid data cells.",
            )
        )
    elif expectations.max_nodata_fraction is None:
        report.add(
            finding(
                "content.nodata_fraction",
                dataset_id,
                "nodata_fraction",
                ValidationStatus.NOT_EVALUATED,
                Severity.INFO,
                "No maximum nodata fraction was declared.",
                {"valid_fraction": metadata.valid_data_fraction},
            )
        )
    else:
        nodata_fraction = 1 - (metadata.valid_data_fraction or 0)
        status = (
            ValidationStatus.PASS
            if nodata_fraction <= expectations.max_nodata_fraction
            else ValidationStatus.FAIL
        )
        report.add(
            finding(
                "content.nodata_fraction",
                dataset_id,
                "nodata_fraction",
                status,
                Severity.INFO if status == ValidationStatus.PASS else Severity.ERROR,
                "Nodata fraction is within expectation."
                if status == ValidationStatus.PASS
                else "Nodata fraction exceeds expectation.",
                {"fraction": nodata_fraction},
                {"maximum": expectations.max_nodata_fraction},
            )
        )
    for tag_name, expected_value in expectations.required_tags.items():
        observed_value = metadata.tags.get(tag_name)
        status = (
            ValidationStatus.PASS if observed_value == expected_value else ValidationStatus.FAIL
        )
        report.add(
            finding(
                f"metadata.tag.{tag_name}",
                dataset_id,
                "metadata_tag",
                status,
                Severity.INFO if status == ValidationStatus.PASS else Severity.ERROR,
                "Required metadata tag matches."
                if status == ValidationStatus.PASS
                else "Required metadata tag is missing or differs.",
                {"tag": tag_name, "value": observed_value},
                {"tag": tag_name, "value": expected_value},
            )
        )

    if metadata.min_physical_radius_m is not None:
        radius_ok = metadata.min_physical_radius_m > 0.0
        report.add(
            finding(
                "content.physical_radius",
                dataset_id,
                "physical_radius",
                ValidationStatus.PASS if radius_ok else ValidationStatus.FAIL,
                Severity.INFO if radius_ok else Severity.ERROR,
                "Minimum physical lunar radius is strictly positive."
                if radius_ok
                else "Minimum physical lunar radius is non-positive (R_ref + elevation <= 0).",
                {"min_physical_radius_m": metadata.min_physical_radius_m},
            )
        )

    role = expectations.band_role
    dtype_errors = check_band_role_dtype(role, metadata.dtypes)
    if dtype_errors:
        report.add(
            finding(
                "content.band_role_dtype",
                dataset_id,
                "band_role_dtype",
                ValidationStatus.FAIL,
                Severity.ERROR,
                "; ".join(dtype_errors),
                {"band_role": role.value, "dtypes": metadata.dtypes},
            )
        )
    domain_errors, domain_warnings = check_band_role_domain(
        role,
        metadata.dtypes,
        metadata.min_elevation_m,
        metadata.max_elevation_m,
    )
    domain_ok = not domain_errors
    domain_msg = (
        f"Band values satisfy {role.value} physical domain."
        if domain_ok
        else "; ".join(domain_errors)
    )
    report.add(
        finding(
            "content.band_role_domain",
            dataset_id,
            "band_role_domain",
            ValidationStatus.PASS if domain_ok else ValidationStatus.FAIL,
            Severity.INFO if domain_ok else Severity.ERROR,
            domain_msg,
            {
                "band_role": role.value,
                "min": metadata.min_elevation_m,
                "max": metadata.max_elevation_m,
            },
        )
    )
    for warning_msg in domain_warnings:
        report.add(
            finding(
                "content.band_role_caveat",
                dataset_id,
                "band_role_caveat",
                ValidationStatus.WARNING,
                Severity.WARNING,
                warning_msg,
                {"band_role": role.value},
            )
        )

    if expectations.require_tiled:
        report.add(
            finding(
                "metadata.tiled",
                dataset_id,
                "tiled",
                ValidationStatus.PASS if metadata.tiled else ValidationStatus.FAIL,
                Severity.INFO if metadata.tiled else Severity.ERROR,
                "Raster uses tiled layout." if metadata.tiled else "Raster is stripped, not tiled.",
                {"tiled": metadata.tiled, "is_cog_compatible": metadata.is_cog_compatible},
            )
        )

    if expectations.require_base_ifd:
        report.add(
            finding(
                "metadata.base_ifd",
                dataset_id,
                "base_ifd",
                ValidationStatus.PASS if metadata.base_ifd_selected else ValidationStatus.FAIL,
                Severity.INFO if metadata.base_ifd_selected else Severity.ERROR,
                "Base full-resolution IFD 0 selected without overview downsampling.",
            )
        )

    if expectations.require_lunar_polar_stereographic or expectations.require_moon_me:
        from simulator.geodesy.polar_stereographic import (
            GeodesyError,
            parse_lunar_polar_stereographic_crs,
            validate_lunar_datum_crs,
        )

    if expectations.require_lunar_polar_stereographic:
        if not metadata.crs_wkt:
            report.add(
                finding(
                    "metadata.lunar_crs",
                    dataset_id,
                    "lunar_crs",
                    ValidationStatus.FAIL,
                    Severity.ERROR,
                    "Missing CRS when Lunar Polar Stereographic is required.",
                )
            )
        else:
            try:
                parsed_crs = parse_lunar_polar_stereographic_crs(
                    metadata.crs_wkt,
                    require_moon_me_or_spherical_moon=expectations.require_moon_me,
                )
                variant_allowed = expectations.allow_legacy_variant_b_crs or (
                    parsed_crs.variant == "VARIANT_A"
                )
                report.add(
                    finding(
                        "metadata.lunar_crs",
                        dataset_id,
                        "lunar_crs",
                        ValidationStatus.PASS if variant_allowed else ValidationStatus.FAIL,
                        Severity.INFO if variant_allowed else Severity.ERROR,
                        f"Parsed provisional {parsed_crs.variant} Lunar Polar Stereographic CRS."
                        if variant_allowed
                        else "Legacy Variant B CRS disallowed by expectations.",
                        {
                            "status": parsed_crs.status.value,
                            "variant": parsed_crs.variant,
                            "scale_factor_k0": parsed_crs.scale_factor_k0,
                            "provisional": parsed_crs.provisional,
                        },
                    )
                )
            except GeodesyError as error:
                report.add(
                    finding(
                        "metadata.lunar_crs",
                        dataset_id,
                        "lunar_crs",
                        ValidationStatus.FAIL,
                        Severity.ERROR,
                        str(error),
                    )
                )
    elif expectations.require_moon_me:
        if not metadata.crs_wkt:
            report.add(
                finding(
                    "metadata.lunar_datum",
                    dataset_id,
                    "lunar_datum",
                    ValidationStatus.FAIL,
                    Severity.ERROR,
                    "Missing CRS when MOON_ME lunar datum is required.",
                )
            )
        else:
            try:
                frame_kind = validate_lunar_datum_crs(
                    metadata.crs_wkt,
                    require_moon_me_or_spherical_moon=True,
                )
                report.add(
                    finding(
                        "metadata.lunar_datum",
                        dataset_id,
                        "lunar_datum",
                        ValidationStatus.PASS,
                        Severity.INFO,
                        f"Validated spherical lunar datum frame ({frame_kind.value}).",
                        {"frame_kind": frame_kind.value},
                    )
                )
            except GeodesyError as error:
                report.add(
                    finding(
                        "metadata.lunar_datum",
                        dataset_id,
                        "lunar_datum",
                        ValidationStatus.FAIL,
                        Severity.ERROR,
                        str(error),
                    )
                )
    return report
