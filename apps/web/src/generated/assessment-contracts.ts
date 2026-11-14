/* Generated from assessment-v1.schema.json. Do not edit. */

export type CandidateId = string;
export type CandidateName = string;
export type ConditionsAndCaveats = string[];
export type ConstraintId = string;
export type Margin = number | null;
export type Name = string;
export type ObservedValue = number | null;
export type Rationale = string;
/**
 * Severity level of a mission constraint.
 */
export type ConstraintSeverity = "MANDATORY" | "PREFERENCE_WARNING";
/**
 * Evaluation status of an individual mission constraint.
 */
export type ConstraintEvaluationStatus = "PASSED" | "FAILED" | "UNKNOWN";
export type ThresholdValue = number;
export type Units = string;
export type ConstraintEvaluations = ConstraintEvaluationResult[];
/**
 * Supported scientific scoring criteria identifiers.
 */
export type ScoringCriterionId = "SLOPE" | "ROUGHNESS" | "ILLUMINATION" | "SHADOW_DURATION" | "DATA_CONFIDENCE";
export type Name1 = string;
export type NormalizedScore = number;
export type Rationale1 = string;
export type RawValue = number | null;
export type Weight = number;
export type WeightedContribution = number;
export type CriterionScores = CriterionScore[];
export type ExplanationSummary = string;
export type FailedConstraints = string[];
export type HardConstraintsPassed = boolean;
export type FractionMeetingIllumThreshold = number;
export type IntermittentCellFraction = number;
export type IsSpatialFootprintResolved = boolean;
export type MaxContinuousDarknessSeconds = number;
export type MeanIlluminationFraction = number;
export type MinIlluminationFraction = number;
export type PersistentShadowCellFraction = number;
export type PsrCandidatePresent = boolean;
export type PsrClassification = string;
export type SpatialCorrespondenceNotes = string[];
export type SpatialFootprintCoverageFraction = number;
export type TemporalCoverageFraction = number;
export type TotalTemporalSamples = number;
export type ValidTemporalSamples = number;
export type IsEvaluable = boolean;
/**
 * Approved scientific assessment outcome representing the decision state.
 */
export type AssessmentOutcome =
  "SUITABLE" | "CONDITIONALLY_SUITABLE" | "UNSUITABLE" | "INSUFFICIENT_DATA" | "NOT_EVALUATED";
export type ProfileId = string;
export type ProfileName = string;
export type AssessmentEngineVersion = string;
export type CalculationMethod = string;
/**
 * Deterministic SHA-256 scientific fingerprint.
 */
export type CandidateFingerprint = string;
export type CandidateId1 = string;
export type CandidateRecordVersion = number;
export type CandidateScientificVersion = number;
export type CandidateVersion = number;
export type EvaluationTimestampUtc = string;
/**
 * Deterministic SHA-256 fingerprint of mission parameters.
 */
export type MissionProfileFingerprint = string;
export type MissionProfileId = string;
export type MissionProfileVersion = number;
export type ScoringModelVersion = string;
export type SimulationReferenceId = string | null;
export type TerrainCrs = string;
export type TerrainDatasetId = string;
export type SpatialCoverageFraction = number;
export type SuitabilityScore = number | null;
export type TemporalCoverageFraction1 = number;
export type FractionBelowSlopeThreshold = number;
/**
 * Median-referenced Mean Absolute Deviation (MAD): mean(|Z - Z_median|)
 */
export type MadRoughnessM = number;
export type MaxRoughnessM = number;
export type MaxSlopeDeg = number;
/**
 * Median-referenced RMS elevation dispersion: sqrt(mean((Z - Z_median)^2))
 */
export type MeanRoughnessM = number;
export type MeanSlopeDeg = number;
export type MissingTerrainCells = number;
export type P50SlopeDeg = number;
export type P95SlopeDeg = number;
export type TerrainCoverageFraction = number;
export type TotalFootprintCells = number;
export type ValidTerrainCells = number;
export type VerticalUncertaintyM = number | null;
/**
 * Uncertainty representation state for an assessment.
 */
export type AssessmentUncertaintyState = "UNMODELLED" | "PARAMETRIC_TOLERANCE" | "MEASURED_PROPAGATION";
export type CandidateId2 = string;
export type CoordinateFrame = string;
export type CreatedAtUtc = string;
export type Description = string;
export type CenterLatitudeDeg = number;
export type CenterLongitudeDeg = number;
export type Crs = string;
export type FootprintId = string;
export type LengthM = number | null;
export type OrientationAzimuthDeg = number;
export type RadiusM = number | null;
export type ResolutionM = number;
/**
 * Geometric shape of a candidate landing footprint.
 */
