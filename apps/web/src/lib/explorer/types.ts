/**
 * Domain types and contracts for Project Aurora Gate G8: Integrated Lunar Mission Explorer.
 *
 * Unifies scientific data models from Gates G3 through G7 into a cohesive,
 * interactive, and type-safe frontend state hierarchy.
 */

export type ExplorerMode = "explore" | "guided";

export type ExplorerViewMode = "3d_globe" | "3d_terrain" | "2d_map";

export type ScientificLayerId =
  | "elevation"
  | "slope"
  | "roughness"
  | "illumination"
  | "shadows"
  | "psr"
  | "traversability"
  | "obstacles"
  | "routes";

export type MissionType =
  | "crewed_outpost"
  | "robotic_volatiles"
  | "permanent_base"
  | "science_scout";

export type LandingFootprintShape = "circular" | "rectangular";

export type CandidateAssessmentOutcome =
  | "SUITABLE"
  | "CONDITIONALLY_SUITABLE"
  | "UNSUITABLE"
  | "INSUFFICIENT_DATA"
  | "NOT_EVALUATED";

export type RouteFeasibilityStatus =
  | "FEASIBLE"
  | "MARGINAL"
  | "INFEASIBLE_OBSTACLE"
  | "INFEASIBLE_ENERGY"
  | "INFEASIBLE_TIMEOUT"
  | "INFEASIBLE_UNKNOWN_TERRAIN"
  | "INFEASIBLE_NO_PATH";

export interface LunarRegion {
  id: string;
  name: string;
  category: "polar_ridge" | "crater_floor" | "highland_plateau" | "equatorial_mare";
  centerLatDeg: number;
  centerLonDeg: number;
  polarStereoXM: number;
  polarStereoYM: number;
  elevationDatumM: number;
  meanSlopeDeg: number;
  peakSunFraction: number;
  description: string;
  features: string[];
  recommendedLandingSites: string[];
}

export interface MissionConstraints {
  maxSlopeDeg: number;
  maxRoughnessM: number;
  minIlluminationFraction: number;
  maxContinuousDarknessHours: number;
  minTerrainCoverageFraction: number;
  minIlluminationCoverageFraction: number;
}

export interface TerrainStatistics {
  meanSlopeDeg: number;
  maxSlopeDeg: number;
  rmsRoughnessM: number;
  elevationMinM: number;
  elevationMaxM: number;
  elevationMeanM: number;
  spatialCoverageFraction: number;
}

export interface IlluminationStatistics {
  sunVisibilityFraction: number;
  minSunFraction: number;
  maxSunFraction: number;
  maxContinuousDarknessHours: number;
  persistentShadowFraction: number;
  intermittentShadowFraction: number;
  temporalCoverageFraction: number;
}

export interface ConstraintResult {
  constraintId: string;
  name: string;
  thresholdValue: number;
  observedValue: number;
  unit: string;
  status: "PASSED" | "FAILED" | "UNKNOWN";
  isMandatory: boolean;
  message: string;
}

export interface CriterionBreakdown {
  criterionId: string;
  name: string;
  weight: number;
  rawScore: number; // Percent on the 0–100 scale.
  weightedContribution: number; // Points on the 0–100 composite scale.
  rationale: string;
}

export interface AssessmentProvenance {
  candidateId: string;
  candidateFingerprint: string;
  scientificVersion: number;
  recordVersion: number;
  terrainDatasetId: string;
  terrainCrs: string;
  simulationId: string;
  algorithmVersion: string;
  evaluationTimestampUtc: string;
  sha256Digest: string;
}

export interface LandingCandidate {
  id: string;
  name: string;
  regionId: string;
  latitudeDeg: number;
  longitudeDeg: number;
  polarStereoXM: number;
  polarStereoYM: number;
  outcome: CandidateAssessmentOutcome;
  suitabilityScore: number | null; // Strictly null if hard constraints fail!
  hardConstraintsPassed: boolean;
  isEvaluable: boolean;
  conditionsAndCaveats: string[];
  failedConstraints: string[];
  constraintResults: ConstraintResult[];
  criterionScores: CriterionBreakdown[];
  terrainStats: TerrainStatistics;
  illuminationStats: IlluminationStatistics;
  explanationSummary: string;
  provenance: AssessmentProvenance;
  assessmentSource?: "BENCHMARK_PRESET" | "CLIENT_PREVIEW_RESCORING" | "AUTHORITATIVE_G6_SIMULATOR";
}

