"""Mission profile, constraints, and scoring weight configurations for Project Aurora Gate G6."""

from __future__ import annotations

import hashlib
import json
import math

from pydantic import Field, model_validator

from simulator.assessment.contracts import (
    ConstraintSeverity,
    ScoringCriterionId,
    StrictAssessmentModel,
)


class ScoringWeights(StrictAssessmentModel):
    """Normalized criteria weights for suitability scoring. Sum of weights must equal 1.0."""

    slope_weight: float = Field(default=0.25, ge=0.0, le=1.0)
    roughness_weight: float = Field(default=0.20, ge=0.0, le=1.0)
    illumination_weight: float = Field(default=0.25, ge=0.0, le=1.0)
    shadow_duration_weight: float = Field(default=0.15, ge=0.0, le=1.0)
    data_confidence_weight: float = Field(default=0.15, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_weights_sum(self) -> ScoringWeights:
        """Enforce strict unit-sum constraint: sum(weights) == 1.0 within numerical epsilon."""
        total = (
            self.slope_weight
            + self.roughness_weight
            + self.illumination_weight
            + self.shadow_duration_weight
            + self.data_confidence_weight
        )
        if not math.isclose(total, 1.0, rel_tol=1e-5, abs_tol=1e-5):
            raise ValueError(
                f"Scoring criteria weights must sum to exactly 1.0 (found {total:.6f})."
            )
        return self

    def get_weight(self, criterion: ScoringCriterionId) -> float:
        """Retrieve weight assigned to a specific criterion."""
        mapping = {
            ScoringCriterionId.SLOPE: self.slope_weight,
            ScoringCriterionId.ROUGHNESS: self.roughness_weight,
            ScoringCriterionId.ILLUMINATION: self.illumination_weight,
            ScoringCriterionId.SHADOW_DURATION: self.shadow_duration_weight,
            ScoringCriterionId.DATA_CONFIDENCE: self.data_confidence_weight,
        }
        return mapping[criterion]


class MissionConstraint(StrictAssessmentModel):
    """Quantitative threshold requirement applied to candidate site characteristics."""

    constraint_id: str
    name: str
    criterion: ScoringCriterionId
    severity: ConstraintSeverity = ConstraintSeverity.MANDATORY
    threshold_value: float
    is_upper_bound: bool = True  # True: value <= threshold; False: value >= threshold
    units: str
    description: str = ""


class MissionProfile(StrictAssessmentModel):
    """Structured mission requirements profile against which lunar candidate sites are evaluated."""

    profile_id: str
    name: str
    description: str = ""
    version: int = Field(default=1, ge=1)
    is_immutable: bool = True

    # Standard primary constraints
    max_slope_deg: float = Field(default=10.0, gt=0.0, le=90.0)
    max_roughness_m: float = Field(default=1.0, gt=0.0)
    min_illumination_fraction: float = Field(default=0.60, ge=0.0, le=1.0)
    max_continuous_darkness_seconds: float = Field(default=86_400.0, ge=0.0)

    # Mandatory data quality coverage safeguards
    min_terrain_coverage_fraction: float = Field(default=0.85, ge=0.0, le=1.0)
    min_illumination_coverage_fraction: float = Field(default=0.85, ge=0.0, le=1.0)
    max_vertical_uncertainty_m: float | None = Field(
        default=None,
        gt=0.0,
        description="Vertical uncertainty threshold used for continuous data confidence penalties.",
    )

    # Scoring configuration
    weights: ScoringWeights = Field(default_factory=ScoringWeights)
    custom_constraints: tuple[MissionConstraint, ...] = Field(default_factory=tuple)

    @property
    def fingerprint(self) -> str:
        """Deterministic SHA-256 fingerprint of effective mission parameters."""
        payload = {
            "profile_id": self.profile_id,
            "version": self.version,
            "max_slope_deg": self.max_slope_deg,
            "max_roughness_m": self.max_roughness_m,
            "min_illumination_fraction": self.min_illumination_fraction,
            "max_continuous_darkness_seconds": self.max_continuous_darkness_seconds,
            "min_terrain_coverage_fraction": self.min_terrain_coverage_fraction,
            "min_illumination_coverage_fraction": self.min_illumination_coverage_fraction,
            "max_vertical_uncertainty_m": self.max_vertical_uncertainty_m,
            "slope_weight": self.weights.slope_weight,
            "roughness_weight": self.weights.roughness_weight,
            "illumination_weight": self.weights.illumination_weight,
            "shadow_duration_weight": self.weights.shadow_duration_weight,
            "data_confidence_weight": self.weights.data_confidence_weight,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]

    def build_effective_constraints(self) -> tuple[MissionConstraint, ...]:
        """Consolidate standard threshold parameters and custom constraints into a unified tuple."""
        base_constraints = (
            MissionConstraint(
                constraint_id="C_MAX_SLOPE",
                name="Maximum Footprint Slope",
                criterion=ScoringCriterionId.SLOPE,
                severity=ConstraintSeverity.MANDATORY,
                threshold_value=self.max_slope_deg,
                is_upper_bound=True,
                units="deg",
                description=f"Maximum slope must not exceed {self.max_slope_deg} deg.",
            ),
            MissionConstraint(
                constraint_id="C_MAX_ROUGHNESS",
                name="Maximum Footprint Roughness",
                criterion=ScoringCriterionId.ROUGHNESS,
                severity=ConstraintSeverity.PREFERENCE_WARNING,
                threshold_value=self.max_roughness_m,
                is_upper_bound=True,
                units="m",
                description=f"Mean roughness should not exceed {self.max_roughness_m} m.",
            ),
            MissionConstraint(
                constraint_id="C_MIN_ILLUMINATION",
                name="Minimum Illumination Availability",
                criterion=ScoringCriterionId.ILLUMINATION,
                severity=ConstraintSeverity.MANDATORY,
                threshold_value=self.min_illumination_fraction,
                is_upper_bound=False,
                units="fraction",
                description=(
                    f"Direct illumination fraction must be at least "
                    f"{self.min_illumination_fraction * 100:.1f}%."
                ),
            ),
            MissionConstraint(
                constraint_id="C_MAX_DARKNESS",
                name="Maximum Continuous Darkness",
                criterion=ScoringCriterionId.SHADOW_DURATION,
                severity=ConstraintSeverity.MANDATORY,
                threshold_value=self.max_continuous_darkness_seconds,
                is_upper_bound=True,
                units="seconds",
                description=(
                    f"Continuous darkness must not exceed "
                    f"{self.max_continuous_darkness_seconds:.0f}s."
                ),
            ),
            MissionConstraint(
                constraint_id="C_MIN_TERRAIN_COVERAGE",
                name="Minimum Valid Terrain Coverage",
                criterion=ScoringCriterionId.DATA_CONFIDENCE,
                severity=ConstraintSeverity.MANDATORY,
                threshold_value=self.min_terrain_coverage_fraction,
                is_upper_bound=False,
                units="fraction",
                description=(
                    f"Valid terrain data coverage must be >= "
                    f"{self.min_terrain_coverage_fraction * 100:.1f}%."
                ),
            ),
            MissionConstraint(
                constraint_id="C_MIN_ILLUM_COVERAGE",
                name="Minimum Temporal Simulation Coverage",
                criterion=ScoringCriterionId.DATA_CONFIDENCE,
                severity=ConstraintSeverity.MANDATORY,
                threshold_value=self.min_illumination_coverage_fraction,
                is_upper_bound=False,
                units="fraction",
                description=(
                    f"Temporal simulation coverage must be >= "
                    f"{self.min_illumination_coverage_fraction * 100:.1f}%."
                ),
            ),
        )
        return base_constraints + self.custom_constraints