export type FootprintShape = "CIRCULAR" | "RECTANGULAR";
export type WidthM = number | null;
export type IsArchived = boolean;
export type LatitudeDeg = number;
export type LongitudeDeg = number;
export type Name2 = string;
/**
 * Record revision incremented on every metadata or scientific update.
 */
export type RecordVersion = number;
/**
 * Deterministic hash of physical coordinates, footprint, and datasets.
 */
export type ScientificFingerprint = string;
/**
 * Version incremented only when assessment-relevant inputs change.
 */
export type ScientificVersion = number;
export type SimulationReference = string | null;
export type TerrainDatasetId1 = string;
export type UpdatedAtUtc = string;
/**
 * Alias for scientific_version for backward compatibility.
 */
export type Version = number;
export type RealDataExecution = boolean;
export type Service = string;
/**
 * Scope of the evidence behind a returned assessment.
 */
export type G6ScientificValidity = "SYNTHETIC_VERIFICATION_ONLY";
export type SupportedCandidateIds = string[];
export type SupportedRequirements = string[];
export type UnsupportedRequirements = string[];
export type Version1 = string;
export type Warnings = string[];
export type CandidateId3 = string;
export type MaxContinuousDarknessSeconds1 = number;
export type MaxRoughnessM1 = number;
export type MaxSlopeDeg1 = number;
export type MinIlluminationCoverageFraction = number;
export type MinIlluminationFraction1 = number;
export type MinTerrainCoverageFraction = number;
export type CandidateId4 = string;
/**
 * Canonical source mode for the initial G6 HTTP response.
 */
export type G6DataSourceMode = "SERVER_OWNED_SYNTHETIC_FIXTURE";
/**
 * Execution state exposed by the initial G6 HTTP contract.
 */
export type G6ExecutionStatus = "COMPUTED_SYNTHETIC_VERIFICATION";
export type Warnings1 = string[];
export type ConstraintId1 = string;
export type Description1 = string;
export type IsUpperBound = boolean;
export type Name3 = string;
/**
 * Severity level of a mission constraint.
 */
export type ConstraintSeverity1 = "MANDATORY" | "PREFERENCE_WARNING";
export type ThresholdValue1 = number;
export type Units1 = string;
export type CustomConstraints = MissionConstraint[];
export type Description2 = string;
export type IsImmutable = boolean;
export type MaxContinuousDarknessSeconds2 = number;
export type MaxRoughnessM2 = number;
export type MaxSlopeDeg2 = number;
/**
 * Vertical uncertainty threshold used for continuous data confidence penalties.
 */
export type MaxVerticalUncertaintyM = number | null;
export type MinIlluminationCoverageFraction1 = number;
export type MinIlluminationFraction2 = number;
export type MinTerrainCoverageFraction1 = number;
export type Name4 = string;
export type ProfileId1 = string;
export type Version2 = number;
export type DataConfidenceWeight = number;
export type IlluminationWeight = number;
export type RoughnessWeight = number;
export type ShadowDurationWeight = number;
export type SlopeWeight = number;

/**
 * Canonical G6 assessment models and synthetic verification HTTP payloads.
 */
export interface AssessmentContractCatalog {
  candidate_assessment: CandidateAssessmentResult;
  candidate_site: CandidateSite;
  g6_capabilities: G6CapabilitiesResponse;
  g6_request: G6CandidateAssessmentRequest;
  g6_response: G6CandidateAssessmentResponse;
  mission_profile: MissionProfile;
}
/**
 * Consolidated quantitative mission suitability assessment for one candidate site.
 */
export interface CandidateAssessmentResult {
  candidate_id: CandidateId;
  candidate_name: CandidateName;
  conditions_and_caveats?: ConditionsAndCaveats;
  constraint_evaluations?: ConstraintEvaluations;
  criterion_scores?: CriterionScores;
  explanation_summary: ExplanationSummary;
  failed_constraints?: FailedConstraints;
  hard_constraints_passed: HardConstraintsPassed;
  illumination_statistics?: FootprintIlluminationStatistics | null;
  is_evaluable: IsEvaluable;
  outcome: AssessmentOutcome;
  profile_id: ProfileId;
  profile_name: ProfileName;
  provenance: AssessmentProvenance;
  spatial_coverage_fraction: SpatialCoverageFraction;
  suitability_score?: SuitabilityScore;
  temporal_coverage_fraction: TemporalCoverageFraction1;
  terrain_statistics?: FootprintTerrainStatistics | null;
  uncertainty_state?: AssessmentUncertaintyState;
}
/**
 * Evaluation result for one mission requirement against observed evidence.
 */
