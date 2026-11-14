"""Scientific simulation contracts, typed results, and exception hierarchies for Aurora G5.

Enforces strict Pydantic models, immutable tuples, explicit units, scientific provenance,
and fail-closed error handling across terrain horizons, direct Sun visibility, spatial
shadows, temporal illumination analysis, and PSR candidate classifications.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictSimulationModel(BaseModel):
    """Base model enforcing immutability, strict type checking, and forbidding extra fields."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        strict=True,
    )


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------
class SunVisibilityStatus(StrEnum):
    """Direct solar visibility classification at a lunar surface point."""

    DIRECTLY_ILLUMINATED = "DIRECTLY_ILLUMINATED"
    TERRAIN_SHADOWED = "TERRAIN_SHADOWED"
    BELOW_GEOMETRIC_HORIZON = "BELOW_GEOMETRIC_HORIZON"
    INVALID_OR_UNKNOWN = "INVALID_OR_UNKNOWN"
    PARTIAL_COVERAGE = "PARTIAL_COVERAGE"


class EarthVisibilityStatus(StrEnum):
    """Direct-to-Earth (DTE) visibility and line-of-sight status at a lunar surface point."""

    DIRECT_LOS_OPEN = "DIRECT_LOS_OPEN"
    TERRAIN_OCCULTED = "TERRAIN_OCCULTED"
    BELOW_GEOMETRIC_HORIZON = "BELOW_GEOMETRIC_HORIZON"
    INVALID_OR_UNKNOWN = "INVALID_OR_UNKNOWN"


class ShadowComputationMethod(StrEnum):
    """Algorithmic method used for evaluating terrain illumination and shadows."""

    HORIZON_PROFILE = "HORIZON_PROFILE"
    TERRAIN_RAYCAST = "TERRAIN_RAYCAST"
    HYBRID_CROSS_CHECK = "HYBRID_CROSS_CHECK"


class RaycastBoundaryPolicy(StrEnum):
    """Policy for rays that exit the DEM boundary before reaching required search distance."""

    FAIL_CLOSED_UNKNOWN = "FAIL_CLOSED_UNKNOWN"  # Boundary exit before required domain -> unknown
    UNOBSTRUCTED_AT_BOUNDARY = "UNOBSTRUCTED_AT_BOUNDARY"  # Assume unobstructed at raster edge
    PERMIT_TRUNCATED_ILLUMINATION = (
        "UNOBSTRUCTED_AT_BOUNDARY"  # Alias for permissive boundary policy
    )


class RaycastNoDataPolicy(StrEnum):
    """Policy for rays encountering missing or NoData elevation values."""

    FAIL_CLOSED_ON_UNKNOWN_TERRAIN = "FAIL_CLOSED_ON_UNKNOWN_TERRAIN"
    IGNORE_NODATA = "IGNORE_NODATA"
    SKIP_NODATA_SPECULATIVE = "IGNORE_NODATA"  # Alias for permissive speculative traversal


class PsrClassification(StrEnum):
    """Evidence-based candidate classification for Permanently Shadowed Regions."""

    OBSERVED_PERSISTENT_SHADOW_IN_WINDOW = "OBSERVED_PERSISTENT_SHADOW_IN_WINDOW"
    OBSERVED_PERSISTENT_SHADOW = (
        "OBSERVED_PERSISTENT_SHADOW_IN_WINDOW"  # Backwards compatibility alias
    )
    CANDIDATE_PSR_ANNUAL_CYCLE = "CANDIDATE_PSR_ANNUAL_CYCLE"
    SHORT_WINDOW_PERSISTENT_DARKNESS = "SHORT_WINDOW_PERSISTENT_DARKNESS"
    HIGH_SHADOW_PERSISTENCE = "HIGH_SHADOW_PERSISTENCE"
    INTERMITTENT_ILLUMINATION = "INTERMITTENT_ILLUMINATION"
    REGULAR_ILLUMINATION = "REGULAR_ILLUMINATION"
    INSUFFICIENT_TEMPORAL_COVERAGE = "INSUFFICIENT_TEMPORAL_COVERAGE"
    UNKNOWN = "UNKNOWN"


class ContinuousIntervalType(StrEnum):
    """Type of uninterrupted illumination interval."""

    DAYLIGHT = "DAYLIGHT"
    DARKNESS = "DARKNESS"


class IntervalDurationType(StrEnum):
    """Evaluation confidence type for illumination interval durations."""

    SAMPLED_ESTIMATE = "SAMPLED_ESTIMATE"
    EVENT_REFINED = "EVENT_REFINED"