export interface RoverProfileConfig {
  id: string;
  name: string;
  category: "STANDARD" | "HEAVY" | "SCOUT";
  massKg: number;
  maxInclineDeg: number;
  cautionInclineDeg: number;
  maxRoughnessM: number;
  clearanceM: number;
  nominalSpeedMps: number;
  minSpeedMps: number;
  basePowerW: number;
  driveEfficiency: number;
  rollingResistanceCoeff: number;
  batteryCapacityWh: number;
  minSafeBatterySoc: number;
  solarPanelAreaM2: number;
  solarPanelEfficiency: number;
}

export interface RouteWaypoint {
  waypointId: string;
  label: string;
  row: number;
  col: number;
  xM: number;
  yM: number;
  elevationM: number;
  dwellTimeSec: number;
  scientificValue: number;
  isMandatory: boolean;
}

export interface RouteSegmentData {
  segmentIndex: number;
  startCoords: [number, number];
  endCoords: [number, number];
  lengthM: number;
  cumulativeDistanceM: number;
  elevationChangeM: number; // Signed: +climb, -descent
  avgSlopeDeg: number;
  estimatedDurationSec: number;
  estimatedEnergyWh: number;
  solarGenerationWh: number;
  netEnergyWh: number;
}

export interface TraverseRouteData {
  candidateId?: string;
  provenance?: { candidateId: string };
  routeId: string;
  name: string;
  algorithm: string;
  waypoints: RouteWaypoint[];
  pathCoords: Array<[number, number]>;
  totalDistanceM: number;
  totalDurationSec: number;
  totalEnergyConsumedWh: number;
  totalSolarGeneratedWh: number;
  netEnergyWh: number;
  maxSlopeDeg: number;
  avgSlopeDeg: number;
  feasibilityStatus: RouteFeasibilityStatus;
  geometricFeasible: boolean;
  energyFeasible: boolean;
  minSocReached: number;
  feasibilityReasons: string[];
  segments: RouteSegmentData[];
}

export interface MissionScheduleData {
  missionId: string;
  roverProfileId: string;
  legs: Array<{
    legId: string;
    fromWaypoint: string;
    toWaypoint: string;
    distanceM: number;
    travelDurationSec: number;
    dwellDurationSec: number;
    energyConsumedWh: number;
    solarGeneratedWh: number;
    feasibilityStatus: RouteFeasibilityStatus;
  }>;
  totalDistanceM: number;
  totalMissionDurationSec: number;
  totalEnergyWh: number;
  initialSoc: number;
  finalSoc: number;
  minSocEncountered: number;
  scheduleFeasible: boolean;
  geometricFeasible: boolean;
  energyFeasible: boolean;
}

export interface LayerMetadata {
  id: ScientificLayerId;
  name: string;
  gateSource: "G3" | "G4" | "G5" | "G6" | "G7";
  unit: string;
  description: string;
  legendMin: number | string;
  legendMax: number | string;
  legendColors: string[];
}

export interface ExplorerState {
  mode: ExplorerMode;
  viewMode: ExplorerViewMode;
  selectedRegionId: string;
  missionType: MissionType;
  constraints: MissionConstraints;
  roverProfile: RoverProfileConfig;
  activeLayers: Record<ScientificLayerId, boolean>;
  selectedCandidateId: string | null;
  selectedWaypointId: string | null;
  comparisonCandidateIds: string[];
  activeEpochUtc: string;
  isSimulatingEpoch: boolean;
  searchQuery: string;
  leftPanelOpen: boolean;
  rightInspectorOpen: boolean;
  statusMessage: string;
}

// ---------------------------------------------------------------------------
// M4: Mission Design & Approach Analysis Contracts
// ---------------------------------------------------------------------------
export type VisibilityState = "CLEAR" | "OBSTRUCTED" | "UNKNOWN";

export interface SpacecraftStateVector {
  epochUtc: string;
  epochEt: number;
  positionM: [number, number, number];
  velocityMps: [number, number, number];
  frame: string;
}

export interface SpacecraftTrajectory {
  trajectoryId: string;
  sourceDescription: string;
  frame: string;
  states: SpacecraftStateVector[];
  interpolationMethod: string;
  startEpochUtc: string;
  endEpochUtc: string;
  startEpochEt: number;
  endEpochEt: number;
}

export interface CorridorSegmentAnalysis {
  segmentIndex: number;
  startLatDeg: number;
  startLonDeg: number;
  endLatDeg: number;
  endLonDeg: number;
  distanceAlongPathM: number;
  distanceToTargetM: number;
  altitudeAglM: number;
  meanElevationM: number;
  maxSlopeDeg: number;
  rmsRoughnessM: number;
  validDataFraction: number;
  hasUnknownTerrain: boolean;
  findings: string[];
}

