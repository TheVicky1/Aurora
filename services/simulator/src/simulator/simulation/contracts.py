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


class ShadowComputationMethod(StrEnum):
    """Algorithmic method used for evaluating terrain illumination and shadows."""

    HORIZON_PROFILE = "HORIZON_PROFILE"
    TERRAIN_RAYCAST = "TERRAIN_RAYCAST"
    HYBRID_CROSS_CHECK = "HYBRID_CROSS_CHECK"


class PsrClassification(StrEnum):
    """Evidence-based candidate classification for Permanently Shadowed Regions."""

    OBSERVED_PERSISTENT_SHADOW = "OBSERVED_PERSISTENT_SHADOW"
    HIGH_SHADOW_PERSISTENCE = "HIGH_SHADOW_PERSISTENCE"
    INTERMITTENT_ILLUMINATION = "INTERMITTENT_ILLUMINATION"
    REGULAR_ILLUMINATION = "REGULAR_ILLUMINATION"
    INSUFFICIENT_TEMPORAL_COVERAGE = "INSUFFICIENT_TEMPORAL_COVERAGE"
    UNKNOWN = "UNKNOWN"


class ContinuousIntervalType(StrEnum):
    """Type of uninterrupted illumination interval."""

    DAYLIGHT = "DAYLIGHT"
    DARKNESS = "DARKNESS"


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
    uncertainty_model: str = "GAUSSIAN_PROPAGATION"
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
        if not v:
            raise ValueError("Horizon profile must contain at least one directional sample.")
        return v

    def get_horizon_elevation(self, azimuth_deg: float) -> float:
        """Evaluate terrain horizon elevation at an azimuth using circular interpolation."""
        az = azimuth_deg % 360.0
        n = len(self.samples)
        if n == 1:
            return self.samples[0].horizon_elevation_deg

        # Azimuths are stored strictly sorted ascending [0, 360)
        # Find adjacent sample brackets
        az_list = [s.azimuth_deg for s in self.samples]
        if az <= az_list[0] or az >= az_list[-1]:
            # Circular wraparound bracket between last and first
            s_prev = self.samples[-1]
            s_next = self.samples[0]
            az_prev = s_prev.azimuth_deg - 360.0 if az <= az_list[0] else s_prev.azimuth_deg
            az_next = s_next.azimuth_deg if az <= az_list[0] else s_next.azimuth_deg + 360.0
            fraction = (az - az_prev) / (az_next - az_prev)
            return s_prev.horizon_elevation_deg + fraction * (
                s_next.horizon_elevation_deg - s_prev.horizon_elevation_deg
            )

        # Standard linear interpolation bracket
        for i in range(n - 1):
            if az_list[i] <= az <= az_list[i + 1]:
                s0 = self.samples[i]
                s1 = self.samples[i + 1]
                fraction = (az - s0.azimuth_deg) / (s1.azimuth_deg - s0.azimuth_deg)
                return s0.horizon_elevation_deg + fraction * (
                    s1.horizon_elevation_deg - s0.horizon_elevation_deg
                )

        return self.samples[0].horizon_elevation_deg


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
    status: SunVisibilityStatus
    is_visible: bool
    sun_direction_moon_me: tuple[float, float, float]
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
    samples: tuple[TemporalIlluminationSample, ...]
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
    temporal_analysis: TemporalIlluminationResult | None = None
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