export interface ConstraintEvaluationResult {
  constraint_id: ConstraintId;
  margin?: Margin;
  name: Name;
  observed_value?: ObservedValue;
  rationale: Rationale;
  severity: ConstraintSeverity;
  status: ConstraintEvaluationStatus;
  threshold_value: ThresholdValue;
  units: Units;
}
/**
 * Normalized score and weight contribution for an individual assessment criterion.
 */
export interface CriterionScore {
  criterion_id: ScoringCriterionId;
  name: Name1;
  normalized_score: NormalizedScore;
  rationale: Rationale1;
  raw_value?: RawValue;
  weight: Weight;
  weighted_contribution: WeightedContribution;
}
/**
 * Quantitative illumination statistics aggregated across an entire landing footprint.
 */
export interface FootprintIlluminationStatistics {
  fraction_meeting_illum_threshold: FractionMeetingIllumThreshold;
  intermittent_cell_fraction: IntermittentCellFraction;
  is_spatial_footprint_resolved?: IsSpatialFootprintResolved;
  max_continuous_darkness_seconds: MaxContinuousDarknessSeconds;
  mean_illumination_fraction: MeanIlluminationFraction;
  min_illumination_fraction: MinIlluminationFraction;
  persistent_shadow_cell_fraction: PersistentShadowCellFraction;
  psr_candidate_present?: PsrCandidatePresent;
  psr_classification?: PsrClassification;
  spatial_correspondence_notes?: SpatialCorrespondenceNotes;
  spatial_footprint_coverage_fraction?: SpatialFootprintCoverageFraction;
  temporal_coverage_fraction: TemporalCoverageFraction;
  total_temporal_samples: TotalTemporalSamples;
  valid_temporal_samples: ValidTemporalSamples;
}
/**
 * Traceable scientific provenance for all G6 landing-site assessments.
 */
export interface AssessmentProvenance {
  assessment_engine_version?: AssessmentEngineVersion;
  calculation_method?: CalculationMethod;
  candidate_fingerprint?: CandidateFingerprint;
  candidate_id: CandidateId1;
  candidate_record_version?: CandidateRecordVersion;
  candidate_scientific_version?: CandidateScientificVersion;
  candidate_version: CandidateVersion;
  evaluation_timestamp_utc: EvaluationTimestampUtc;
  metadata?: Metadata;
  mission_profile_fingerprint?: MissionProfileFingerprint;
  mission_profile_id: MissionProfileId;
  mission_profile_version: MissionProfileVersion;
  scoring_model_version?: ScoringModelVersion;
  simulation_reference_id?: SimulationReferenceId;
  terrain_crs: TerrainCrs;
  terrain_dataset_id: TerrainDatasetId;
}
export interface Metadata {
  [k: string]: string | undefined;
}
/**
 * Quantitative terrain statistics aggregated across an entire landing footprint.
 */
export interface FootprintTerrainStatistics {
  fraction_below_slope_threshold: FractionBelowSlopeThreshold;
  mad_roughness_m?: MadRoughnessM;
  max_roughness_m: MaxRoughnessM;
  max_slope_deg: MaxSlopeDeg;
  mean_roughness_m: MeanRoughnessM;
  mean_slope_deg: MeanSlopeDeg;
  missing_terrain_cells: MissingTerrainCells;
  p50_slope_deg: P50SlopeDeg;
  p95_slope_deg: P95SlopeDeg;
  terrain_coverage_fraction: TerrainCoverageFraction;
  total_footprint_cells: TotalFootprintCells;
  valid_terrain_cells: ValidTerrainCells;
  vertical_uncertainty_m?: VerticalUncertaintyM;
}
/**
 * A designated lunar surface location under evaluation for mission suitability.
 */
