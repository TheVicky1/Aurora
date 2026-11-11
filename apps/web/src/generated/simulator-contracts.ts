/* Generated from simulator-api-v1.schema.json. Do not edit. */

export type CoordinateValidation = boolean;
export type Reason = string;
export type SpiceEphemeris = boolean;
export type TerrainHorizon = boolean;
export type UtcValidation = boolean;
export type Code = "capability_unavailable";
export type Message = string;
/**
 * Authoritative signed elevation (metres) relative to lunar reference radius R_ref = 1,737,400.0 m in MOON_ME.
 */
export type ElevationDatumM = number | null;
export type Frame = "MOON_ME";
/**
 * Deprecated legacy non-negative height field (>= 0 m). Prefer signed elevation_datum_m; radial observer mast height belongs in configuration.observer_height_m.
 */
export type HeightM = number;
export type LatitudeDeg = number;
export type LongitudeDeg = number;
export type Service = "simulator";
export type Status = "ok";
export type Version = string;
export type EphemerisProvider = "spice";
/**
 * Non-negative radial mast/instrument height in metres along the MOON_ME radial zenith unit vector u_hat_Zenith (distinct from surface normal and gravity vertical).
 */
export type ObserverHeightM = number;
export type StepSeconds = number;
export type TerrainDatasetId = string | null;
/**
 * Authoritative signed elevation (metres) relative to lunar reference radius R_ref = 1,737,400.0 m in MOON_ME.
 */
export type ElevationDatumM1 = number | null;
export type Frame1 = "MOON_ME";
/**
 * Deprecated legacy non-negative height field (>= 0 m). Prefer signed elevation_datum_m; radial observer mast height belongs in configuration.observer_height_m.
 */
export type HeightM1 = number;
export type LatitudeDeg1 = number;
export type LongitudeDeg1 = number;
export type DurationHours = number;
export type MissionKind = "solar_rover" | "short_lander" | "polar_lander" | "science_resource";
/**
 * An offset-aware ISO 8601 instant expressed in UTC (+00:00 or Z).
 */
export type StartTimeUtc = string;
export type Limitation = string;
export type EphemerisProvider1 = "spice";
/**
 * Non-negative radial mast/instrument height in metres along the MOON_ME radial zenith unit vector u_hat_Zenith (distinct from surface normal and gravity vertical).
 */
export type ObserverHeightM1 = number;
export type StepSeconds1 = number;
export type TerrainDatasetId1 = string | null;
/**
 * An offset-aware ISO 8601 instant expressed in UTC (+00:00 or Z).
 */
export type StartTimeUtc1 = string;
export type SimulationId = string;
export type Status1 = "blocked";
export type Warnings = string[];

/**
 * Catalog of canonical request and response contracts. Each top-level field names one HTTP payload model; the catalog itself is not sent over HTTP.
 */
export interface AuroraSimulatorAPIContractCatalog {
  capability_response: CapabilityResponse;
  capability_unavailable_response: CapabilityUnavailableResponse;
  health_response: HealthResponse;
  simulation_request: SimulationRequest;
  simulation_result: SimulationResult;
}
/**
 * Capabilities the deployed simulator can truthfully provide now.
 */
export interface CapabilityResponse {
  coordinate_validation: CoordinateValidation;
  reason: Reason;
  spice_ephemeris: SpiceEphemeris;
  terrain_horizon: TerrainHorizon;
  utc_validation: UtcValidation;
}
/**
 * The HTTP 503 payload envelope used by FastAPI.
 */
export interface CapabilityUnavailableResponse {
  detail: CapabilityUnavailableDetail;
}
/**
 * Fail-closed explanation returned when simulation science is unavailable.
 */
export interface CapabilityUnavailableDetail {
  code: Code;
  message: Message;
  request_coordinate: LunarCoordinate;
}
/**
 * Planetocentric latitude/positive-east longitude in the Moon_ME frame.
 */
export interface LunarCoordinate {
  elevation_datum_m: ElevationDatumM;
  frame: Frame;
  height_m: HeightM;
  latitude_deg: LatitudeDeg;
  longitude_deg: LongitudeDeg;
}
/**
 * The liveness response for the public HTTP boundary.
 */
export interface HealthResponse {
  service: Service;
  status: Status;
  version: Version;
}
export interface SimulationRequest {
  configuration?: SimulationConfiguration;
  coordinate: LunarCoordinate1;
  mission: MissionProfile;
  start_time_utc: StartTimeUtc;
}
export interface SimulationConfiguration {
  ephemeris_provider?: EphemerisProvider;
  observer_height_m?: ObserverHeightM;
  step_seconds?: StepSeconds;
  terrain_dataset_id?: TerrainDatasetId;
}
/**
 * Planetocentric latitude/positive-east longitude in the Moon_ME frame.
 */
export interface LunarCoordinate1 {
  elevation_datum_m?: ElevationDatumM1;
  frame?: Frame1;
  height_m?: HeightM1;
  latitude_deg: LatitudeDeg1;
  longitude_deg: LongitudeDeg1;
}
export interface MissionProfile {
  duration_hours: DurationHours;
  id: MissionKind;
}
export interface SimulationResult {
  limitation: Limitation;
  request: SimulationRequest1;
  simulation_id: SimulationId;
  status: Status1;
  warnings: Warnings;
}
export interface SimulationRequest1 {
  configuration: SimulationConfiguration1;
  coordinate: LunarCoordinate;
  mission: MissionProfile;
  start_time_utc: StartTimeUtc1;
}
export interface SimulationConfiguration1 {
  ephemeris_provider: EphemerisProvider1;
  observer_height_m: ObserverHeightM1;
  step_seconds: StepSeconds1;
  terrain_dataset_id: TerrainDatasetId1;
}