class UncertaintyEvaluationState(StrEnum):
    """Evaluation state of uncertainty propagation in scientific calculations."""

    UNMODELLED = "UNMODELLED"
    PARAMETRIC_TOLERANCE = "PARAMETRIC_TOLERANCE"
    MEASURED_PROPAGATION = "MEASURED_PROPAGATION"
    EMPIRICAL_PROPAGATED = "MEASURED_PROPAGATION"  # Alias for measured propagation


# ---------------------------------------------------------------------------
# Scientific Provenance
# ---------------------------------------------------------------------------
class SimulationProvenance(StrictSimulationModel):
    """Traceable scientific provenance for all G5 simulation calculations."""

    terrain_dataset_id: str
    terrain_crs: str
    coordinate_frame: str = "MOON_ME"
    kernel_manifest_id: str | None = None
    calculation_epoch_utc: str | None = None
    calculation_method: str
    horizontal_resolution_m: float | None = None
    uncertainty_model: str = "UNMODELLED"
    uncertainty_state: UncertaintyEvaluationState = UncertaintyEvaluationState.UNMODELLED
    dataset_fingerprint: str | None = None
    created_at_utc: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat().replace("+00:00", "Z")
    )


# ---------------------------------------------------------------------------
# Terrain Horizon Models
# ---------------------------------------------------------------------------
class HorizonSample(StrictSimulationModel):
    """A single directional sample in a terrain horizon profile."""

    azimuth_deg: float = Field(ge=0.0, lt=360.0)
    horizon_elevation_deg: float = Field(ge=-90.0, le=90.0)
    distance_m: float = Field(ge=0.0)
    elevation_m: float
    elevation_uncertainty_m: float | None = None
    angle_uncertainty_deg: float | None = None
    is_valid: bool = True


class TerrainHorizonProfile(StrictSimulationModel):
    """Complete 360-degree terrain horizon profile at an observer location."""

    observer_lat_deg: float = Field(ge=-90.0, le=90.0)
    observer_lon_deg: float = Field(ge=-180.0, le=360.0)
    observer_elevation_m: float
    observer_height_m: float = Field(default=0.0, ge=0.0)
    maximum_distance_m: float = Field(gt=0.0)
    azimuth_step_deg: float = Field(gt=0.0, le=90.0)
    samples: tuple[HorizonSample, ...]
    is_complete: bool = True
    provenance: SimulationProvenance

    @field_validator("samples")
    @classmethod
    def validate_samples_count(cls, v: tuple[HorizonSample, ...]) -> tuple[HorizonSample, ...]:
        if len(v) < 3:
            raise ValueError(
                "Horizon profile must contain at least 3 directional samples "
                "to evaluate circular horizon."
            )
        azimuths = [s.azimuth_deg for s in v]
        for i in range(len(azimuths) - 1):
            if azimuths[i] >= azimuths[i + 1]:
                raise ValueError(
                    f"Horizon samples must be strictly sorted by azimuth in ascending order. "
                    f"Found {azimuths[i]} >= {azimuths[i + 1]} at index {i}."
                )
        return v

    def get_horizon_elevation(self, azimuth_deg: float) -> float | None:
        """Interpolate only from valid support; None denotes unknown terrain.

        At an exact sample only that sample contributes. Between samples both
        brackets must be valid, including the circular last/first interval.
        Numeric legacy sentinels never substitute for the is_valid contract.
        """
        az = azimuth_deg % 360.0
        for sample in self.samples:
            if az == sample.azimuth_deg:
                return sample.horizon_elevation_deg if sample.is_valid else None
        for index, previous in enumerate(self.samples):
            following = self.samples[(index + 1) % len(self.samples)]
            start = previous.azimuth_deg
            end = following.azimuth_deg
            query = az
            if index == len(self.samples) - 1:
                end += 360.0
                if query < start:
                    query += 360.0
            if start < query < end:
                if not previous.is_valid or not following.is_valid:
                    return None
                fraction = (query - start) / (end - start)
                return previous.horizon_elevation_deg + fraction * (
                    following.horizon_elevation_deg - previous.horizon_elevation_deg
                )
        return None