export interface CandidateSite {
  candidate_id: CandidateId2;
  coordinate_frame?: CoordinateFrame;
  created_at_utc?: CreatedAtUtc;
  description?: Description;
  footprint: LandingFootprint;
  is_archived?: IsArchived;
  latitude_deg: LatitudeDeg;
  longitude_deg: LongitudeDeg;
  metadata?: Metadata1;
  name: Name2;
  record_version?: RecordVersion;
  scientific_fingerprint?: ScientificFingerprint;
  scientific_version?: ScientificVersion;
  simulation_reference?: SimulationReference;
  terrain_dataset_id: TerrainDatasetId1;
  updated_at_utc?: UpdatedAtUtc;
  version?: Version;
}
/**
 * Spatial landing footprint encompassing the candidate landing area.
 */
export interface LandingFootprint {
  center_latitude_deg: CenterLatitudeDeg;
  center_longitude_deg: CenterLongitudeDeg;
  crs?: Crs;
  footprint_id: FootprintId;
  length_m?: LengthM;
  orientation_azimuth_deg?: OrientationAzimuthDeg;
  radius_m?: RadiusM;
  resolution_m?: ResolutionM;
  shape?: FootprintShape;
  width_m?: WidthM;
}
export interface Metadata1 {
  [k: string]: unknown | undefined;
}
/**
 * Typed capability declaration for clients deciding which controls to enable.
 */
export interface G6CapabilitiesResponse {
  real_data_execution: RealDataExecution;
  service: Service;
  status: G6ScientificValidity;
  supported_candidate_ids: SupportedCandidateIds;
  supported_requirements: SupportedRequirements;
  unsupported_requirements: UnsupportedRequirements;
  version: Version1;
  warnings: Warnings;
}
/**
 * Server-owned candidate selection plus supported mission requirements.
 */
export interface G6CandidateAssessmentRequest {
  candidate_id: CandidateId3;
  requirements?: CandidateAssessmentRequirements;
}
/**
 * The currently supported, dimensioned G6 mission thresholds.
 *
 * Earth visibility, observer height, footprint geometry changes, and time windows are
 * deliberately absent.  The initial synthetic evidence set does not establish those
 * quantities, so accepting them would falsely imply they influenced the result.
 */
export interface CandidateAssessmentRequirements {
  max_continuous_darkness_seconds?: MaxContinuousDarknessSeconds1;
  max_roughness_m?: MaxRoughnessM1;
  max_slope_deg?: MaxSlopeDeg1;
  min_illumination_coverage_fraction?: MinIlluminationCoverageFraction;
  min_illumination_fraction?: MinIlluminationFraction1;
  min_terrain_coverage_fraction?: MinTerrainCoverageFraction;
}
/**
 * Typed response that carries evidence scope alongside the G6 result.
 */
export interface G6CandidateAssessmentResponse {
  assessment: CandidateAssessmentResult;
  candidate_id: CandidateId4;
  data_source_mode: G6DataSourceMode;
  execution_status: G6ExecutionStatus;
  scientific_validity: G6ScientificValidity;
  warnings: Warnings1;
}
/**
 * Structured mission requirements profile against which lunar candidate sites are evaluated.
 */
export interface MissionProfile {
  custom_constraints?: CustomConstraints;
  description?: Description2;
  is_immutable?: IsImmutable;
  max_continuous_darkness_seconds?: MaxContinuousDarknessSeconds2;
  max_roughness_m?: MaxRoughnessM2;
  max_slope_deg?: MaxSlopeDeg2;
  max_vertical_uncertainty_m?: MaxVerticalUncertaintyM;
  min_illumination_coverage_fraction?: MinIlluminationCoverageFraction1;
  min_illumination_fraction?: MinIlluminationFraction2;
  min_terrain_coverage_fraction?: MinTerrainCoverageFraction1;
  name: Name4;
  profile_id: ProfileId1;
  version?: Version2;
  weights?: ScoringWeights;
}
/**
 * Quantitative threshold requirement applied to candidate site characteristics.
 */
export interface MissionConstraint {
  constraint_id: ConstraintId1;
  criterion: ScoringCriterionId;
  description?: Description1;
  is_upper_bound?: IsUpperBound;
  name: Name3;
  severity?: ConstraintSeverity1;
  threshold_value: ThresholdValue1;
  units: Units1;
}
/**
 * Normalized criteria weights for suitability scoring. Sum of weights must equal 1.0.
 */
export interface ScoringWeights {
  data_confidence_weight?: DataConfidenceWeight;
  illumination_weight?: IlluminationWeight;
  roughness_weight?: RoughnessWeight;
  shadow_duration_weight?: ShadowDurationWeight;
  slope_weight?: SlopeWeight;
}
