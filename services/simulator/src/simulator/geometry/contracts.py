"""Core scientific geometry contracts, Pydantic models, and error hierarchy for G4."""

from __future__ import annotations

from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

# Supported SPICE kernel roles
KernelRole = Literal["LSK", "FK", "PCK", "SPK"]

# Supported lunar reference frames
LunarBodyFixedFrame = Literal["MOON_ME", "MOON_PA", "IAU_MOON"]

# Supported SPICE aberration corrections
AberrationCorrection = Literal["NONE", "LT", "LT+S", "CN", "CN+S"]


class GeometricSolarRegime(str, Enum):
    """Polar geometric solar regime relative to the reference-body horizon."""

    CONTINUOUS_DAYLIGHT = "CONTINUOUS_DAYLIGHT"
    CONTINUOUS_DARKNESS = "CONTINUOUS_DARKNESS"
    DIURNAL_CROSSINGS = "DIURNAL_CROSSINGS"


# Backward-compatibility alias
PolarIlluminationRegime = GeometricSolarRegime


class SolarEventType(str, Enum):
    """Geometric horizon crossing event classification."""

    GEOMETRIC_SUNRISE = "GEOMETRIC_SUNRISE"
    GEOMETRIC_SUNSET = "GEOMETRIC_SUNSET"
    GRAZING_EVENT = "GRAZING_EVENT"
    NO_EVENT_DETECTED = "NO_EVENT_DETECTED"


# ---------------------------------------------------------------------------
# Error Hierarchy
# ---------------------------------------------------------------------------


class GeometryError(Exception):
    """Base error for all SPICE and lunar geometry failures."""

    def __init__(self, message: str, *, error_code: str = "GEOMETRY_ERROR") -> None:
        self.message = message
        self.error_code = error_code
        super().__init__(f"[{error_code}] {message}")


class KernelConfigurationError(GeometryError):
    """Raised when kernel definitions, file paths, or configurations are missing/invalid."""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code="KERNEL_CONFIGURATION_ERROR")


class KernelIntegrityError(GeometryError):
    """Raised when a kernel fails cryptographic SHA-256 verification or header check."""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code="KERNEL_INTEGRITY_ERROR")


class KernelDependencyError(GeometryError):
    """Raised when kernel dependencies are missing or loaded in incompatible order."""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code="KERNEL_DEPENDENCY_ERROR")


class EphemerisCoverageError(GeometryError):
    """Raised when a requested epoch falls outside the verified ephemeris coverage interval."""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code="EPHEMERIS_COVERAGE_ERROR")


class CoordinateTransformError(GeometryError):
    """Raised when coordinate frame transformation or reprojection fails."""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code="COORDINATE_TRANSFORM_ERROR")


class SpiceExecutionError(GeometryError):
    """Raised when an internal CSPICE/SpiceyPy operation fails."""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code="SPICE_EXECUTION_ERROR")


# ---------------------------------------------------------------------------
# Scientific Models
# ---------------------------------------------------------------------------


