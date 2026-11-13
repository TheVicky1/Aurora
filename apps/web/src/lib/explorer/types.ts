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
  footprintShape: LandingFootprintShape;
  footprintRadiusM: number;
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
  rawScore: number;
  weightedContribution: number;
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
