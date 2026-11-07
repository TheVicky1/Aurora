"""Stable domain contracts. Angles are degrees; distances/heights are meters; timestamps are UTC."""

from datetime import datetime
from enum import Enum
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator

LatitudeDegrees = Annotated[float, Field(ge=-90.0, le=90.0)]
LongitudeDegrees = Annotated[float, Field(ge=-180.0, le=180.0)]
NonNegativeMeters = Annotated[float, Field(ge=0.0)]


class MissionKind(str, Enum):
    SOLAR_ROVER = "solar_rover"
    SHORT_LANDER = "short_lander"
    POLAR_LANDER = "polar_lander"
    SCIENCE_RESOURCE = "science_resource"


class LunarCoordinate(BaseModel):
    """Planetocentric latitude/positive-east longitude in the Moon_ME frame."""

    latitude_deg: LatitudeDegrees
    longitude_deg: LongitudeDegrees
    height_m: NonNegativeMeters = 0.0
    frame: Literal["MOON_ME"] = "MOON_ME"


class MissionProfile(BaseModel):
    id: MissionKind
    duration_hours: Annotated[float, Field(gt=0.0, le=24 * 365)]


class SimulationConfiguration(BaseModel):
    observer_height_m: NonNegativeMeters = 0.0
    step_seconds: Annotated[int, Field(ge=1, le=86_400)] = 300
    terrain_dataset_id: str | None = None
    ephemeris_provider: Literal["spice"] = "spice"


class SimulationRequest(BaseModel):
    coordinate: LunarCoordinate
    start_time_utc: datetime
    mission: MissionProfile
    configuration: SimulationConfiguration = Field(default_factory=SimulationConfiguration)

    @field_validator("start_time_utc")
    @classmethod
    def timestamp_must_be_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("start_time_utc must include a UTC offset")
        return value


class TerrainDatasetMetadata(BaseModel):
    dataset_id: str
    source_url: str
    vertical_unit: Literal["m"] = "m"
    horizontal_crs: str
    nominal_resolution_m: float | None = Field(default=None, gt=0)


class EphemerisConfiguration(BaseModel):
    provider: Literal["spice"] = "spice"
    kernel_manifest_path: str | None = None


class CelestialPosition(BaseModel):
    body: Literal["SUN", "EARTH"]
    azimuth_deg: float
    elevation_deg: float
    distance_km: float = Field(gt=0)
    epoch_utc: datetime


class HorizonProfile(BaseModel):
    azimuth_step_deg: float = Field(gt=0, le=360)
    elevations_deg: list[float]
    terrain_dataset_id: str


class IlluminationResult(BaseModel):
    status: Literal["not_computed"] = "not_computed"
    reason: str


class CommunicationResult(BaseModel):
    status: Literal["not_computed"] = "not_computed"
    reason: str


class TerrainAssessment(BaseModel):
    status: Literal["not_computed"] = "not_computed"
    reason: str


class PowerAssessment(BaseModel):
    status: Literal["not_computed"] = "not_computed"
    reason: str


class MissionSuitability(BaseModel):
    status: Literal["not_computed"] = "not_computed"
    reason: str


class UncertaintyAssessment(BaseModel):
    status: Literal["not_computed"] = "not_computed"
    reason: str


class DatasetProvenance(BaseModel):
    dataset_id: str
    status: Literal["not_loaded", "loaded", "validated"]
    source_url: str | None = None
    sha256: str | None = None


class SimulationResult(BaseModel):
    simulation_id: UUID = Field(default_factory=uuid4)
    status: Literal["blocked"] = "blocked"
    request: SimulationRequest
    warnings: list[str]
    limitation: str