# ---------------------------------------------------------------------------
# Direct Sun Visibility Models
# ---------------------------------------------------------------------------
class TerrainVisibilityResult(StrictSimulationModel):
    """Direct solar visibility outcome at a specific point and epoch."""

    observer_lat_deg: float
    observer_lon_deg: float
    epoch_utc: str
    solar_elevation_deg: float
    solar_azimuth_deg: float | None
    azimuth_defined: bool = True
    horizon_elevation_deg: float | None
    elevation_margin_deg: float | None
    elevation_margin_uncertainty_deg: float | None = None
    uncertainty_state: UncertaintyEvaluationState = UncertaintyEvaluationState.UNMODELLED
    status: SunVisibilityStatus
    is_visible: bool
    sun_direction_moon_me: tuple[float, float, float]
    method: ShadowComputationMethod
    provenance: SimulationProvenance


class TerrainEarthVisibilityResult(StrictSimulationModel):
    """Direct-to-Earth (DTE) line-of-sight visibility outcome at a specific point and epoch."""

    observer_lat_deg: float
    observer_lon_deg: float
    epoch_utc: str
    earth_elevation_deg: float
    earth_azimuth_deg: float | None
    azimuth_defined: bool = True
    horizon_elevation_deg: float | None
    elevation_margin_deg: float | None
    elevation_margin_uncertainty_deg: float | None = None
    uncertainty_state: UncertaintyEvaluationState = UncertaintyEvaluationState.UNMODELLED
    status: EarthVisibilityStatus
    is_visible: bool
    distance_to_occulting_obstacle_m: float | None = None
    earth_direction_moon_me: tuple[float, float, float]
    subearth_latitude_deg: float
    subearth_longitude_deg: float
    earth_distance_km: float
    method: ShadowComputationMethod
    provenance: SimulationProvenance


# ---------------------------------------------------------------------------
# Spatial Shadow Models
# ---------------------------------------------------------------------------
class SpatialShadowMapResult(StrictSimulationModel):
    """2D spatial illumination and terrain shadow map across a regional raster bounding box."""

    epoch_utc: str
    bounds_m: tuple[float, float, float, float]  # (min_x, min_y, max_x, max_y)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    resolution_m: float = Field(gt=0.0)
    solar_elevation_deg: float
    solar_azimuth_deg: float | None
    azimuth_defined: bool = True
    illumination_mask: tuple[tuple[bool, ...], ...]
    shadow_mask: tuple[tuple[bool, ...], ...]
    unknown_mask: tuple[tuple[bool, ...], ...]
    illuminated_cell_count: int = Field(ge=0)
    shadowed_cell_count: int = Field(ge=0)
    unknown_cell_count: int = Field(ge=0)
    partial_coverage_cell_count: int = Field(default=0, ge=0)
    boundary_policy: RaycastBoundaryPolicy = RaycastBoundaryPolicy.FAIL_CLOSED_UNKNOWN
    nodata_policy: RaycastNoDataPolicy = RaycastNoDataPolicy.FAIL_CLOSED_ON_UNKNOWN_TERRAIN
    method: ShadowComputationMethod
    provenance: SimulationProvenance


# ---------------------------------------------------------------------------
# Temporal Illumination Models
# ---------------------------------------------------------------------------
class ContinuousInterval(StrictSimulationModel):
    """An uninterrupted period of either daylight or darkness."""

    interval_type: ContinuousIntervalType
    start_utc: str
    end_utc: str
    duration_seconds: float = Field(ge=0.0)
    sample_count: int = Field(ge=1)
    duration_type: IntervalDurationType = IntervalDurationType.SAMPLED_ESTIMATE
    transition_precision_seconds: float | None = None


class TemporalIlluminationSample(StrictSimulationModel):
    """One discrete observation in a temporal illumination simulation."""

    epoch_utc: str
    solar_elevation_deg: float
    solar_azimuth_deg: float | None
    horizon_elevation_deg: float | None
    elevation_margin_deg: float | None
    status: SunVisibilityStatus
    is_illuminated: bool


class TemporalIlluminationResult(StrictSimulationModel):
    """Time-series illumination and darkness duration statistics across a temporal interval."""

    observer_lat_deg: float
    observer_lon_deg: float
    start_utc: str
    end_utc: str
    step_seconds: float = Field(gt=0.0)
    total_duration_seconds: float = Field(ge=0.0)
    sample_count: int = Field(ge=0)
    valid_sample_count: int = Field(ge=0)
    illuminated_sample_count: int = Field(ge=0)
    shadowed_sample_count: int = Field(ge=0)
    unknown_sample_count: int = Field(ge=0)
    illumination_percentage: float = Field(ge=0.0, le=100.0)
    shadow_percentage: float = Field(ge=0.0, le=100.0)
    longest_continuous_daylight: ContinuousInterval | None = None
    longest_continuous_darkness: ContinuousInterval | None = None
    transitions_count: int = Field(ge=0)
    coverage_fraction: float = Field(ge=0.0, le=1.0)
    duration_type: IntervalDurationType = IntervalDurationType.SAMPLED_ESTIMATE
    transition_refinement_applied: bool = False
    samples: tuple[TemporalIlluminationSample, ...]
    provenance: SimulationProvenance


