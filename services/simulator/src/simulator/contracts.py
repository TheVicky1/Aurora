"""Stable domain contracts. Angles are degrees; distances/heights are meters; timestamps are UTC."""

from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, Strict, field_validator

FiniteNumber = Annotated[float, Strict(), Field(allow_inf_nan=False)]
StrictInteger = Annotated[int, Strict()]
LatitudeDegrees = Annotated[FiniteNumber, Field(ge=-90.0, le=90.0)]
LongitudeDegrees = Annotated[FiniteNumber, Field(ge=-180.0, le=180.0)]
NonNegativeMeters = Annotated[FiniteNumber, Field(ge=0.0)]
PositiveFiniteNumber = Annotated[FiniteNumber, Field(gt=0.0)]


class ContractModel(BaseModel):
    """Public contract base: reject unknown keys and JSON-incompatible numerics."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


class MissionKind(str, Enum):
    SOLAR_ROVER = "solar_rover"
    SHORT_LANDER = "short_lander"
    POLAR_LANDER = "polar_lander"
    SCIENCE_RESOURCE = "science_resource"


class LunarCoordinate(ContractModel):
    """Planetocentric latitude/positive-east longitude in the Moon_ME frame."""

    latitude_deg: LatitudeDegrees
    longitude_deg: LongitudeDegrees
    height_m: NonNegativeMeters = 0.0
    frame: Literal["MOON_ME"] = "MOON_ME"


class MissionProfile(ContractModel):
    id: MissionKind
    duration_hours: Annotated[PositiveFiniteNumber, Field(le=24 * 365)]


class SimulationConfiguration(ContractModel):
    observer_height_m: NonNegativeMeters = 0.0
    step_seconds: Annotated[StrictInteger, Field(ge=1, le=86_400)] = 300
    terrain_dataset_id: str | None = None
    ephemeris_provider: Literal["spice"] = "spice"

    @field_validator("step_seconds", mode="before")
    @classmethod
    def normalize_integer_json_number(cls, value: object) -> object:
        """Accept a JSON number only when its floating representation is integral."""
        if isinstance(value, float) and value.is_integer():
            return int(value)
        return value


class SimulationRequest(ContractModel):
    coordinate: LunarCoordinate
    start_time_utc: datetime = Field(
        description="An offset-aware ISO 8601 instant expressed in UTC (+00:00 or Z).",
        json_schema_extra={"pattern": r"(?:Z|\+00:00)$"},
    )
    mission: MissionProfile
    configuration: SimulationConfiguration = Field(default_factory=SimulationConfiguration)

    @field_validator("start_time_utc", mode="before")
    @classmethod
    def timestamp_must_be_iso_datetime(cls, value: object) -> object:
        """Reject non-ISO strings before Pydantic can coerce them to datetimes."""
        if isinstance(value, datetime):
            return value
        if not isinstance(value, str):
            raise ValueError("start_time_utc must be an ISO 8601 UTC timestamp")
        try:
            datetime.fromisoformat(value)
        except ValueError as error:
            raise ValueError("start_time_utc must be an ISO 8601 UTC timestamp") from error
        return value

    @field_validator("start_time_utc")
    @classmethod
    def timestamp_must_be_aware(cls, value: datetime) -> datetime:
        """Require the parsed instant to be explicitly represented in UTC."""
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("start_time_utc must include a UTC offset")
        if value.utcoffset() != timedelta(0):
            raise ValueError("start_time_utc must be expressed in UTC (+00:00 or Z)")
        return value.astimezone(UTC)


class TerrainDatasetMetadata(ContractModel):
    dataset_id: str
    source_url: str
    vertical_unit: Literal["m"] = "m"
    horizontal_crs: str
    nominal_resolution_m: PositiveFiniteNumber | None = None


class EphemerisConfiguration(ContractModel):
    provider: Literal["spice"] = "spice"
    kernel_manifest_path: str | None = None


class CelestialPosition(ContractModel):
    body: Literal["SUN", "EARTH"]
    azimuth_deg: FiniteNumber
    elevation_deg: FiniteNumber
    distance_km: PositiveFiniteNumber
    epoch_utc: datetime

    @field_validator("epoch_utc")
    @classmethod
    def epoch_must_be_utc(cls, value: datetime) -> datetime:
        """Require result epochs to be explicitly represented in UTC."""
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("epoch_utc must include a UTC offset")
        if value.utcoffset() != timedelta(0):
            raise ValueError("epoch_utc must be expressed in UTC (+00:00 or Z)")
        return value.astimezone(UTC)


class HorizonProfile(ContractModel):
    azimuth_step_deg: Annotated[PositiveFiniteNumber, Field(le=360)]
    elevations_deg: list[FiniteNumber]
    terrain_dataset_id: str


class IlluminationResult(ContractModel):
    status: Literal["not_computed"] = "not_computed"
    reason: str


class CommunicationResult(ContractModel):
    status: Literal["not_computed"] = "not_computed"
    reason: str


class TerrainAssessment(ContractModel):
    status: Literal["not_computed"] = "not_computed"
    reason: str


class PowerAssessment(ContractModel):
    status: Literal["not_computed"] = "not_computed"
    reason: str


class MissionSuitability(ContractModel):
    status: Literal["not_computed"] = "not_computed"
    reason: str


class UncertaintyAssessment(ContractModel):
    status: Literal["not_computed"] = "not_computed"
    reason: str


class DatasetProvenance(ContractModel):
    dataset_id: str
    status: Literal["not_loaded", "loaded", "validated"]
    source_url: str | None = None
    sha256: str | None = None


class SimulationResult(ContractModel):
    simulation_id: UUID = Field(default_factory=uuid4)
    status: Literal["blocked"] = "blocked"
    request: SimulationRequest
    warnings: list[str]
    limitation: str


class HealthResponse(ContractModel):
    """The liveness response for the public HTTP boundary."""

    status: Literal["ok"] = "ok"
    service: Literal["simulator"] = "simulator"
    version: str


class CapabilityResponse(ContractModel):
    """Capabilities the deployed simulator can truthfully provide now."""

    coordinate_validation: bool
    utc_validation: bool
    spice_ephemeris: bool
    terrain_horizon: bool
    reason: str


class CapabilityUnavailableDetail(ContractModel):
    """Fail-closed explanation returned when simulation science is unavailable."""

    code: Literal["capability_unavailable"]
    message: str
    request_coordinate: LunarCoordinate


class CapabilityUnavailableResponse(ContractModel):
    """The HTTP 503 payload envelope used by FastAPI."""

    detail: CapabilityUnavailableDetail