export interface ApproachCorridorResult {
  missionId: string;
  corridorLengthM: number;
  corridorWidthM: number;
  spatialCoverageFraction: number;
  meanSlopeDeg: number | null;
  maxSlopeDeg: number | null;
  maxRoughnessM: number | null;
  unknownTerrainEncountered: boolean;
  segments: CorridorSegmentAnalysis[];
  disclaimer: string;
}

export interface VisibilityInterval {
  status: VisibilityState;
  startEpochUtc: string;
  endEpochUtc: string;
  durationSeconds: number;
  startEpochEt: number;
  endEpochEt: number;
  minElevationDeg: number;
  maxElevationDeg: number;
  reason: string;
}

export interface TargetVisibilityResult {
  missionId: string;
  targetCandidateId: string;
  intervals: VisibilityInterval[];
  totalClearDurationSec: number;
  totalObstructedDurationSec: number;
  totalUnknownDurationSec: number;
  fractionClear: number;
}

export interface CommunicationVisibilityInterval {
  endpointId: string;
  status: VisibilityState;
  startEpochUtc: string;
  endEpochUtc: string;
  durationSeconds: number;
  startEpochEt: number;
  endEpochEt: number;
  minElevationDeg?: number | null;
  maxElevationDeg?: number | null;
  reason: string;
}

export interface CommunicationVisibilityResult {
  missionId: string;
  endpointId: string;
  endpointName: string;
  intervals: CommunicationVisibilityInterval[];
  totalVisibleDurationSec: number;
  totalOccultedDurationSec: number;
  totalUnknownDurationSec?: number;
  visibilityPercentage: number;
  unknownPercentage?: number;
  longestContinuousWindowSec: number;
  ephemerisModelUsed?: string;
  ephemerisAccuracyWarning?: string | null;
  disclaimer: string;
}

export interface ConstraintEvaluationDetail {
  constraintId: string;
  constraintType: string;
  status: "SATISFIED" | "NOT_SATISFIED" | "UNKNOWN" | "NOT_EVALUATED";
  observedValue: number;
  thresholdValue: number;
  unit: string;
  isMandatory: boolean;
  explanation: string;
}

export interface OperationalWindow {
  windowId: string;
  startEpochUtc: string;
  endEpochUtc: string;
  durationHours: number;
  isFullyCompliant: boolean;
  evaluatedConstraints: ConstraintEvaluationDetail[];
  tradeOffNotes: string;
}

export interface OperationalWindowsResult {
  missionId: string;
  candidateWindows: OperationalWindow[];
  rejectedIntervals: OperationalWindow[];
  totalCompliantDurationHours: number;
  analysisIntervalHours: number;
}

export interface MissionDesignProvenance {
  missionId: string;
  targetCandidateId: string;
  trajectoryId: string;
  terrainDatasetId: string;
  coordinateFrame: string;
  ephemerisModelUsed?: string;
  terrainSourceUsed?: string;
  analysisStartUtc: string;
  analysisEndUtc: string;
  algorithmVersion: string;
  configurationHash: string;
  sha256Digest: string;
  computationTimestampUtc: string;
  uncertaintiesAndLimitations: string[];
}

export interface MissionDesignAnalysisResult {
  missionId: string;
  missionName: string;
  approachCorridor: ApproachCorridorResult;
  targetVisibility: TargetVisibilityResult;
  communication: CommunicationVisibilityResult[];
  operationalWindows: OperationalWindowsResult;
  provenance: MissionDesignProvenance;
}

// ---------------------------------------------------------------------------
// M5: Mission Simulation & Scenario Evaluation Types
// ---------------------------------------------------------------------------
export type ScenarioCategory =
  | "BASELINE"
  | "ALTERNATIVE_LANDING_SITE"
  | "ALTERNATIVE_ROVER"
  | "EXTENDED_DURATION"
  | "CONSTRAINED_MISSION";

export interface SimulationTimelineEvent {
  eventId: string;
  eventType: string;
  name: string;
  startEpochUtc: string;
  endEpochUtc: string;
  elapsedStartSec: number;
  elapsedEndSec: number;
  durationSeconds: number;
  startSoc: number;
  endSoc: number;
  energyConsumedWh: number;
  solarHarvestedWh: number;
  illuminationStatus: string;
  communicationStatus: string;
  status: "COMPLETED" | "MARGINAL" | "BLOCKED" | "FAILED" | "UNKNOWN";
  notes: string;
}

