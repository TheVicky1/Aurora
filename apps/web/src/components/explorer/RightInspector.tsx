"use client";

import styles from "./workspace.module.css";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useExplorer } from "@/lib/explorer/context";
import { BENCHMARK_MISSION_ANALYSIS, BENCHMARK_MISSION_SIMULATION, TRAVERSE_ROUTES } from "@/lib/explorer/data";
import type {
  CandidateAssessmentOutcome,
  MissionDesignAnalysisResult,
  MissionSimulationReport,
  SimulationConstraintDetail,
  SimulationTimelineEvent
} from "@/lib/explorer/types";

type InspectorTab = "overview" | "approach" | "simulation" | "terrain" | "illumination" | "mobility" | "scoring" | "provenance";

export function RightInspector() {
  const {
    state,
    selectedCandidate,
    selectCandidate,
    toggleRightInspector,
    toggleCompareCandidate,
    toggleLayer
  } = useExplorer();

  const [activeTab, setActiveTab] = useState<InspectorTab>("overview");
  const [copySuccess, setCopySuccess] = useState<boolean>(false);

  // Find associated route starting or ending near this candidate
  const associatedRoute = useMemo(() => {
    if (!selectedCandidate) return TRAVERSE_ROUTES[0];
    return (
      TRAVERSE_ROUTES.find(
        (r) =>
          r.waypoints.length > 0 &&
          Math.abs(r.waypoints[0].xM - selectedCandidate.polarStereoXM) < 5000
      ) ?? TRAVERSE_ROUTES[0]
    );
  }, [selectedCandidate]);

  // M4 Interactive Mission Configuration & API Fetch State
  const [corridorWidthM, setCorridorWidthM] = useState<number>(1000);
  const [maxSlopeDeg, setMaxSlopeDeg] = useState<number>(15);
  const [minElevationDeg, setMinElevationDeg] = useState<number>(15);
  const [minCoveragePct, setMinCoveragePct] = useState<number>(85);
  const [isConfigOpen, setIsConfigOpen] = useState<boolean>(false);

  const [loadingAnalysis, setLoadingAnalysis] = useState<boolean>(false);
  const [apiResult, setApiResult] = useState<MissionDesignAnalysisResult | null>(null);
  const [dataSourceMode, setDataSourceMode] = useState<string>("REFERENCE_BENCHMARK_PRESET");
  const [apiError, setApiError] = useState<string | null>(null);

  const defaultBenchmarkAnalysis = useMemo(() => {
    if (!selectedCandidate) return BENCHMARK_MISSION_ANALYSIS["CANDIDATE_SHACKLETON_PEAK_A"];
    return (
      BENCHMARK_MISSION_ANALYSIS[selectedCandidate.id] ??
      BENCHMARK_MISSION_ANALYSIS["CANDIDATE_SHACKLETON_PEAK_A"]
    );
  }, [selectedCandidate]);

  const executeMissionAnalysis = useCallback(async () => {
    if (!selectedCandidate) return;
    setLoadingAnalysis(true);
    setApiError(null);
    try {
      const payload = {
        mission_id: `MISSION_${selectedCandidate.id}_CONFIG`,
        mission_name: `${selectedCandidate.name} Approach Profile`,
        target_candidate_id: selectedCandidate.id,
        target_coordinates: {
          latitude_deg: selectedCandidate.latitudeDeg,
          longitude_deg: selectedCandidate.longitudeDeg,
          elevation_datum_m: selectedCandidate.terrainStats?.elevationMeanM ?? 0.0,
          height_m: 0.0,
          frame: "MOON_ME"
        },
        trajectory: {
          trajectory_id: `TRAJ_${selectedCandidate.id}_APPROACH`,
          source_type: "KINEMATIC_REFERENCE_ARC",
          coordinate_frame: "MOON_ME",
          time_system: "UTC",
          states: [
            {
              epoch_utc: "2026-11-13T00:00:00Z",
              epoch_et: 847843200.0,
              position_m: [
                selectedCandidate.polarStereoXM * 0.1,
                selectedCandidate.polarStereoYM * 0.1,
                1737400.0 + 30000.0
              ],
              velocity_m_per_s: [120.0, -80.0, -15.0],
              coordinate_frame: "MOON_ME"
            },
            {
              epoch_utc: "2026-11-13T00:45:00Z",
              epoch_et: 847845900.0,
              position_m: [
                selectedCandidate.polarStereoXM,
                selectedCandidate.polarStereoYM,
                1737400.0 + (selectedCandidate.terrainStats?.elevationMeanM ?? 0.0) + 50.0
              ],
              velocity_m_per_s: [0.0, 0.0, -2.0],
              coordinate_frame: "MOON_ME"
            }
          ]
        },
        corridor_width_m: corridorWidthM,
        constraints: [
          {
            constraint_id: "CONSTRAINT_TARGET_VIS",
            constraint_type: "REQUIRE_TARGET_VISIBILITY",
            threshold_value: 1.0,
            unit: "boolean",
            is_mandatory: true
          },
          {
            constraint_id: "CONSTRAINT_APPROACH_COVERAGE",
            constraint_type: "MIN_APPROACH_TERRAIN_COVERAGE",
            threshold_value: minCoveragePct / 100.0,
            unit: "fraction",
            is_mandatory: true
          },
          {
            constraint_id: "CONSTRAINT_MAX_SLOPE",
            constraint_type: "MAX_APPROACH_SLOPE_DEG",
            threshold_value: maxSlopeDeg,
            unit: "deg",
            is_mandatory: false
          },
          {
            constraint_id: "CONSTRAINT_MIN_ELEVATION",
            constraint_type: "MIN_TARGET_ELEVATION_DEG",
            threshold_value: minElevationDeg,
            unit: "deg",
            is_mandatory: false
          }
        ]
      };

      const res = await fetch("/api/missions/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });

      if (!res.ok) {
        // Fallback to GET for benchmark presets
        const getRes = await fetch(`/api/missions/analyze?candidateId=${selectedCandidate.id}`);
        if (getRes.ok) {
          const getData = await getRes.json();
          setApiResult(getData.result);
          setDataSourceMode(getData.data_source_mode ?? "REFERENCE_BENCHMARK_PRESET");
        } else {
          setApiError(`API returned status ${res.status}`);
        }
      } else {
        const data = await res.json();
        setApiResult(data.result);
        setDataSourceMode(data.data_source_mode ?? "LIVE_EMPIRICAL_SIMULATION");
      }
    } catch (err) {
      setApiError(err instanceof Error ? err.message : "Failed to invoke mission API");
    } finally {
      setLoadingAnalysis(false);
    }
  }, [selectedCandidate, corridorWidthM, maxSlopeDeg, minElevationDeg, minCoveragePct]);

  useEffect(() => {
    if (selectedCandidate && activeTab === "approach") {
      executeMissionAnalysis();
    }
  }, [selectedCandidate, activeTab, executeMissionAnalysis]);

  const missionAnalysis = apiResult ?? defaultBenchmarkAnalysis;

  // M5 Interactive Mission Simulation & API Fetch State
  const [batteryCapacityWh, setBatteryCapacityWh] = useState<number>(2500);
  const [safeSocReservePct, setSafeSocReservePct] = useState<number>(20);
  const [isSimConfigOpen, setIsSimConfigOpen] = useState<boolean>(false);
  const [loadingSimulation, setLoadingSimulation] = useState<boolean>(false);
  const [simApiResult, setSimApiResult] = useState<MissionSimulationReport | null>(null);
  const [simDataSourceMode, setSimDataSourceMode] = useState<string>("REFERENCE_BENCHMARK_PRESET");
  const [simApiError, setSimApiError] = useState<string | null>(null);

  const defaultBenchmarkSimulation = useMemo(() => {
    if (!selectedCandidate) return BENCHMARK_MISSION_SIMULATION["CANDIDATE_SHACKLETON_PEAK_A"];
    return (
      BENCHMARK_MISSION_SIMULATION[selectedCandidate.id] ??
      BENCHMARK_MISSION_SIMULATION["CANDIDATE_SHACKLETON_PEAK_A"]
    );
  }, [selectedCandidate]);

  const executeMissionSimulation = useCallback(async () => {
    if (!selectedCandidate) return;
    setLoadingSimulation(true);
    setSimApiError(null);
    try {
      const payload = {
        scenario_id: `SCENARIO_${selectedCandidate.id}_SURFACE_OPS`,
        scenario_name: `${selectedCandidate.name} Surface Operations`,
        scenario_category: "BASELINE",
        description: `Surface operational evaluation for ${selectedCandidate.name}`,
        landing_site: {
          candidate_id: selectedCandidate.id,
          candidate_name: selectedCandidate.name,
          coordinates: {
            latitude_deg: selectedCandidate.latitudeDeg,
            longitude_deg: selectedCandidate.longitudeDeg,
            elevation_m: selectedCandidate.terrainStats?.elevationMeanM ?? 0.0,
            frame: "MOON_ME"
          }
        },
        rover_profile_id: "ROVER_VIPER_CLASS",
        science_objectives: [
          {
            objective_id: "OBJ_01_PRIMARY_SAMPLING",
            name: "Primary Volatiles Trench Sampling",
            target_coordinates: {
              latitude_deg: selectedCandidate.latitudeDeg + 0.005,
              longitude_deg: selectedCandidate.longitudeDeg + 0.005,
              elevation_m: selectedCandidate.terrainStats?.elevationMeanM ?? 0.0,
              frame: "MOON_ME"
            },
            planned_dwell_duration_sec: 3600.0,
            required_instruments: ["NIRVSS", "NSS"],
            instrument_power_w: 35.0,
            is_mandatory: true
          }
        ],
        timeline_config: {
          start_epoch_utc: "2026-11-13T00:00:00Z",
          max_duration_hours: 48.0,
          activity_time_step_sec: 60.0
        },
        resource_constraints: {
          initial_battery_wh: batteryCapacityWh,
          min_safe_battery_soc: safeSocReservePct / 100.0,
          require_return_contingency: true
        },
        solar_config: {
          model_type: "UNMODELLED",
          panel_area_m2: 1.2,
          panel_efficiency: 0.28,
          dust_degradation_factor: 0.90
        },
        provenance: {
          author: "Aurora Explorer",
          created_at_utc: "2026-11-13T00:00:00Z",
          algorithm_version: "AURORA-M5-ENGINE-V1.0.0",
          configuration_digest: ""
        }
      };

      const res = await fetch("/api/missions/simulate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });

      if (!res.ok) {
        const getRes = await fetch(`/api/missions/simulate?candidateId=${selectedCandidate.id}`);
        if (getRes.ok) {
          const getData = await getRes.json();
          setSimApiResult(getData.result);
          setSimDataSourceMode(getData.data_source_mode ?? "REFERENCE_BENCHMARK_PRESET");
        } else {
          setSimApiError(`Simulator returned status ${res.status}`);
        }
      } else {
        const data = await res.json();
        setSimApiResult(data.result);
        setSimDataSourceMode(data.data_source_mode ?? "LIVE_EMPIRICAL_SIMULATION");
      }
    } catch (err) {
      setSimApiError(err instanceof Error ? err.message : "Failed to run simulation");
    } finally {
      setLoadingSimulation(false);
    }
  }, [selectedCandidate, batteryCapacityWh, safeSocReservePct]);

  useEffect(() => {
    if (selectedCandidate && activeTab === "simulation") {
      executeMissionSimulation();
    }
  }, [selectedCandidate, activeTab, executeMissionSimulation]);

  const missionSimulation = simApiResult ?? defaultBenchmarkSimulation;

  const isCompared = useMemo(() => {
    if (!selectedCandidate) return false;
    return state.comparisonCandidateIds.includes(selectedCandidate.id);
  }, [selectedCandidate, state.comparisonCandidateIds]);

  if (!state.rightInspectorOpen) {
    return (
      <button
        type="button"
        onClick={toggleRightInspector}
        className={styles.reopenInspector}
        title="Open Site Inspector"
      >
        <span className="inline-block h-2 w-2 rounded-full bg-cyan-400 animate-pulse" />
        Inspector
      </button>
    );
  }

  const getOutcomeBadge = (outcome: CandidateAssessmentOutcome) => {
    switch (outcome) {
      case "SUITABLE":
        return (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/50 bg-emerald-950/80 px-2.5 py-0.5 text-xs font-mono font-semibold text-emerald-300">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
            SUITABLE
          </span>
        );
      case "CONDITIONALLY_SUITABLE":
        return (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/50 bg-amber-950/80 px-2.5 py-0.5 text-xs font-mono font-semibold text-amber-300">
            <span className="h-1.5 w-1.5 rounded-full bg-amber-400" />
            CONDITIONALLY SUITABLE
          </span>
        );
      case "UNSUITABLE":
        return (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-rose-500/50 bg-rose-950/80 px-2.5 py-0.5 text-xs font-mono font-semibold text-rose-300">
            <span className="h-1.5 w-1.5 rounded-full bg-rose-400" />
            UNSUITABLE
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-600 bg-slate-900/80 px-2.5 py-0.5 text-xs font-mono font-semibold text-slate-300">
            <span className="h-1.5 w-1.5 rounded-full bg-slate-400" />
            INSUFFICIENT DATA
          </span>
        );
    }
  };

  const handleCopyProvenance = () => {
    if (!selectedCandidate) return;
    const json = JSON.stringify(selectedCandidate.provenance, null, 2);
    navigator.clipboard?.writeText(json);
    setCopySuccess(true);
    setTimeout(() => setCopySuccess(false), 2000);
  };

  return (
    <aside
      aria-label="Site Inspector Panel"
      id="inspector-panel"
      className={styles.inspectorPanel}
    >
      {/* Mac-style Window Top Bar */}
      <div className="flex items-center justify-between border-b border-cyan-950/60 bg-slate-900/70 px-4 py-2.5 select-none">
        <div className="flex items-center gap-2">
          <button type="button" onClick={() => selectCandidate(null)} title="Deselect site" aria-label="Deselect site">Clear</button>
          <span className="ml-2 text-xs font-mono uppercase tracking-widest text-cyan-400/90 font-semibold">
            Site Inspector
          </span>
        </div>
        <button
          type="button"
          onClick={toggleRightInspector}
          className="text-slate-400 hover:text-white text-sm px-1.5 py-0.5 rounded transition"
          aria-label="Close Inspector"
        >
          ✕
        </button>
      </div>

      {!selectedCandidate ? (
        <div className="flex flex-1 flex-col items-center justify-center p-6 text-center">
          <div className="mb-3 h-12 w-12 rounded-full border border-cyan-500/30 bg-cyan-950/30 flex items-center justify-center text-cyan-400 text-xl font-mono">
            ⊙
          </div>
          <h3 className="text-sm font-semibold text-slate-200 uppercase tracking-wide">
            No Landing Candidate Selected
          </h3>
          <p className="mt-1 text-xs text-slate-400 max-w-xs">
            Select a candidate from the left panel or click directly on a lunar candidate pin in the 3D viewport to inspect reference benchmark data.
          </p>
        </div>
      ) : (
        <>
          {/* Candidate Header & Hero Badges */}
          <div className="border-b border-cyan-950/50 bg-slate-900/40 p-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <span className="text-[10px] font-mono uppercase tracking-wider text-cyan-400">
                  {selectedCandidate.id}
                </span>
                <h2 className="text-base font-bold text-white tracking-tight">
                  {selectedCandidate.name}
                </h2>
              </div>
              <div>{getOutcomeBadge(selectedCandidate.outcome)}</div>
            </div>

            <div className="mt-2 text-xs font-mono text-slate-400 flex flex-wrap gap-x-3 gap-y-1">
              <span>Lat: {selectedCandidate.latitudeDeg.toFixed(3)}°</span>
              <span>Lon: {selectedCandidate.longitudeDeg.toFixed(3)}°</span>
              <span>X: {selectedCandidate.polarStereoXM.toLocaleString()} m</span>
              <span>Y: {selectedCandidate.polarStereoYM.toLocaleString()} m</span>
            </div>

            <p className={styles.provenanceNote}>Reference benchmark · Not live NASA analysis. Metrics below describe the selected preset; the Moon is an interim visualizer.</p>
            {/* Hero Metrics Row */}
            <div className="mt-4 grid grid-cols-2 gap-2">
              {/* Suitability Score Tile */}
              <div
                className={`rounded-lg border p-2.5 transition ${
                  selectedCandidate.hardConstraintsPassed
                    ? "border-emerald-500/40 bg-emerald-950/20"
                    : "border-rose-500/40 bg-rose-950/20"
                }`}
              >
                <div className="text-[10px] font-mono uppercase tracking-wider text-slate-400">
                  Suitability Score
                </div>
                <div className="mt-1 flex items-baseline gap-1">
                  {selectedCandidate.hardConstraintsPassed &&
                  selectedCandidate.suitabilityScore !== null ? (
                    <>
                      <span className="text-2xl font-bold font-mono text-emerald-300">
                        {(selectedCandidate.suitabilityScore * 100).toFixed(1)}
                      </span>
                      <span className="text-xs text-slate-400 font-mono">/ 100</span>
                    </>
                  ) : (
                    <span className="text-xs font-mono font-semibold text-rose-400 leading-tight">
                      WITHHELD (HARD CONSTRAINT FAILED)
                    </span>
                  )}
                </div>
                <div className="mt-1 text-[10px] text-slate-400">
                  {selectedCandidate.hardConstraintsPassed
                    ? "Weighted multi-criteria composite"
                    : "Stage 1 Hard Constraint Failure"}
                </div>
              </div>

              {/* Evidential Spatial Coverage Tile (Replaces unsupported hardcoded certainty) */}
              <div className="rounded-lg border border-cyan-500/30 bg-cyan-950/20 p-2.5">
                <div className="text-[10px] font-mono uppercase tracking-wider text-slate-400">
                  Spatial Coverage
                </div>
                <div className="mt-1 flex items-baseline gap-1">
                  <span className="text-2xl font-bold font-mono text-cyan-300">
                    {(selectedCandidate.terrainStats.spatialCoverageFraction * 100).toFixed(0)}%
                  </span>
                  <span className="text-xs text-cyan-500 font-mono">VALID</span>
                </div>
                <div className="mt-1 text-[10px] text-slate-400">
                  LOLA 20m DEM · 0% NoData
                </div>
              </div>
            </div>

            {/* Reference Benchmark Dataset Banner */}
            <div className="mt-3 flex items-center justify-between rounded border border-cyan-900/60 bg-cyan-950/30 px-2.5 py-1 text-[10px] font-mono">
              <span className="text-cyan-300 font-semibold">
                ● REFERENCE BENCHMARK
              </span>
              <span className="text-slate-400">
                LOLA 20M / SPICE DE421
              </span>
            </div>
          </div>

          {/* Tab Navigation */}
          <div className="flex border-b border-cyan-950/60 bg-slate-900/60 px-2 overflow-x-auto text-xs font-mono">
            {[
              { id: "overview", label: "Overview" },
              { id: "approach", label: "Approach (M4)" },
              { id: "simulation", label: "Simulation (M5)" },
              { id: "terrain", label: "Terrain" },
              { id: "illumination", label: "Sun & PSR" },
              { id: "mobility", label: "Traverse" },
              { id: "scoring", label: "Scoring" },
              { id: "provenance", label: "Audit" }
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                aria-pressed={activeTab === tab.id}
                onClick={() => setActiveTab(tab.id as InspectorTab)}
                className={`px-3 py-2 border-b-2 font-medium whitespace-nowrap transition ${
                  activeTab === tab.id
                    ? "border-cyan-400 text-cyan-300 bg-cyan-950/30"
                    : "border-transparent text-slate-400 hover:text-slate-200"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {/* Scrollable Tab Content */}
          <div className="flex-1 overflow-y-auto p-4 space-y-4 text-xs font-mono">
            {/* OVERVIEW TAB */}
            {activeTab === "overview" && (
              <div className="space-y-4">
                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-cyan-400">
                    Assessment Summary
                  </h4>
                  <p className="mt-1 font-sans text-xs text-slate-300 leading-relaxed">
                    {selectedCandidate.explanationSummary}
                  </p>
                </div>

                {/* Hard Constraints Checklist */}
                <div>
                  <div className="flex items-center justify-between">
                    <h4 className="text-xs font-semibold uppercase tracking-wider text-cyan-400">
                      Hard Constraints Check
                    </h4>
                    <span
                      className={`text-[10px] font-semibold px-2 py-0.5 rounded ${
                        selectedCandidate.hardConstraintsPassed
                          ? "bg-emerald-950 text-emerald-300 border border-emerald-500/40"
                          : "bg-rose-950 text-rose-300 border border-rose-500/40"
                      }`}
                    >
                      {selectedCandidate.hardConstraintsPassed ? "ALL PASSED" : "FAILED"}
                    </span>
                  </div>

                  <div className="mt-2 space-y-2">
                    {selectedCandidate.constraintResults.map((c) => (
                      <div
                        key={c.constraintId}
                        className={`p-2 rounded border flex items-center justify-between ${
                          c.status === "PASSED"
                            ? "border-emerald-900/40 bg-emerald-950/20 text-slate-200"
                            : "border-rose-900/40 bg-rose-950/30 text-rose-200"
                        }`}
                      >
                        <div>
                          <div className="font-semibold text-xs flex items-center gap-1.5">
                            <span>{c.status === "PASSED" ? "✓" : "✗"}</span>
                            <span>{c.name}</span>
                          </div>
                          <div className="text-[10px] text-slate-400">
                            Threshold: {c.thresholdValue} {c.unit}
                          </div>
                        </div>
                        <div className="text-right">
                          <span
                            className={`font-bold ${
                              c.status === "PASSED" ? "text-emerald-300" : "text-rose-400"
                            }`}
                          >
                            {c.observedValue} {c.unit}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Conditions & Caveats */}
                {selectedCandidate.conditionsAndCaveats.length > 0 && (
                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wider text-amber-400">
                      Operational Caveats & Notes
                    </h4>
                    <ul className="mt-1 space-y-1 text-slate-300 font-sans list-disc pl-4 text-xs">
                      {selectedCandidate.conditionsAndCaveats.map((caveat, i) => (
                        <li key={i}>{caveat}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}

            {/* APPROACH CORRIDOR & MISSION DESIGN TAB (M4) */}
            {activeTab === "approach" && (
              <div className="space-y-4">
                {/* Mandatory Boundary Disclaimer */}
                <div className="p-2.5 rounded border border-amber-500/40 bg-amber-950/20 text-amber-200 text-[11px]">
                  <div className="font-bold flex items-center gap-1.5 text-amber-300 mb-1">
                    <span>⚠️</span>
                    <span>MISSION DESIGN BOUNDARY NOTICE</span>
                  </div>
                  <p className="text-amber-200/80 leading-relaxed">
                    Analytical corridor and geometry analysis only. This analysis does not model spacecraft descent dynamics, thrust, guidance, or flight control, and does not constitute certified landing safety clearance.
                  </p>
                </div>

                {/* Active Backend Service Status Bar */}
                <div className="flex items-center justify-between p-2 rounded bg-slate-900/80 border border-cyan-900/50 text-[10px] font-mono">
                  <div className="flex items-center gap-1.5">
                    <span
                      className={`h-2 w-2 rounded-full ${
                        dataSourceMode === "LIVE_EMPIRICAL_SIMULATION"
                          ? "bg-emerald-400 animate-pulse"
                          : "bg-cyan-400"
                      }`}
                    />
                    <span className="font-semibold text-slate-200">
                      {dataSourceMode === "LIVE_EMPIRICAL_SIMULATION"
                        ? "API RESPONSE · ATTRIBUTION UNVERIFIED"
                        : "REFERENCE BENCHMARK PRESET"}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setIsConfigOpen((v) => !v)}
                    className="text-cyan-400 hover:text-cyan-300 underline cursor-pointer"
                  >
                    {isConfigOpen ? "Hide Config" : "Configure Mission"}
                  </button>
                </div>

                {/* Mission Parameter Configuration Accordion */}
                {isConfigOpen && (
                  <div className="p-3 rounded-lg border border-cyan-700/50 bg-slate-900/70 space-y-3">
                    <div className="text-xs font-semibold text-cyan-400 uppercase tracking-wider flex items-center justify-between">
                      <span>Mission Parameters & Constraints</span>
                      <span className="text-[10px] font-normal text-slate-400">Customizable</span>
                    </div>

                    <div className="space-y-2 text-[11px]">
                      <div>
                        <div className="flex justify-between text-slate-300 mb-1">
                          <span>Corridor Width (W):</span>
                          <span className="font-mono text-cyan-300">{corridorWidthM} m</span>
                        </div>
                        <input
                          type="range" aria-label="Corridor width"
                          min="500"
                          max="5000"
                          step="250"
                          value={corridorWidthM}
                          onChange={(e) => setCorridorWidthM(Number(e.target.value))}
                          className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-cyan-400"
                        />
                      </div>

                      <div>
                        <div className="flex justify-between text-slate-300 mb-1">
                          <span>Max Approach Slope:</span>
                          <span className="font-mono text-cyan-300">{maxSlopeDeg}°</span>
                        </div>
                        <input
                          type="range" aria-label="Maximum approach slope"
                          min="5"
                          max="30"
                          step="1"
                          value={maxSlopeDeg}
                          onChange={(e) => setMaxSlopeDeg(Number(e.target.value))}
                          className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-cyan-400"
                        />
                      </div>

                      <div>
                        <div className="flex justify-between text-slate-300 mb-1">
                          <span>Min Target Elevation:</span>
                          <span className="font-mono text-cyan-300">{minElevationDeg}°</span>
                        </div>
                        <input
                          type="range" aria-label="Minimum target elevation"
                          min="0"
                          max="45"
                          step="5"
                          value={minElevationDeg}
                          onChange={(e) => setMinElevationDeg(Number(e.target.value))}
                          className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-cyan-400"
                        />
                      </div>

                      <div>
                        <div className="flex justify-between text-slate-300 mb-1">
                          <span>Min Terrain Coverage:</span>
                          <span className="font-mono text-cyan-300">{minCoveragePct}%</span>
                        </div>
                        <input
                          type="range" aria-label="Minimum terrain coverage"
                          min="50"
                          max="100"
                          step="5"
                          value={minCoveragePct}
                          onChange={(e) => setMinCoveragePct(Number(e.target.value))}
                          className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-cyan-400"
                        />
                      </div>
                    </div>

                    <button
                      type="button"
                      disabled={loadingAnalysis}
                      onClick={executeMissionAnalysis}
                      className="w-full py-1.5 mt-2 rounded bg-cyan-600 hover:bg-cyan-500 disabled:bg-slate-800 text-white font-mono text-xs font-semibold tracking-wider transition flex items-center justify-center gap-1.5 cursor-pointer"
                    >
                      {loadingAnalysis ? (
                        <>
                          <span className="h-3 w-3 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                          <span>EVALUATING VIA BACKEND API...</span>
                        </>
                      ) : (
                        <span>RUN MISSION ANALYSIS (API)</span>
                      )}
                    </button>
                    {apiError && (
                      <div className="text-[10px] text-rose-400 mt-1">{apiError}</div>
                    )}
                  </div>
                )}

                {!selectedCandidate || apiError || loadingAnalysis || missionAnalysis !== BENCHMARK_MISSION_ANALYSIS[selectedCandidate.id] ? (
                  <div role="status" className={styles.provenanceNote}>Selected-site M4 results unavailable for verified attribution. {apiError ?? (loadingAnalysis ? "Analysis request pending." : "The existing adapter response cannot be verified against this candidate.")} Live adapter validation requires a separate milestone.</div>
                ) : (
                <>
                {/* Corridor Dimensions & Topography */}
                <div className="border border-cyan-900/40 rounded-lg p-3 bg-slate-900/40">
                  <div className="text-xs font-semibold text-cyan-400 uppercase tracking-wider mb-2 flex items-center justify-between">
                    <span>Approach Corridor Topography</span>
                    <span className="text-[10px] text-cyan-300 font-mono">
                      W: {missionAnalysis.approachCorridor.corridorWidthM}m · L: {(missionAnalysis.approachCorridor.corridorLengthM / 1000).toFixed(1)}km
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-[11px]">
                    <div className="p-2 rounded bg-slate-950/50 border border-slate-800">
                      <span className="text-slate-500 block text-[10px]">CORRIDOR COVERAGE</span>
                      <span className="text-base font-bold text-cyan-300">
                        {(missionAnalysis.approachCorridor.spatialCoverageFraction * 100).toFixed(1)}%
                      </span>
                      <span className="text-[10px] text-slate-400 block mt-0.5">Empirical LOLA 20m</span>
                    </div>
                    <div className="p-2 rounded bg-slate-950/50 border border-slate-800">
                      <span className="text-slate-500 block text-[10px]">CORRIDOR SLOPE</span>
                      <span className="text-base font-bold text-slate-200">
                        {missionAnalysis.approachCorridor.meanSlopeDeg !== null
                          ? `${missionAnalysis.approachCorridor.meanSlopeDeg.toFixed(1)}°`
                          : "UNKNOWN"}
                      </span>
                      <span className="text-[10px] text-slate-400 block mt-0.5">
                        Max{" "}
                        {missionAnalysis.approachCorridor.maxSlopeDeg !== null
                          ? `${missionAnalysis.approachCorridor.maxSlopeDeg.toFixed(1)}°`
                          : "UNKNOWN"}
                      </span>
                    </div>
                    <div className="p-2 rounded bg-slate-950/50 border border-slate-800">
                      <span className="text-slate-500 block text-[10px]">MAX ROUGHNESS</span>
                      <span className="text-base font-bold text-slate-200">
                        {missionAnalysis.approachCorridor.maxRoughnessM !== null
                          ? `${missionAnalysis.approachCorridor.maxRoughnessM.toFixed(2)} m`
                          : "UNKNOWN"}
                      </span>
                      <span className="text-[10px] text-slate-400 block mt-0.5">1 km swath filter</span>
                    </div>
                    <div className="p-2 rounded bg-slate-950/50 border border-slate-800">
                      <span className="text-slate-500 block text-[10px]">UNKNOWN TERRAIN</span>
                      <span className={`text-base font-bold ${missionAnalysis.approachCorridor.unknownTerrainEncountered ? "text-amber-400" : "text-emerald-300"}`}>
                        {missionAnalysis.approachCorridor.unknownTerrainEncountered ? "DETECTED" : "NONE"}
                      </span>
                      <span className="text-[10px] text-slate-400 block mt-0.5">
                        Fail-closed policy active
                      </span>
                    </div>
                  </div>
                </div>

                {/* Target & Communication Visibility */}
                <div className="border border-cyan-900/40 rounded-lg p-3 bg-slate-900/40 space-y-3">
                  <div className="text-xs font-semibold text-cyan-400 uppercase tracking-wider">
                    Geometry & Visibility
                  </div>

                  {/* Target Site Visibility */}
                  <div className="p-2 rounded bg-slate-950/50 border border-slate-800">
                    <div className="flex items-center justify-between text-xs mb-1">
                      <span className="text-slate-300 font-semibold">Target Site LOS</span>
                      <span className="text-xs font-mono font-bold text-emerald-300">
                        {(missionAnalysis.targetVisibility.fractionClear * 100).toFixed(0)}% CLEAR
                      </span>
                    </div>
                    <p className="text-[10px] text-slate-400 font-sans">
                      {missionAnalysis.targetVisibility.intervals[0]?.reason ?? "Direct line of sight maintained."}
                    </p>
                  </div>

                  {/* Earth / Relay Comm Link */}
                  {missionAnalysis.communication.map((comm) => (
                    <div key={comm.endpointId} className="p-2 rounded bg-slate-950/50 border border-slate-800 space-y-1">
                      <div className="flex items-center justify-between text-xs">
                        <span className="text-slate-300 font-semibold">{comm.endpointName}</span>
                        <span className="text-xs font-mono font-bold text-cyan-300">
                          {comm.visibilityPercentage.toFixed(0)}% VISIBLE
                        </span>
                      </div>
                      <div className="flex items-center justify-between text-[10px] text-slate-400 font-mono">
                        <span>Window: {(comm.longestContinuousWindowSec / 60).toFixed(0)} min</span>
                        <span>Occulted: {comm.totalOccultedDurationSec}s</span>
                      </div>
                      <div className="flex items-center justify-between text-[10px] text-slate-400 font-mono border-t border-slate-900 pt-1">
                        <span className="text-slate-500">Ephemeris:</span>
                        <span className="text-cyan-400 font-semibold">{comm.ephemerisModelUsed ?? "APPROXIMATE_ANALYTICAL_MODEL"}</span>
                      </div>
                      {comm.ephemerisAccuracyWarning && (
                        <div className="text-[9px] text-amber-400/90 font-sans italic bg-amber-950/30 p-1 rounded border border-amber-900/40">
                          ⚠️ {comm.ephemerisAccuracyWarning}
                        </div>
                      )}
                      <p className="text-[10px] text-slate-500 font-sans italic mt-1">
                        {comm.disclaimer}
                      </p>
                    </div>
                  ))}
                </div>

                {/* Candidate Operational Windows */}
                <div className="border border-cyan-900/40 rounded-lg p-3 bg-slate-900/40 space-y-2">
                  <div className="text-xs font-semibold text-cyan-400 uppercase tracking-wider flex items-center justify-between">
                    <span>Operational Windows (M4.5)</span>
                    <span className="text-[10px] text-emerald-300 font-mono">
                      {missionAnalysis.operationalWindows.candidateWindows.length} COMPLIANT
                    </span>
                  </div>

                  {missionAnalysis.operationalWindows.candidateWindows.map((win) => (
                    <div key={win.windowId} className="p-2 rounded bg-slate-950/60 border border-emerald-900/50 space-y-1.5">
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-xs font-bold text-emerald-300">{win.windowId}</span>
                        <span className="text-[10px] font-mono text-slate-400">
                          Duration: {win.durationHours * 60} min
                        </span>
                      </div>
                      <div className="text-[10px] font-mono text-slate-400">
                        {win.startEpochUtc} → {win.endEpochUtc}
                      </div>
                      <div className="space-y-1 pt-1">
                        {win.evaluatedConstraints.map((c) => (
                          <div key={c.constraintId} className="flex items-center justify-between text-[10px]">
                            <span className="text-slate-400">{c.constraintType}</span>
                            <span className="font-mono text-emerald-400 font-semibold">{c.status}</span>
                          </div>
                        ))}
                      </div>
                      <p className="text-[10px] text-slate-400 font-sans border-t border-slate-800 pt-1 mt-1">
                        {win.tradeOffNotes}
                      </p>
                    </div>
                  ))}
                </div>

                {/* Provenance & Limitations */}
                <div className="border border-cyan-900/40 rounded-lg p-3 bg-slate-900/40 space-y-2 text-[10px]">
                  <div className="text-xs font-semibold text-cyan-400 uppercase tracking-wider">
                    M4 Provenance & Integrity
                  </div>
                  <div className="space-y-1 text-slate-300 font-mono">
                    <div>
                      <span className="text-slate-500">Mission ID:</span> {missionAnalysis.missionId}
                    </div>
                    <div>
                      <span className="text-slate-500">Trajectory ID:</span> {missionAnalysis.provenance.trajectoryId}
                    </div>
                    <div>
                      <span className="text-slate-500">SHA-256 Digest:</span>
                      <div className="text-cyan-400 break-all">{missionAnalysis.provenance.sha256Digest}</div>
                    </div>
                  </div>
                  <div className="border-t border-slate-800 pt-2 mt-2">
                    <span className="text-slate-500 uppercase font-semibold block mb-1">
                      Declared Uncertainties & Limitations:
                    </span>
                    <ul className="list-disc list-inside space-y-0.5 text-slate-400 font-sans">
                      {missionAnalysis.provenance.uncertaintiesAndLimitations.map((lim, idx) => (
                        <li key={idx}>{lim}</li>
                      ))}
                    </ul>
                  </div>
                </div>
                </>
                )}
              </div>
            )}

            {/* SIMULATION TAB (M5) */}
            {activeTab === "simulation" && (
              <div className="space-y-4">
                {/* Feasibility & Mode Banner */}
                <div className="flex items-center justify-between border-b border-cyan-950/80 pb-2 text-[11px]">
                  <div className="flex items-center gap-2">
                    <span
                      className={`h-2 w-2 rounded-full ${
                        simDataSourceMode === "LIVE_EMPIRICAL_SIMULATION"
                          ? "bg-emerald-400 animate-pulse"
                          : "bg-cyan-400"
                      }`}
                    />
                    <span className="font-semibold text-slate-200">
                      {simDataSourceMode === "LIVE_EMPIRICAL_SIMULATION"
                        ? "LIVE SIMULATOR (PYTHON)"
                        : "REFERENCE BENCHMARK PRESET"}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setIsSimConfigOpen((v) => !v)}
                    className="text-cyan-400 hover:text-cyan-300 underline cursor-pointer"
                  >
                    {isSimConfigOpen ? "Hide Config" : "Configure Scenario"}
                  </button>
                </div>

                {simApiError && (
                  <div className="p-2 rounded bg-rose-950/40 border border-rose-500/40 text-rose-300 text-[10px]">
                    {simApiError}
                  </div>
                )}

                {/* Scenario Configuration Accordion */}
                {isSimConfigOpen && (
                  <div className="p-3 rounded-lg border border-cyan-700/50 bg-slate-900/70 space-y-3">
                    <div className="text-xs font-semibold text-cyan-400 uppercase tracking-wider flex items-center justify-between">
                      <span>Scenario & Rover Parameters</span>
                      <span className="text-[10px] font-normal text-slate-400">Customizable</span>
                    </div>

                    <div className="space-y-2 text-[11px]">
                      <div>
                        <div className="flex justify-between text-slate-300 mb-1">
                          <span>Battery Capacity:</span>
                          <span className="font-mono text-cyan-300">{batteryCapacityWh} Wh</span>
                        </div>
                        <input
                          type="range"
                          min="1000"
                          max="5000"
                          step="250"
                          value={batteryCapacityWh}
                          onChange={(e) => setBatteryCapacityWh(Number(e.target.value))}
                          className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-cyan-400"
                        />
                      </div>

                      <div>
                        <div className="flex justify-between text-slate-300 mb-1">
                          <span>Safe SoC Reserve Floor:</span>
                          <span className="font-mono text-cyan-300">{safeSocReservePct}%</span>
                        </div>
                        <input
                          type="range"
                          min="10"
                          max="40"
                          step="5"
                          value={safeSocReservePct}
                          onChange={(e) => setSafeSocReservePct(Number(e.target.value))}
                          className="w-full h-1.5 bg-slate-800 rounded-lg appearance-none cursor-pointer accent-cyan-400"
                        />
                      </div>

                      <div className="pt-2">
                        <button
                          type="button"
                          onClick={executeMissionSimulation}
                          disabled={loadingSimulation}
                          className="w-full py-1.5 px-3 rounded bg-cyan-600 hover:bg-cyan-500 disabled:bg-slate-800 text-white font-semibold text-xs tracking-wider uppercase transition flex items-center justify-center gap-2"
                        >
                          {loadingSimulation ? (
                            <>
                              <span className="h-3 w-3 rounded-full border-2 border-white/30 border-t-white animate-spin" />
                              Running Simulation...
                            </>
                          ) : (
                            "Re-run Surface Simulation"
                          )}
                        </button>
                      </div>
                    </div>
                  </div>
                )}

                {/* Feasibility Hero Tile */}
                <div
                  className={`rounded-lg border p-3 ${
                    missionSimulation.feasibilityStatus === "FEASIBLE"
                      ? "border-emerald-500/50 bg-emerald-950/20"
                      : missionSimulation.feasibilityStatus === "MARGINAL"
                        ? "border-amber-500/50 bg-amber-950/20"
                        : "border-rose-500/50 bg-rose-950/20"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <div>
                      <span className="text-[10px] uppercase font-mono text-slate-400">
                        {missionSimulation.scenarioCategory} SCENARIO
                      </span>
                      <h4 className="text-sm font-bold text-white tracking-wide">
                        {missionSimulation.scenarioName}
                      </h4>
                    </div>
                    <span
                      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-mono font-bold ${
                        missionSimulation.feasibilityStatus === "FEASIBLE"
                          ? "bg-emerald-950 text-emerald-300 border border-emerald-500/60"
                          : missionSimulation.feasibilityStatus === "MARGINAL"
                            ? "bg-amber-950 text-amber-300 border border-amber-500/60"
                            : "bg-rose-950 text-rose-300 border border-rose-500/60"
                      }`}
                    >
                      {missionSimulation.feasibilityStatus}
                    </span>
                  </div>

                  {missionSimulation.feasibilityReasons.length > 0 && (
                    <div className="mt-2 text-[11px] text-slate-300 border-t border-slate-800/80 pt-2 space-y-1">
                      {missionSimulation.feasibilityReasons.map((reason: string, idx: number) => (
                        <div key={idx} className="flex items-start gap-1.5">
                          <span className="text-cyan-400">›</span>
                          <span>{reason}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Resource Budget Metrics */}
                <div>
                  <div className="text-xs font-semibold uppercase tracking-wider text-cyan-400 mb-2">
                    Surface Resource Budget (M5.2)
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-[11px]">
                    <div className="p-2.5 rounded bg-slate-900/60 border border-slate-800">
                      <div className="text-slate-400 text-[10px] uppercase">Total Consumed</div>
                      <div className="text-sm font-bold text-white font-mono mt-0.5">
                        {missionSimulation.resourceBudget.totalConsumedWh.toFixed(1)} Wh
                      </div>
                      <div className="text-[9px] text-slate-500">
                        Initial: {missionSimulation.resourceBudget.initialBatteryWh} Wh
                      </div>
                    </div>

                    <div className="p-2.5 rounded bg-slate-900/60 border border-slate-800">
                      <div className="text-slate-400 text-[10px] uppercase">Final Battery SoC</div>
                      <div className="text-sm font-bold text-cyan-300 font-mono mt-0.5">
                        {(missionSimulation.resourceBudget.finalSoc * 100).toFixed(1)}%
                      </div>
                      <div className="w-full bg-slate-800 rounded-full h-1.5 mt-1 overflow-hidden">
                        <div
                          className={`h-full rounded-full ${
                            missionSimulation.resourceBudget.isBatteryReserveCompliant
                              ? "bg-emerald-400"
                              : "bg-rose-500"
                          }`}
                          style={{
                            width: `${Math.min(100, Math.max(0, missionSimulation.resourceBudget.finalSoc * 100))}%`
                          }}
                        />
                      </div>
                    </div>

                    <div className="p-2.5 rounded bg-slate-900/60 border border-slate-800">
                      <div className="text-slate-400 text-[10px] uppercase">Locomotion Work</div>
                      <div className="text-xs font-semibold text-slate-200 font-mono mt-0.5">
                        {missionSimulation.resourceBudget.locomotionEnergyWh.toFixed(1)} Wh
                      </div>
                      <div className="text-[9px] text-slate-500">Wheeled terrain work</div>
                    </div>

                    <div className="p-2.5 rounded bg-slate-900/60 border border-slate-800">
                      <div className="text-slate-400 text-[10px] uppercase">Hotel & Science</div>
                      <div className="text-xs font-semibold text-slate-200 font-mono mt-0.5">
                        {(
                          missionSimulation.resourceBudget.hotelEnergyWh +
                          missionSimulation.resourceBudget.scienceEnergyWh
                        ).toFixed(1)}{" "}
                        Wh
                      </div>
                      <div className="text-[9px] text-slate-500">
                        Hotel: {missionSimulation.resourceBudget.hotelEnergyWh.toFixed(0)}W | Sci:{" "}
                        {missionSimulation.resourceBudget.scienceEnergyWh.toFixed(0)}W
                      </div>
                    </div>
                  </div>

                  {/* Safety Checks Row */}
                  <div className="mt-2 grid grid-cols-2 gap-2 text-[10px]">
                    <div
                      className={`p-2 rounded border flex items-center justify-between ${
                        missionSimulation.resourceBudget.isBatteryReserveCompliant
                          ? "bg-emerald-950/20 border-emerald-900/40 text-emerald-300"
                          : "bg-rose-950/20 border-rose-900/40 text-rose-300"
                      }`}
                    >
                      <span>Reserve Compliance:</span>
                      <span className="font-bold">
                        {missionSimulation.resourceBudget.isBatteryReserveCompliant ? "SAFE" : "DEFICIT"}
                      </span>
                    </div>

                    <div
                      className={`p-2 rounded border flex items-center justify-between ${
                        missionSimulation.resourceBudget.returnContingencyViable
                          ? "bg-emerald-950/20 border-emerald-900/40 text-emerald-300"
                          : "bg-rose-950/20 border-rose-900/40 text-rose-300"
                      }`}
                    >
                      <span>Return Contingency:</span>
                      <span className="font-bold">
                        {missionSimulation.resourceBudget.returnContingencyViable ? "VIABLE" : "UNVIABLE"}
                      </span>
                    </div>
                  </div>
                </div>

                {/* Timeline Events Breakdown */}
                <div className="border border-cyan-900/40 rounded-lg p-3 bg-slate-900/40 space-y-2">
                  <div className="text-xs font-semibold text-cyan-400 uppercase tracking-wider flex items-center justify-between">
                    <span>Timeline Progression (M5.3)</span>
                    <span className="text-[10px] font-mono text-slate-400">
                      {missionSimulation.timeline.length} Events
                    </span>
                  </div>

                  <div className="space-y-1.5 max-h-56 overflow-y-auto pr-1">
                    {missionSimulation.timeline.map((evt: SimulationTimelineEvent) => (
                      <div
                        key={evt.eventId}
                        className="p-2 rounded bg-slate-950/70 border border-slate-800 text-[10px] space-y-1"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-slate-200">{evt.name}</span>
                          <span className="font-mono text-cyan-300">
                            {(evt.durationSeconds / 3600).toFixed(2)}h
                          </span>
                        </div>
                        <div className="flex items-center justify-between text-slate-400 font-mono">
                          <span>
                            SoC: {(evt.startSoc * 100).toFixed(0)}% → {(evt.endSoc * 100).toFixed(0)}%
                          </span>
                          <span>{evt.energyConsumedWh.toFixed(1)} Wh</span>
                        </div>
                        {evt.notes && (
                          <div className="text-[9px] text-slate-400 font-sans border-t border-slate-900 pt-1">
                            {evt.notes}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>

                {/* Evaluated Constraints Checklist */}
                <div className="border border-cyan-900/40 rounded-lg p-3 bg-slate-900/40 space-y-2">
                  <div className="text-xs font-semibold text-cyan-400 uppercase tracking-wider flex items-center justify-between">
                    <span>Constraint Verifications (M5.4)</span>
                    <span className="text-[10px] font-mono text-emerald-300">
                      {missionSimulation.constraints.filter((c) => c.status === "SATISFIED").length} /{" "}
                      {missionSimulation.constraints.length} SATISFIED
                    </span>
                  </div>

                  <div className="space-y-1.5">
                    {missionSimulation.constraints.map((c: SimulationConstraintDetail) => (
                      <div
                        key={c.constraintId}
                        className={`p-2 rounded border text-[10px] space-y-1 ${
                          c.status === "SATISFIED"
                            ? "bg-emerald-950/20 border-emerald-900/40 text-slate-200"
                            : c.status === "VIOLATED"
                              ? "bg-rose-950/20 border-rose-900/40 text-rose-200"
                              : "bg-slate-950/40 border-slate-800 text-slate-300"
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-white">{c.name}</span>
                          <span
                            className={`font-mono px-1.5 py-0.5 rounded text-[9px] font-bold ${
                              c.status === "SATISFIED"
                                ? "bg-emerald-950 text-emerald-300 border border-emerald-500/40"
                                : c.status === "VIOLATED"
                                  ? "bg-rose-950 text-rose-300 border border-rose-500/40"
                                  : "bg-slate-900 text-slate-400 border border-slate-700"
                            }`}
                          >
                            {c.status}
                          </span>
                        </div>
                        <div className="flex items-center justify-between text-slate-400 font-mono">
                          <span>
                            Obs: {typeof c.observedValue === "number" ? c.observedValue.toFixed(2) : String(c.observedValue)}{" "}
                            {c.unit}
                          </span>
                          <span>
                            Limit: {typeof c.thresholdValue === "number" ? c.thresholdValue.toFixed(2) : String(c.thresholdValue)}{" "}
                            {c.unit}
                          </span>
                        </div>
                        <p className="text-[9px] text-slate-400 font-sans border-t border-slate-800/60 pt-1">
                          {c.explanation}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Provenance & Limitations */}
                <div className="border border-cyan-900/40 rounded-lg p-3 bg-slate-900/40 space-y-2 text-[10px]">
                  <div className="text-xs font-semibold text-cyan-400 uppercase tracking-wider">
                    M5 Provenance & Integrity
                  </div>
                  <div className="space-y-1 text-slate-300 font-mono">
                    <div>
                      <span className="text-slate-500">Simulation ID:</span> {missionSimulation.simulationId}
                    </div>
                    <div>
                      <span className="text-slate-500">Scenario ID:</span> {missionSimulation.scenarioId}
                    </div>
                    <div>
                      <span className="text-slate-500">SHA-256 Digest:</span>
                      <div className="text-cyan-400 break-all">{missionSimulation.provenance.sha256Digest}</div>
                    </div>
                  </div>
                  <div className="border-t border-slate-800 pt-2 mt-2">
                    <span className="text-slate-500 uppercase font-semibold block mb-1">
                      Declared Uncertainties & Limitations:
                    </span>
                    <ul className="list-disc list-inside space-y-0.5 text-slate-400 font-sans">
                      {missionSimulation.provenance.uncertaintiesAndLimitations.map((lim: string, idx: number) => (
                        <li key={idx}>{lim}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            )}

            {/* TERRAIN TAB (G3) */}
            {activeTab === "terrain" && (
              <div className="space-y-4">
                <div className="border border-cyan-900/40 rounded-lg p-3 bg-slate-900/40">
                  <div className="text-xs font-semibold text-cyan-400 uppercase tracking-wider mb-2">
                    Empirical Topography (LOLA 20M)
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <div className="text-[10px] text-slate-400">MEAN SLOPE</div>
                      <div className="text-sm font-bold text-white">
                        {selectedCandidate.terrainStats.meanSlopeDeg.toFixed(1)}°
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-400">MAX SLOPE</div>
                      <div className="text-sm font-bold text-white">
                        {selectedCandidate.terrainStats.maxSlopeDeg.toFixed(1)}°
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-400">RMS ROUGHNESS</div>
                      <div className="text-sm font-bold text-white">
                        {selectedCandidate.terrainStats.rmsRoughnessM.toFixed(2)} m
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-400">MEAN ELEVATION</div>
                      <div className="text-sm font-bold text-white">
                        {selectedCandidate.terrainStats.elevationMeanM.toLocaleString()} m
                      </div>
                    </div>
                  </div>
                </div>

                <div className="border border-cyan-900/40 rounded-lg p-3 bg-slate-900/40">
                  <div className="text-xs font-semibold text-cyan-400 uppercase tracking-wider mb-2">
                    Elevation Range & Coverage
                  </div>
                  <div className="space-y-2">
                    <div className="flex justify-between">
                      <span className="text-slate-400">Min Datum:</span>
                      <span className="text-white font-mono">
                        {selectedCandidate.terrainStats.elevationMinM} m
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-400">Max Datum:</span>
                      <span className="text-white font-mono">
                        {selectedCandidate.terrainStats.elevationMaxM} m
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-400">Valid Spatial Coverage:</span>
                      <span className="text-emerald-400 font-mono">
                        {(selectedCandidate.terrainStats.spatialCoverageFraction * 100).toFixed(1)}%
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* ILLUMINATION & PSR TAB (G4 / G5) */}
            {activeTab === "illumination" && (
              <div className="space-y-4">
                <div className="border border-cyan-900/40 rounded-lg p-3 bg-slate-900/40">
                  <div className="text-xs font-semibold text-amber-400 uppercase tracking-wider mb-2">
                    Solar Availability (SPICE DE421)
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <div className="text-[10px] text-slate-400">SUN VISIBILITY</div>
                      <div className="text-sm font-bold text-amber-300">
                        {(selectedCandidate.illuminationStats.sunVisibilityFraction * 100).toFixed(1)}%
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-400">MAX CONTINUOUS DARKNESS</div>
                      <div className="text-sm font-bold text-white">
                        {selectedCandidate.illuminationStats.maxContinuousDarknessHours} hrs
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-400">MIN SUN FRACTION</div>
                      <div className="text-sm font-bold text-white">
                        {(selectedCandidate.illuminationStats.minSunFraction * 100).toFixed(1)}%
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-400">MAX SUN FRACTION</div>
                      <div className="text-sm font-bold text-white">
                        {(selectedCandidate.illuminationStats.maxSunFraction * 100).toFixed(1)}%
                      </div>
                    </div>
                  </div>
                </div>

                <div className="border border-purple-900/40 rounded-lg p-3 bg-slate-900/40">
                  <div className="text-xs font-semibold text-purple-400 uppercase tracking-wider mb-2">
                    Permanently Shadowed Regions (PSR)
                  </div>
                  <div className="space-y-2">
                    <div className="flex justify-between">
                      <span className="text-slate-400">Persistent Shadow Area:</span>
                      <span className="text-purple-300 font-mono">
                        {(selectedCandidate.illuminationStats.persistentShadowFraction * 100).toFixed(1)}%
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-400">Intermittent Shadow:</span>
                      <span className="text-slate-300 font-mono">
                        {(selectedCandidate.illuminationStats.intermittentShadowFraction * 100).toFixed(1)}%
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-400">Temporal Coverage:</span>
                      <span className="text-emerald-400 font-mono">
                        {(selectedCandidate.illuminationStats.temporalCoverageFraction * 100).toFixed(1)}%
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* MOBILITY TAB (G7) */}
            {activeTab === "mobility" && (
              <div className="space-y-4">
                <div className="border border-cyan-900/40 rounded-lg p-3 bg-slate-900/40">
                  <div className="flex items-center justify-between mb-2">
                    <div className="text-xs font-semibold text-cyan-400 uppercase tracking-wider">
                      Regional Traverse Route
                    </div>
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-950 text-emerald-300 border border-emerald-500/40">
                      {associatedRoute.feasibilityStatus}
                    </span>
                  </div>
                  <p className="text-[11px] font-sans text-slate-300 mb-3">
                    {associatedRoute.name} (Algorithm: {associatedRoute.algorithm})
                  </p>

                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <div className="text-[10px] text-slate-400">TOTAL DISTANCE</div>
                      <div className="text-sm font-bold text-white">
                        {associatedRoute.totalDistanceM.toLocaleString()} m
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-400">DURATION</div>
                      <div className="text-sm font-bold text-white">
                        {(associatedRoute.totalDurationSec / 3600).toFixed(1)} hrs
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-400">TOTAL ENERGY</div>
                      <div className="text-sm font-bold text-white">
                        {associatedRoute.totalEnergyConsumedWh.toFixed(1)} Wh
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-400">MIN BATTERY SOC</div>
                      <div className="text-sm font-bold text-emerald-400">
                        {(associatedRoute.minSocReached * 100).toFixed(1)}%
                      </div>
                    </div>
                  </div>
                </div>

                <div className="border border-cyan-900/40 rounded-lg p-3 bg-slate-900/40">
                  <div className="text-xs font-semibold text-cyan-400 uppercase tracking-wider mb-2">
                    Waypoints ({associatedRoute.waypoints.length})
                  </div>
                  <div className="space-y-1.5 max-h-40 overflow-y-auto">
                    {associatedRoute.waypoints.map((wp) => (
                      <div
                        key={wp.waypointId}
                        className="flex items-center justify-between p-1.5 rounded bg-slate-950/60 border border-slate-800"
                      >
                        <div className="flex items-center gap-2">
                          <span className="h-1.5 w-1.5 rounded-full bg-cyan-400" />
                          <span className="font-semibold text-slate-200">{wp.label}</span>
                        </div>
                        <span className="text-[10px] text-slate-400 font-mono">
                          Elev: {wp.elevationM} m
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {/* SCORING BREAKDOWN TAB (G6) */}
            {activeTab === "scoring" && (
              <div className="space-y-4">
                <div className="p-2.5 rounded border border-amber-500/40 bg-amber-950/20 text-amber-200 text-[11px]">
                  <div className="font-bold flex items-center gap-1.5 text-amber-300 mb-1">
                    <span>⚠️</span>
                    <span>CLIENT PREVIEW RESCORING</span>
                  </div>
                  <p className="text-amber-200/80 leading-relaxed">
                    Scores displayed reflect exploratory client-side preview evaluation under active mission constraints. Authoritative Gate G6 mission qualification requires running the Python SuitabilityScoringEngine backend.
                  </p>
                </div>

                <div className="border border-cyan-900/40 rounded-lg p-3 bg-slate-900/40">
                  <div className="text-xs font-semibold text-cyan-400 uppercase tracking-wider mb-2">
                    Criterion Scoring Breakdown
                  </div>
                  <div className="space-y-2">
                    {selectedCandidate.criterionScores.map((c) => (
                      <div key={c.criterionId} className="border-b border-slate-800 pb-2">
                        <div className="flex justify-between items-center text-xs">
                          <span className="font-semibold text-slate-200">{c.name}</span>
                          <span className="font-mono text-cyan-300">
                            +{(c.weightedContribution * 100).toFixed(1)} pts
                          </span>
                        </div>
                        <div className="flex justify-between text-[10px] text-slate-400 mt-0.5">
                          <span>Weight: {(c.weight * 100).toFixed(0)}%</span>
                          <span>Raw Score: {(c.rawScore * 100).toFixed(0)}%</span>
                        </div>
                        <div className="text-[10px] text-slate-500 font-sans mt-0.5">
                          {c.rationale}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {/* PROVENANCE AUDIT TAB */}
            {activeTab === "provenance" && (
              <div className="space-y-4">
                <div className="p-2.5 rounded border border-cyan-500/30 bg-cyan-950/20 text-cyan-200 text-[11px]">
                  <div className="font-bold flex items-center gap-1.5 text-cyan-300 mb-1">
                    <span>ℹ️</span>
                    <span>BENCHMARK PRESET RECORD (UNVERIFIED)</span>
                  </div>
                  <p className="text-cyan-200/80 leading-relaxed">
                    This candidate record is a reference benchmark preset. Cryptographically authoritative provenance digests and empirical coverage proofs require full SPICE/LOLA pipeline execution.
                  </p>
                </div>

                <div className="border border-cyan-900/40 rounded-lg p-3 bg-slate-900/40">
                  <div className="flex items-center justify-between mb-2">
                    <div className="text-xs font-semibold text-cyan-400 uppercase tracking-wider">
                      Scientific Provenance & Audit
                    </div>
                    <button
                      type="button"
                      onClick={handleCopyProvenance}
                      className="text-[10px] text-cyan-300 hover:text-cyan-200 border border-cyan-800 rounded px-1.5 py-0.5"
                    >
                      {copySuccess ? "COPIED" : "COPY JSON"}
                    </button>
                  </div>
                  <div className="space-y-2 text-[10px] text-slate-300">
                    <div>
                      <span className="text-slate-500">Candidate Fingerprint:</span>
                      <div className="font-mono text-slate-400 break-all">
                        {selectedCandidate.provenance.candidateFingerprint}
                      </div>
                    </div>
                    <div>
                      <span className="text-slate-500">Terrain Dataset ID:</span>
                      <div className="font-mono text-slate-200">
                        {selectedCandidate.provenance.terrainDatasetId}
                      </div>
                    </div>
                    <div>
                      <span className="text-slate-500">CRS:</span>
                      <div className="font-mono text-slate-200">
                        {selectedCandidate.provenance.terrainCrs}
                      </div>
                    </div>
                    <div>
                      <span className="text-slate-500">Simulation ID:</span>
                      <div className="font-mono text-slate-200">
                        {selectedCandidate.provenance.simulationId}
                      </div>
                    </div>
                    <div>
                      <span className="text-slate-500">Algorithm Version:</span>
                      <div className="font-mono text-slate-200">
                        {selectedCandidate.provenance.algorithmVersion}
                      </div>
                    </div>
                    <div>
                      <span className="text-slate-500">Evaluation Timestamp UTC:</span>
                      <div className="font-mono text-slate-200">
                        {selectedCandidate.provenance.evaluationTimestampUtc}
                      </div>
                    </div>
                    <div>
                      <span className="text-slate-500">SHA-256 Digest:</span>
                      <div className="font-mono text-cyan-400 break-all">
                        {selectedCandidate.provenance.sha256Digest}
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Action Footer Buttons */}
          <div className="border-t border-cyan-950/60 bg-slate-900/60 p-3 flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => toggleCompareCandidate(selectedCandidate.id)}
              className={`flex-1 rounded-lg border px-3 py-2 text-xs font-mono font-semibold transition ${
                isCompared
                  ? "border-cyan-500 bg-cyan-950/60 text-cyan-300"
                  : "border-slate-700 bg-slate-800 text-slate-200 hover:bg-slate-700"
              }`}
            >
              {isCompared ? "✓ In Comparison" : "+ Add to Compare"}
            </button>
            <button
              type="button"
              onClick={() => toggleLayer("routes")}
              className="flex-1 rounded-lg border border-cyan-500/40 bg-cyan-950/30 px-3 py-2 text-xs font-mono font-semibold text-cyan-300 hover:bg-cyan-900/40 transition"
            >
              Inspect Route
            </button>
          </div>
        </>
      )}
    </aside>
  );
}
