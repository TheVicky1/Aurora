/* Generated from canonical Python M4 models. Do not edit. */

export type MissionId = string;
export type MissionName = string;
export type TargetCandidateId = string;
export type TargetLatitudeDeg = number;
export type TargetLongitudeDeg = number;
export type TargetElevationM = number;
export type TargetPolarStereoXM = number;
export type TargetPolarStereoYM = number;
export type ReferenceEpochUtc = string;
export type AnalysisStartUtc = string;
export type AnalysisEndUtc = string;
export type AnalysisStepSec = number;
/**
 * Unique identifier for the trajectory product.
 */
export type TrajectoryId = string;
/**
 * Provenance or generator of state data.
 */
export type SourceDescription = string;
/**
 * Canonical frame for all state vectors in trajectory.
 */
export type CoordinateFrame = "MOON_ME" | "MOON_PA" | "J2000";
/**
 * ISO-8601 UTC timestamp of the state vector.
 */
export type EpochUtc = string;
/**
 * Ephemeris time (TDB seconds past J2000).
 */
export type EpochEt = number;
/**
 * 3D position vector [x, y, z] in meters relative to Moon center.
 *
 * @minItems 3
 * @maxItems 3
 */
export type PositionM = [unknown, unknown, unknown];
/**
 * 3D velocity vector [vx, vy, vz] in meters per second.
 *
 * @minItems 3
 * @maxItems 3
 */
export type VelocityMps = [unknown, unknown, unknown];
/**
 * Reference frame of position and velocity coordinates.
 */
export type CoordinateFrame1 = "MOON_ME" | "MOON_PA" | "J2000";
/**
 * Chronologically sorted sequence of spacecraft states.
 */
export type States = SpacecraftStateVector[];
/**
 * Only LINEAR state interpolation is implemented.
 */
export type InterpolationMethod = "LINEAR";
/**
 * Earliest available UTC epoch.
 */
export type StartEpochUtc = string;
/**
 * Latest available UTC epoch.
 */
export type EndEpochUtc = string;
/**
 * Earliest available ET.
 */
export type StartEpochEt = number;
/**
 * Latest available ET.
 */
export type EndEpochEt = number;
export type EndpointId = string;
/**
 * Type of communication link target.
 */
export type CommunicationEndpointType = "EARTH" | "RELAY_SATELLITE" | "GROUND_STATION";
export type Name = string;
/**
 * Fixed Cartesian [X, Y, Z] in declared reference frame.
 */
export type FixedPositionM = [unknown, unknown, unknown] | null;
/**
 * Declared reference frame for fixed_position_m (MOON_ME, MOON_PA, J2000).
 */
export type FixedPositionFrame = CoordinateFrame2 | SurfaceProjectedCrs;
/**
 * Supported 3D celestial and body-fixed reference frames for spacecraft states.
 */
export type CoordinateFrame2 = "MOON_ME" | "MOON_PA" | "J2000";
/**
 * Supported 2D projected surface coordinate reference systems (not 3D frames).
 */
export type SurfaceProjectedCrs = "IAU_LUNAR_SOUTH_POLE_POLAR_STEREOGRAPHIC";
export type CommunicationEndpoints = CommunicationEndpointConfig[];
export type ConstraintId = string;
/**
 * Recognized categories of mission operational constraints.
 */
export type MissionConstraintType =
  | "MIN_ILLUMINATION_DURATION"
  | "MIN_COMMUNICATION_DURATION"
  | "REQUIRE_TARGET_VISIBILITY"
  | "MIN_APPROACH_TERRAIN_COVERAGE"
  | "MAX_APPROACH_SLOPE";
/**
 * Numeric threshold value (e.g. hours, fraction, degrees).
 */
export type ThresholdValue = number;
/**
 * Unit of threshold value (e.g. hours, fraction, deg).
 */
export type Unit = string;
/**
 * Whether failure of this constraint invalidates an operational window.
 */
export type IsMandatory = boolean;
export type Constraints = MissionConstraintConfig[];
export type CorridorWidthM = number;
export type CorridorSamplingStepM = number;
export type MissionId1 = string;
export type MissionName1 = string;
export type MissionId2 = string;
/**
 * Supported time systems for mission epoch specifications.
 */