export interface ResourceBudgetSummary {
  initialBatteryWh: number;
  initialSoc: number;
  locomotionEnergyWh: number;
  hotelEnergyWh: number;
  scienceEnergyWh: number;
  totalConsumedWh: number;
  totalSolarGeneratedWh: number;
  netEnergyWh: number;
  finalBatteryWh: number;
  finalSoc: number;
  minSocReached: number;
  minSafeSocThreshold: number;
  isBatteryReserveCompliant: boolean;
  returnContingencyViable: boolean;
  energyDeficitWh: number;
}

export interface SimulationConstraintDetail {
  constraintId: string;
  name: string;
  status: "SATISFIED" | "VIOLATED" | "UNKNOWN" | "NOT_EVALUATED";
  thresholdValue: number;
  observedValue?: number | null;
  unit: string;
  margin?: number | null;
  isMandatory: boolean;
  explanation: string;
}

export interface SimulationProvenance {
  simulationId: string;
  scenarioId: string;
  scenarioFingerprint: string;
  g6CandidateId: string;
  g7RoverProfileId: string;
  terrainDatasetId: string;
  ephemerisModelUsed: string;
  illuminationModelUsed: string;
  computationTimestampUtc: string;
  algorithmVersion: string;
  sha256Digest: string;
  uncertaintiesAndLimitations: string[];
}

export interface MissionSimulationReport {
  simulationId: string;
  scenarioId: string;
  scenarioName: string;
  scenarioCategory: ScenarioCategory;
  timeline: SimulationTimelineEvent[];
  resourceBudget: ResourceBudgetSummary;
  constraints: SimulationConstraintDetail[];
  feasibilityStatus: "FEASIBLE" | "MARGINAL" | "INFEASIBLE" | "UNKNOWN";
  feasibilityReasons: string[];
  uncertaintiesAndLimitations: string[];
  provenance: SimulationProvenance;
}

export interface ScenarioComparisonRow {
  scenarioId: string;
  scenarioName: string;
  category: ScenarioCategory;
  landingSiteName: string;
  roverName: string;
  totalDistanceM: number;
  totalDurationHours: number;
  totalEnergyConsumedWh: number;
  solarEnergyGeneratedWh: number;
  netEnergyWh: number;
  finalSoc: number;
  minSocReached: number;
  satisfiedConstraintsCount: number;
  violatedConstraintsCount: number;
  unknownConditionsCount: number;
  feasibilityStatus: "FEASIBLE" | "MARGINAL" | "INFEASIBLE" | "UNKNOWN";
  keyTradeOffNotes: string;
}

export interface ScenarioComparisonResult {
  baselineScenarioId: string;
  scenarios: ScenarioComparisonRow[];
  comparisonMatrix: Record<string, unknown>;
  disclaimer: string;
}

// ---------------------------------------------------------------------------
// Gate M7: Multi-Candidate Pareto Trade Study Types
// ---------------------------------------------------------------------------
export type StakeholderPosture =
  | "BALANCED_BASELINE"
  | "SAFETY_CONSERVATIVE"
  | "SCIENCE_MAXIMIZED"
  | "MOBILITY_FOCUSED"
  | "CUSTOM";

export interface CandidateTradeEvaluation {
  candidate_id: string;
  candidate_name: string;
  coordinates: {
    latitude_deg: number;
    longitude_deg: number;
    elevation_m?: number | null;
  };
  landing_safety_score: number;
  mobility_efficiency_score: number;
  energy_survival_score: number;
  science_return_score: number;
  pareto_rank: number;
  is_pareto_optimal: boolean;
  composite_utility_score: number;
  dominated_by_candidate_ids: string[];
  dominates_candidate_ids: string[];
  key_advantages: string[];
  key_risks: string[];
}

export interface TradeStudyMatrixRow {
  candidate_id: string;
  candidate_name: string;
  delta_safety_vs_baseline: number;
  delta_mobility_vs_baseline: number;
  delta_survival_vs_baseline: number;
  delta_science_vs_baseline: number;
  composite_utility_delta: number;
  marginal_trade_off_ratio?: number | null;
}

export interface TradeStudyResult {
  trade_study_id: string;
  baseline_candidate_id: string;
  active_posture: StakeholderPosture;
  criterion_weights: Record<string, number>;
  candidates: CandidateTradeEvaluation[];
  pareto_frontier_candidate_ids: string[];
  recommended_candidate_id: string;
  trade_matrix: TradeStudyMatrixRow[];
  posture_sensitivity: Record<string, string>;
  provenance_digest: string;
  redistribution_tier: string;
  public_export_allowed: boolean;
  origin_class: string;
  disclaimer: string;
}