class TemporalEarthVisibilitySample(StrictSimulationModel):
    """One discrete observation in a temporal Direct-to-Earth visibility simulation."""

    epoch_utc: str
    earth_elevation_deg: float
    earth_azimuth_deg: float | None
    horizon_elevation_deg: float | None
    elevation_margin_deg: float | None
    status: EarthVisibilityStatus
    is_visible: bool


class TemporalEarthVisibilityResult(StrictSimulationModel):
    """Time-series Direct-to-Earth visibility and comm window statistics across an interval."""

    observer_lat_deg: float
    observer_lon_deg: float
    start_utc: str
    end_utc: str
    step_seconds: float = Field(gt=0.0)
    total_duration_seconds: float = Field(ge=0.0)
    sample_count: int = Field(ge=0)
    valid_sample_count: int = Field(ge=0)
    visible_sample_count: int = Field(ge=0)
    occulted_sample_count: int = Field(ge=0)
    unknown_sample_count: int = Field(ge=0)
    visibility_percentage: float = Field(ge=0.0, le=100.0)
    occulted_percentage: float = Field(ge=0.0, le=100.0)
    longest_continuous_visibility: ContinuousInterval | None = None
    longest_continuous_blackout: ContinuousInterval | None = None
    transitions_count: int = Field(ge=0)
    coverage_fraction: float = Field(ge=0.0, le=1.0)
    duration_type: IntervalDurationType = IntervalDurationType.SAMPLED_ESTIMATE
    samples: tuple[TemporalEarthVisibilitySample, ...]
    provenance: SimulationProvenance


# ---------------------------------------------------------------------------
# PSR Candidate Models
# ---------------------------------------------------------------------------
class PsrAnalysisResult(StrictSimulationModel):
    """Evidence-based candidate classification for Permanently Shadowed Regions."""

    observer_lat_deg: float
    observer_lon_deg: float
    start_utc: str
    end_utc: str
    total_duration_seconds: float = Field(ge=0.0)
    sample_count: int = Field(ge=0)
    valid_sample_count: int = Field(ge=0)
    shadow_sample_count: int = Field(ge=0)
    shadow_persistence_pct: float = Field(ge=0.0, le=100.0)
    longest_darkness_seconds: float = Field(ge=0.0)
    temporal_coverage_fraction: float = Field(ge=0.0, le=1.0)
    classification: PsrClassification
    classification_rationale: str
    confidence_score: float = Field(ge=0.0, le=1.0)
    is_psr_candidate: bool
    analysis_baseline_days: float = Field(default=29.530589, gt=0.0)
    provenance: SimulationProvenance


# ---------------------------------------------------------------------------
# G6 Handoff Bundle
# ---------------------------------------------------------------------------
class G6HandoffBundle(StrictSimulationModel):
    """Consolidated scientific handoff bundle for downstream landing-site suitability (G6)."""

    observer_lat_deg: float
    observer_lon_deg: float
    epoch_utc: str | None = None
    visibility_at_epoch: TerrainVisibilityResult | None = None
    earth_visibility_at_epoch: TerrainEarthVisibilityResult | None = None
    temporal_analysis: TemporalIlluminationResult | None = None
    earth_temporal_analysis: TemporalEarthVisibilityResult | None = None
    psr_analysis: PsrAnalysisResult | None = None
    terrain_horizon: TerrainHorizonProfile | None = None
    provenance: SimulationProvenance


# ---------------------------------------------------------------------------
# Exception Hierarchy
# ---------------------------------------------------------------------------
class SimulationError(Exception):
    """Base exception for all G5 scientific simulation errors."""


class SimulationConfigurationError(SimulationError):
    """Raised when simulation parameters, boundaries, or configs are invalid."""


class SimulationGeometryError(SimulationError):
    """Raised when celestial geometry inputs or transformations fail validation."""


class SimulationTerrainError(SimulationError):
    """Raised when terrain data is corrupted, inaccessible, or outside bounds."""


class SimulationInsufficientCoverageError(SimulationError):
    """Raised when temporal or spatial coverage is inadequate to support a scientific claim."""
