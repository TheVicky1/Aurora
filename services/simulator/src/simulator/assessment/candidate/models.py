"""Candidate landing site and footprint models for Project Aurora Gate G6."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Any

from pydantic import Field, model_validator

from simulator.assessment.contracts import FootprintShape, StrictAssessmentModel


class LandingFootprint(StrictAssessmentModel):
    """Spatial landing footprint encompassing the candidate landing area."""

    footprint_id: str
    center_latitude_deg: float = Field(ge=-90.0, le=90.0)
    center_longitude_deg: float = Field(ge=-180.0, le=360.0)
    shape: FootprintShape = FootprintShape.CIRCULAR
    radius_m: float | None = Field(default=None, gt=0.0)
    width_m: float | None = Field(default=None, gt=0.0)
    length_m: float | None = Field(default=None, gt=0.0)
    orientation_azimuth_deg: float = Field(default=0.0, ge=0.0, lt=360.0)
    crs: str = "IAU_2015:30100"
    resolution_m: float = Field(default=20.0, gt=0.0)

    @model_validator(mode="after")
    def validate_shape_dimensions(self) -> LandingFootprint:
        """Validate dimensions correspond to selected shape."""
        if self.shape == FootprintShape.CIRCULAR:
            if self.radius_m is None:
                raise ValueError("CIRCULAR footprints require a positive radius_m.")
        elif self.shape == FootprintShape.RECTANGULAR:
            if self.width_m is None or self.length_m is None:
                raise ValueError("RECTANGULAR footprints require positive width_m and length_m.")
        return self

    @property
    def area_m2(self) -> float:
        """Calculate nominal footprint area in square metres."""
        if self.shape == FootprintShape.CIRCULAR:
            assert self.radius_m is not None
            return math.pi * (self.radius_m**2)
        assert self.width_m is not None and self.length_m is not None
        return self.width_m * self.length_m


class CandidateSite(StrictAssessmentModel):
    """A designated lunar surface location under evaluation for mission suitability."""

    candidate_id: str
    name: str
    description: str = ""
    latitude_deg: float = Field(ge=-90.0, le=90.0)
    longitude_deg: float = Field(ge=-180.0, le=360.0)
    coordinate_frame: str = "MOON_ME"
    footprint: LandingFootprint
    terrain_dataset_id: str
    simulation_reference: str | None = None
    version: int = Field(default=1, ge=1)
    is_archived: bool = False
    created_at_utc: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    updated_at_utc: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    metadata: dict[str, Any] = Field(default_factory=dict)