export type TimeSystem = "UTC" | "ET_TDB";
export type EpochUtc1 = string;
export type EpochEt1 = number;
/**
 * @minItems 3
 * @maxItems 3
 */
export type SpacecraftPositionM = [unknown, unknown, unknown];
/**
 * @minItems 3
 * @maxItems 3
 */
export type SpacecraftVelocityMps = [unknown, unknown, unknown];
export type DistanceToTargetM = number;
export type RangeRateMps = number;
/**
 * @minItems 3
 * @maxItems 3
 */
export type RelativePositionVectorM = [unknown, unknown, unknown];
/**
 * Viewing elevation angle above target site horizon [-90, +90].
 */
export type ElevationAngleDeg = number;
/**
 * Clockwise bearing from true North at target site [0, 360).
 */
export type AzimuthDeg = number;
export type AltitudeAboveReferenceSphereM = number;
export type Samples = RelativeGeometrySample[];
export type MinDistanceM = number;
export type MaxDistanceM = number;
export type ClosestApproachEpochUtc = string;
export type ClosestApproachDistanceM = number;
export type MissionId3 = string;
export type CorridorLengthM = number;
export type CorridorWidthM1 = number;
/**
 * Empirical fraction of corridor area covered by valid terrain data.
 */
export type SpatialCoverageFraction = number;
export type MeanSlopeDeg = number | null;
export type MaxSlopeDeg = number | null;
export type MaxRoughnessM = number | null;
export type UnknownTerrainEncountered = boolean;
export type SegmentIndex = number;
export type StartLatDeg = number;
export type StartLonDeg = number;
export type EndLatDeg = number;
export type EndLonDeg = number;
export type DistanceAlongPathM = number;
export type DistanceToTargetM1 = number;
export type AltitudeAglM = number;
export type MeanElevationM = number | null;
export type MaxSlopeDeg1 = number | null;
export type RmsRoughnessM = number | null;
export type ValidDataFraction = number;
export type HasUnknownTerrain = boolean;
export type Findings = string[];
export type Segments = CorridorSegmentAnalysis[];
export type Disclaimer = string;
export type MissionId4 = string;
export type TargetCandidateId1 = string;
/**
 * Geometric line-of-sight visibility status.
 */
export type VisibilityState = "CLEAR" | "OBSTRUCTED" | "UNKNOWN";
export type StartEpochUtc1 = string;
export type EndEpochUtc1 = string;
export type DurationSeconds = number;
export type StartEpochEt1 = number;
export type EndEpochEt1 = number;
export type MinElevationDeg = number;
export type MaxElevationDeg = number;
export type Reason = string;
export type Intervals = VisibilityInterval[];
export type TotalClearDurationSec = number;
export type TotalObstructedDurationSec = number;
export type TotalUnknownDurationSec = number;
export type FractionClear = number;
export type MissionId5 = string;
export type EndpointId1 = string;
export type EndpointName = string;
export type EndpointId2 = string;
export type StartEpochUtc2 = string;
export type EndEpochUtc2 = string;
export type DurationSeconds1 = number;
export type StartEpochEt2 = number;
export type EndEpochEt2 = number;
export type MinElevationDeg1 = number | null;
export type MaxElevationDeg1 = number | null;
export type Reason1 = string;
export type Intervals1 = CommunicationVisibilityInterval[];
export type TotalVisibleDurationSec = number;
export type TotalOccultedDurationSec = number;
export type TotalUnknownDurationSec1 = number;
export type VisibilityPercentage = number;
export type UnknownPercentage = number;
export type LongestContinuousWindowSec = number;
/**
 * Exact ephemeris source model utilized.
 */
export type EphemerisModelUsed = string;
/**
 * Explicit accuracy caveat when non-SPICE ephemeris is used.
 */
export type EphemerisAccuracyWarning = string | null;
export type Disclaimer1 = string;
export type Communication = CommunicationVisibilityResult[];
export type MissionId6 = string;
export type WindowId = string;
export type StartEpochUtc3 = string;
export type EndEpochUtc3 = string;
export type DurationHours = number;
export type IsFullyCompliant = boolean;
export type ConstraintId1 = string;
/**
 * Evaluation state of a mission constraint.
 */