class StrictGeometryModel(BaseModel):
    """Frozen, extra-forbidding base model for immutable scientific data structures."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class KernelMetadata(StrictGeometryModel):
    """Metadata describing a single SPICE kernel."""

    name: str
    role: KernelRole
    relative_path: str
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    file_bytes: int
    source_url: str
    description: str
    load_stage: int  # 0=LSK, 1=PCK_TEXT, 2=FK, 3=PCK_BIN, 4=SPK
    dependencies: tuple[str, ...] = ()
    coverage_start_utc: str | None = None
    coverage_end_utc: str | None = None


class KernelManifest(StrictGeometryModel):
    """Cryptographically pinned collection of SPICE kernels providing ephemeris."""

    manifest_id: str
    manifest_version: str
    manifest_sha256: str
    description: str
    kernels: tuple[KernelMetadata, ...]
    supported_start_utc: str
    supported_end_utc: str
    created_at_utc: str


class EphemerisCoverage(StrictGeometryModel):
    """Verified temporal coverage interval for the active kernel constellation."""

    covered: bool
    start_utc: str
    end_utc: str
    start_et: float
    end_et: float
    active_kernel_count: int


class ScientificProvenance(StrictGeometryModel):
    """Traceable scientific provenance attached to every geometry calculation."""

    manifest_id: str
    manifest_sha256: str
    calculation_epoch_utc: str
    ephemeris_time_et: float
    reference_frame: str
    aberration_correction: str
    reference_body: str
    reference_radius_m: float
    calculation_method: str
    kernels_used: tuple[str, ...]


class SunPositionResult(StrictGeometryModel):
    """Sun position vector and distance relative to the Moon."""

    epoch_utc: str
    ephemeris_time_et: float
    reference_frame: str
    position_km: tuple[float, float, float]
    distance_km: float
    direction_unit_vector: tuple[float, float, float]
    light_time_seconds: float
    provenance: ScientificProvenance


class SubsolarPointResult(StrictGeometryModel):
    """Point on the lunar reference surface where the Sun is directly overhead."""

    epoch_utc: str
    ephemeris_time_et: float
    reference_frame: str
    latitude_deg: float
    longitude_deg: float
    subsolar_distance_km: float
    subsolar_vector_km: tuple[float, float, float]
    provenance: ScientificProvenance


class EarthPositionResult(StrictGeometryModel):
    """Earth position vector and distance relative to the Moon."""

    epoch_utc: str
    ephemeris_time_et: float
    reference_frame: str
    position_km: tuple[float, float, float]
    distance_km: float
    direction_unit_vector: tuple[float, float, float]
    light_time_seconds: float
    provenance: ScientificProvenance


class SubearthPointResult(StrictGeometryModel):
    """Sub-Earth point on lunar reference surface reflecting optical and physical libration."""

    epoch_utc: str
    ephemeris_time_et: float
    reference_frame: str
    latitude_deg: float
    longitude_deg: float
    subearth_distance_km: float
    subearth_vector_km: tuple[float, float, float]
    provenance: ScientificProvenance


class EarthGeometryResult(StrictGeometryModel):
    """Local Earth elevation, azimuth, and zenith at an individual lunar location (DTE link)."""

    latitude_deg: float
    longitude_deg: float
    elevation_datum_m: float
    epoch_utc: str
    ephemeris_time_et: float
    reference_frame: str
    earth_elevation_deg: float  # Angle relative to reference-body horizon (-90 to +90)
    earth_azimuth_deg: float | None  # Clockwise from North, None if zenith/nadir
    azimuth_defined: bool = True
    earth_zenith_deg: float  # 90.0 - earth_elevation_deg (0 to 180)
    earth_direction_local: tuple[float, float, float]  # Topocentric (East, North, Up) unit vector
    earth_direction_moon_me: tuple[float, float, float]  # Unit vector in MOON_ME Cartesian frame
    reference_body_normal: tuple[float, float, float]  # Outward normal of reference body in MOON_ME
    is_above_reference_horizon: bool  # True if earth_elevation_deg > 0.0 (Direct LOS to Earth)
    subearth_latitude_deg: float  # Sub-Earth latitude (lunar libration in latitude)
    subearth_longitude_deg: float  # Sub-Earth longitude (lunar libration in longitude)
    earth_distance_km: float
    provenance: ScientificProvenance


class SolarGeometryResult(StrictGeometryModel):
    """Local solar elevation, azimuth, and zenith at an individual lunar location."""

    latitude_deg: float
    longitude_deg: float
    elevation_datum_m: float
    epoch_utc: str
    ephemeris_time_et: float
    reference_frame: str
    solar_elevation_deg: float  # Angle relative to reference-body horizon (-90 to +90)
    solar_azimuth_deg: float | None  # Clockwise from North, None if zenith/nadir
    azimuth_defined: bool = True  # False when Sun is at exact zenith or nadir
    solar_zenith_deg: float  # 90.0 - solar_elevation_deg (0 to 180)
    sun_direction_local: tuple[float, float, float]  # Topocentric (East, North, Up) unit vector
    sun_direction_moon_me: tuple[float, float, float]  # Unit vector in MOON_ME Cartesian frame
    reference_body_normal: tuple[float, float, float]  # Outward normal of reference body in MOON_ME
    is_above_reference_horizon: bool  # True if solar_elevation_deg > 0.0
    subsolar_latitude_deg: float
    subsolar_longitude_deg: float
    sun_distance_km: float
    provenance: ScientificProvenance


class SunTerrainVectorResult(StrictGeometryModel):
    """Structured solar vector contract for G5 terrain raycasting and physical shadows."""

    sun_direction_moon_me: tuple[float, float, float]  # Unit vector in MOON_ME Cartesian frame
    sun_direction_local_enu: tuple[float, float, float]  # Topocentric (East, North, Up) unit vector
    solar_elevation_deg: float  # Angle relative to reference-body horizon
    solar_azimuth_deg: float | None  # Clockwise from North, None if undefined
    azimuth_defined: bool  # False if undefined at zenith/nadir
    reference_frame: str = "MOON_ME"
    epoch_utc: str
    epoch_et: float
    sun_distance_km: float
    kernel_manifest_id: str
    aberration_correction: str
    provenance: ScientificProvenance


class SolarEventResult(StrictGeometryModel):
    """Geometric horizon crossing event result."""

    event_type: SolarEventType
    event_detected: bool
    event_time_utc: str | None
    event_time_et: float | None
    solar_elevation_deg: float | None
    achieved_precision_seconds: float | None
    bisection_iterations: int = 0
    start_utc: str
    end_utc: str
    min_elevation_deg: float
    max_elevation_deg: float
    provenance: ScientificProvenance


class SolarTimeSeriesSample(StrictGeometryModel):
    """A single sample in a solar geometry time-series."""

    epoch_utc: str
    ephemeris_time_et: float
    solar_elevation_deg: float
    solar_azimuth_deg: float | None
    azimuth_defined: bool = True
    solar_zenith_deg: float
    is_above_reference_horizon: bool
    sun_distance_km: float


class SolarTimeSeriesResult(StrictGeometryModel):
    """Time-series of solar geometry across a specified interval."""

    latitude_deg: float
    longitude_deg: float
    elevation_datum_m: float
    start_utc: str
    end_utc: str
    step_seconds: float
    sample_count: int
    samples: tuple[SolarTimeSeriesSample, ...]
    min_solar_elevation_deg: float
    max_solar_elevation_deg: float
    mean_solar_elevation_deg: float
    solar_regime: GeometricSolarRegime
    illumination_regime: GeometricSolarRegime
    provenance: ScientificProvenance