export type ConstraintStatus = "SATISFIED" | "NOT_SATISFIED" | "UNKNOWN" | "NOT_EVALUATED";
export type ObservedValue = number | null;
export type ThresholdValue1 = number;
export type Unit1 = string;
export type IsMandatory1 = boolean;
export type Explanation = string;
export type EvaluatedConstraints = ConstraintEvaluationDetail[];
export type TradeOffNotes = string;
export type CandidateWindows = OperationalWindow[];
export type RejectedIntervals = OperationalWindow[];
export type TotalCompliantDurationHours = number;
export type AnalysisIntervalHours = number;
export type ObserverLatDeg = number;
export type ObserverLonDeg = number;
export type StartUtc = string;
export type EndUtc = string;
export type StepSeconds = number;
export type TotalDurationSeconds = number;
export type SampleCount = number;
export type ValidSampleCount = number;
export type IlluminatedSampleCount = number;
export type ShadowedSampleCount = number;
export type UnknownSampleCount = number;
export type IlluminationPercentage = number;
export type ShadowPercentage = number;
/**
 * Type of uninterrupted illumination interval.
 */
export type ContinuousIntervalType = "DAYLIGHT" | "DARKNESS";
export type StartUtc1 = string;
export type EndUtc1 = string;
export type DurationSeconds2 = number;
export type SampleCount1 = number;
/**
 * Evaluation confidence type for illumination interval durations.
 */
export type IntervalDurationType = "SAMPLED_ESTIMATE" | "EVENT_REFINED";
export type TransitionPrecisionSeconds = number | null;
export type TransitionsCount = number;
export type CoverageFraction = number;
/**
 * Evaluation confidence type for illumination interval durations.
 */
export type IntervalDurationType1 = "SAMPLED_ESTIMATE" | "EVENT_REFINED";
export type TransitionRefinementApplied = boolean;
export type EpochUtc2 = string;
export type SolarElevationDeg = number;
export type SolarAzimuthDeg = number | null;
export type HorizonElevationDeg = number | null;
export type ElevationMarginDeg = number | null;
/**
 * Direct solar visibility classification at a lunar surface point.
 */
export type SunVisibilityStatus =
  "DIRECTLY_ILLUMINATED" | "TERRAIN_SHADOWED" | "BELOW_GEOMETRIC_HORIZON" | "INVALID_OR_UNKNOWN" | "PARTIAL_COVERAGE";
export type IsIlluminated = boolean;
export type Samples1 = TemporalIlluminationSample[];
export type TerrainDatasetId = string;
export type TerrainCrs = string;
export type CoordinateFrame3 = string;
export type KernelManifestId = string | null;
export type CalculationEpochUtc = string | null;
export type CalculationMethod = string;
export type HorizontalResolutionM = number | null;
export type UncertaintyModel = string;
/**
 * Evaluation state of uncertainty propagation in scientific calculations.
 */
export type UncertaintyEvaluationState = "UNMODELLED" | "PARAMETRIC_TOLERANCE" | "MEASURED_PROPAGATION";
export type DatasetFingerprint = string | null;
export type CreatedAtUtc = string;
export type MissionId7 = string;
export type TargetCandidateId2 = string;
export type TrajectoryId1 = string;
export type TerrainDatasetId1 = string;
export type EphemerisModelUsed1 = string;
export type TerrainSourceUsed = string;
export type IlluminationSourceUsed = string;
export type AnalysisStartUtc1 = string;
export type AnalysisEndUtc1 = string;
export type AlgorithmVersion = string;
export type ConfigurationHash = string;
export type Sha256Digest = string;
export type ComputationTimestampUtc = string;
export type UncertaintiesAndLimitations = string[];

export interface MissionDesignContractCatalog {
  request: MissionConfiguration;
  response: MissionDesignAnalysisResult;
}
/**
 * Complete specification of a lunar mission design analysis scenario.
 */
export interface MissionConfiguration {
  mission_id: MissionId;
  mission_name: MissionName;
  target_candidate_id: TargetCandidateId;
  target_latitude_deg: TargetLatitudeDeg;
  target_longitude_deg: TargetLongitudeDeg;
  target_elevation_m?: TargetElevationM;
  target_polar_stereo_x_m: TargetPolarStereoXM;
  target_polar_stereo_y_m: TargetPolarStereoYM;
  reference_epoch_utc: ReferenceEpochUtc;
  analysis_start_utc: AnalysisStartUtc;
  analysis_end_utc: AnalysisEndUtc;
  analysis_step_sec?: AnalysisStepSec;
  spacecraft_trajectory: SpacecraftTrajectory;
  communication_endpoints?: CommunicationEndpoints;
  constraints?: Constraints;
  corridor_width_m?: CorridorWidthM;
  corridor_sampling_step_m?: CorridorSamplingStepM;
}
/**
 * Validated sequence of spacecraft state vectors defining a reference approach path.
 */
export interface SpacecraftTrajectory {
  trajectory_id: TrajectoryId;
  source_description: SourceDescription;
  frame?: CoordinateFrame;
  states: States;
  interpolation_method?: InterpolationMethod;
  start_epoch_utc: StartEpochUtc;
  end_epoch_utc: EndEpochUtc;
  start_epoch_et: StartEpochEt;
  end_epoch_et: EndEpochEt;
}
/**
 * Instantaneous spacecraft Cartesian position and velocity state vector.
 */
export interface SpacecraftStateVector {
  epoch_utc: EpochUtc;
  epoch_et: EpochEt;
  position_m: PositionM;
  velocity_mps: VelocityMps;
  frame?: CoordinateFrame1;
}
/**
 * Configuration for an Earth, relay satellite, or ground communication target.
 */
export interface CommunicationEndpointConfig {
  endpoint_id: EndpointId;
  endpoint_type: CommunicationEndpointType;
  name: Name;
  fixed_position_m?: FixedPositionM;
  fixed_position_frame?: FixedPositionFrame;
  /**
   * Time-varying trajectory for an orbital relay satellite.
   */
  relay_trajectory?: SpacecraftTrajectory | null;
}
/**
 * Specification of an operational constraint to evaluate.
 */
export interface MissionConstraintConfig {
  constraint_id: ConstraintId;
  constraint_type: MissionConstraintType;
  threshold_value: ThresholdValue;
  unit: Unit;
  is_mandatory?: IsMandatory;
}
/**
 * Unified master result containing all six M4 capability outputs.
 */
export interface MissionDesignAnalysisResult {
  mission_id: MissionId1;
  mission_name: MissionName1;
  geometry: MissionGeometryResult;
  approach_corridor: ApproachCorridorResult;
  target_visibility: TargetVisibilityResult;
  communication: Communication;
  operational_windows: OperationalWindowsResult;
  illumination?: TemporalIlluminationResult | null;
  provenance: MissionDesignProvenance;
}
/**
 * Output of M4.1 Mission Geometry evaluation across analysis interval.
 */
export interface MissionGeometryResult {
  mission_id: MissionId2;
  reference_frame: CoordinateFrame2;
  time_system: TimeSystem;
  samples: Samples;
  min_distance_m: MinDistanceM;
  max_distance_m: MaxDistanceM;
  closest_approach_epoch_utc: ClosestApproachEpochUtc;
  closest_approach_distance_m: ClosestApproachDistanceM;
}
/**
 * Time-stamped relative geometric relationship between spacecraft and target site.
 */
export interface RelativeGeometrySample {
  epoch_utc: EpochUtc1;
  epoch_et: EpochEt1;
  spacecraft_position_m: SpacecraftPositionM;
  spacecraft_velocity_mps: SpacecraftVelocityMps;
  distance_to_target_m: DistanceToTargetM;
  range_rate_mps: RangeRateMps;
  relative_position_vector_m: RelativePositionVectorM;
  elevation_angle_deg: ElevationAngleDeg;
  azimuth_deg: AzimuthDeg;
  altitude_above_reference_sphere_m: AltitudeAboveReferenceSphereM;
}
/**
 * Output of M4.2 Approach Corridor Terrain Analysis.
 */
export interface ApproachCorridorResult {
  mission_id: MissionId3;
  corridor_length_m: CorridorLengthM;
  corridor_width_m: CorridorWidthM1;
  spatial_coverage_fraction: SpatialCoverageFraction;
  mean_slope_deg?: MeanSlopeDeg;
  max_slope_deg?: MaxSlopeDeg;
  max_roughness_m?: MaxRoughnessM;
  unknown_terrain_encountered: UnknownTerrainEncountered;
  segments: Segments;
  disclaimer?: Disclaimer;
}
/**
 * Terrain and spatial evidence for a discrete segment along the approach path.
 */
export interface CorridorSegmentAnalysis {
  segment_index: SegmentIndex;
  start_lat_deg: StartLatDeg;
  start_lon_deg: StartLonDeg;
  end_lat_deg: EndLatDeg;
  end_lon_deg: EndLonDeg;
  distance_along_path_m: DistanceAlongPathM;
  distance_to_target_m: DistanceToTargetM1;
  altitude_agl_m: AltitudeAglM;
  mean_elevation_m?: MeanElevationM;
  max_slope_deg?: MaxSlopeDeg1;
  rms_roughness_m?: RmsRoughnessM;
  valid_data_fraction: ValidDataFraction;
  has_unknown_terrain: HasUnknownTerrain;
  findings: Findings;
}
/**
 * Output of M4.3 Spacecraft-to-Site Geometry & Visibility evaluation.
 */
export interface TargetVisibilityResult {
  mission_id: MissionId4;
  target_candidate_id: TargetCandidateId1;
  intervals: Intervals;
  total_clear_duration_sec: TotalClearDurationSec;
  total_obstructed_duration_sec: TotalObstructedDurationSec;
  total_unknown_duration_sec: TotalUnknownDurationSec;
  fraction_clear: FractionClear;
}
/**
 * Temporal interval of continuous geometric visibility status.
 */
export interface VisibilityInterval {
  status: VisibilityState;
  start_epoch_utc: StartEpochUtc1;
  end_epoch_utc: EndEpochUtc1;
  duration_seconds: DurationSeconds;
  start_epoch_et: StartEpochEt1;
  end_epoch_et: EndEpochEt1;
  min_elevation_deg: MinElevationDeg;
  max_elevation_deg: MaxElevationDeg;
  reason: Reason;
}
/**
 * Output of M4.4 Communication Visibility & Line of Sight analysis.
 */
export interface CommunicationVisibilityResult {
  mission_id: MissionId5;
  endpoint_id: EndpointId1;
  endpoint_name: EndpointName;
  intervals: Intervals1;
  total_visible_duration_sec: TotalVisibleDurationSec;
  total_occulted_duration_sec: TotalOccultedDurationSec;
  total_unknown_duration_sec?: TotalUnknownDurationSec1;
  visibility_percentage: VisibilityPercentage;
  unknown_percentage?: UnknownPercentage;
  longest_continuous_window_sec: LongestContinuousWindowSec;
  ephemeris_model_used?: EphemerisModelUsed;
  ephemeris_accuracy_warning?: EphemerisAccuracyWarning;
  disclaimer?: Disclaimer1;
}
/**
 * Temporal interval of geometric communication visibility to an endpoint.
 */
export interface CommunicationVisibilityInterval {
  endpoint_id: EndpointId2;
  status: VisibilityState;
  start_epoch_utc: StartEpochUtc2;
  end_epoch_utc: EndEpochUtc2;
  duration_seconds: DurationSeconds1;
  start_epoch_et: StartEpochEt2;
  end_epoch_et: EndEpochEt2;
  min_elevation_deg?: MinElevationDeg1;
  max_elevation_deg?: MaxElevationDeg1;
  reason: Reason1;
}
/**
 * Output of M4.5 Operational Windows evaluation.
 */
export interface OperationalWindowsResult {
  mission_id: MissionId6;
  candidate_windows: CandidateWindows;
  rejected_intervals: RejectedIntervals;
  total_compliant_duration_hours: TotalCompliantDurationHours;
  analysis_interval_hours: AnalysisIntervalHours;
}
/**
 * Synthesized candidate time window meeting configured mission requirements.
 */
export interface OperationalWindow {
  window_id: WindowId;
  start_epoch_utc: StartEpochUtc3;
  end_epoch_utc: EndEpochUtc3;
  duration_hours: DurationHours;
  is_fully_compliant: IsFullyCompliant;
  evaluated_constraints: EvaluatedConstraints;
  trade_off_notes: TradeOffNotes;
}
/**
 * Evaluation breakdown for a single constraint within a window.
 */
export interface ConstraintEvaluationDetail {
  constraint_id: ConstraintId1;
  constraint_type: MissionConstraintType;
  status: ConstraintStatus;
  observed_value: ObservedValue;
  threshold_value: ThresholdValue1;
  unit: Unit1;
  is_mandatory: IsMandatory1;
  explanation: Explanation;
}
/**
 * Time-series illumination and darkness duration statistics across a temporal interval.
 */
export interface TemporalIlluminationResult {
  observer_lat_deg: ObserverLatDeg;
  observer_lon_deg: ObserverLonDeg;
  start_utc: StartUtc;
  end_utc: EndUtc;
  step_seconds: StepSeconds;
  total_duration_seconds: TotalDurationSeconds;
  sample_count: SampleCount;
  valid_sample_count: ValidSampleCount;
  illuminated_sample_count: IlluminatedSampleCount;
  shadowed_sample_count: ShadowedSampleCount;
  unknown_sample_count: UnknownSampleCount;
  illumination_percentage: IlluminationPercentage;
  shadow_percentage: ShadowPercentage;
  longest_continuous_daylight?: ContinuousInterval | null;
  longest_continuous_darkness?: ContinuousInterval | null;
  transitions_count: TransitionsCount;
  coverage_fraction: CoverageFraction;
  duration_type?: IntervalDurationType1;
  transition_refinement_applied?: TransitionRefinementApplied;
  samples: Samples1;
  provenance: SimulationProvenance;
}
/**
 * An uninterrupted period of either daylight or darkness.
 */
export interface ContinuousInterval {
  interval_type: ContinuousIntervalType;
  start_utc: StartUtc1;
  end_utc: EndUtc1;
  duration_seconds: DurationSeconds2;
  sample_count: SampleCount1;
  duration_type?: IntervalDurationType;
  transition_precision_seconds?: TransitionPrecisionSeconds;
}
/**
 * One discrete observation in a temporal illumination simulation.
 */
export interface TemporalIlluminationSample {
  epoch_utc: EpochUtc2;
  solar_elevation_deg: SolarElevationDeg;
  solar_azimuth_deg: SolarAzimuthDeg;
  horizon_elevation_deg: HorizonElevationDeg;
  elevation_margin_deg: ElevationMarginDeg;
  status: SunVisibilityStatus;
  is_illuminated: IsIlluminated;
}
/**
 * Traceable scientific provenance for all G5 simulation calculations.
 */
export interface SimulationProvenance {
  terrain_dataset_id: TerrainDatasetId;
  terrain_crs: TerrainCrs;
  coordinate_frame?: CoordinateFrame3;
  kernel_manifest_id?: KernelManifestId;
  calculation_epoch_utc?: CalculationEpochUtc;
  calculation_method: CalculationMethod;
  horizontal_resolution_m?: HorizontalResolutionM;
  uncertainty_model?: UncertaintyModel;
  uncertainty_state?: UncertaintyEvaluationState;
  dataset_fingerprint?: DatasetFingerprint;
  created_at_utc?: CreatedAtUtc;
}
/**
 * Traceable scientific provenance and cryptographic digest for M4 outputs.
 */
export interface MissionDesignProvenance {
  mission_id: MissionId7;
  target_candidate_id: TargetCandidateId2;
  trajectory_id: TrajectoryId1;
  terrain_dataset_id: TerrainDatasetId1;
  coordinate_frame: CoordinateFrame2;
  ephemeris_model_used?: EphemerisModelUsed1;
  terrain_source_used?: TerrainSourceUsed;
  illumination_source_used?: IlluminationSourceUsed;
  analysis_start_utc: AnalysisStartUtc1;
  analysis_end_utc: AnalysisEndUtc1;
  algorithm_version?: AlgorithmVersion;
  configuration_hash: ConfigurationHash;
  sha256_digest: Sha256Digest;
  computation_timestamp_utc: ComputationTimestampUtc;
  uncertainties_and_limitations: UncertaintiesAndLimitations;
}
