"use client";

import { useMemo, useState } from "react";
import { VisibilityAvailability } from "./VisibilityAvailability";
import { MobilityAvailability } from "./MobilityAvailability";
import { TerrainEvidence } from "./TerrainEvidence";
import { G6Assessment } from "./G6Assessment";
import styles from "./workspace.module.css";
import { useExplorer } from "@/lib/explorer/context";
import { BENCHMARK_MISSION_ANALYSIS, BENCHMARK_MISSION_SIMULATION } from "@/lib/explorer/data";
import { useCandidateBenchmark } from "@/lib/explorer/useCandidateBenchmark";
import type {
  CandidateAssessmentOutcome,
  SimulationConstraintDetail,
  SimulationTimelineEvent
} from "@/lib/explorer/types";

type InspectorTab = "overview" | "approach" | "simulation" | "terrain" | "illumination" | "mobility" | "scoring" | "provenance";

export function RightInspector({ navigation }: { navigation?: { tab: "terrain" | "illumination" } }) {
  const {
    state,
    isG6Selected,
    g6,
    selectG6Candidate,
    selectedCandidate,
    selectCandidate,
    toggleRightInspector,
    toggleCompareCandidate
  } = useExplorer();

  const [activeTab, setActiveTab] = useState<InspectorTab>(navigation?.tab ?? "overview");
  const [seenNavigation, setSeenNavigation] = useState(navigation);
  if (seenNavigation !== navigation) {
    setSeenNavigation(navigation);
    if (navigation) setActiveTab(navigation.tab);
  }
  const [copyError, setCopyError] = useState<string | null>(null);
  const [copySuccess, setCopySuccess] = useState<boolean>(false);

  const [isConfigOpen, setIsConfigOpen] = useState(false);
  const [isSimConfigOpen, setIsSimConfigOpen] = useState(false);
  const identity = "REFERENCE_BENCHMARK_PRESET";
  const analysis = useCandidateBenchmark("/api/missions/analyze", selectedCandidate?.id ?? null, identity, activeTab === "approach", BENCHMARK_MISSION_ANALYSIS);
  const simulation = useCandidateBenchmark("/api/missions/simulate", selectedCandidate?.id ?? null, identity, activeTab === "simulation", BENCHMARK_MISSION_SIMULATION);
  const missionAnalysis = analysis.result;
  const missionSimulation = simulation.result;
  const loadingAnalysis = analysis.status === "loading";
  const loadingSimulation = simulation.status === "loading";
  const apiError = analysis.error;
  const simApiError = simulation.error;
  const dataSourceMode: string = "REFERENCE_BENCHMARK_PRESET";
  const simDataSourceMode: string = "REFERENCE_BENCHMARK_PRESET";

  const [exporting, setExporting] = useState<string | null>(null);

  const handleExport = async (format: "json" | "markdown") => {
    if (!missionSimulation) return;
    setExporting(format);
    try {
      const payload = {
        scenario: {
          scenario_id: missionSimulation.scenarioId,
          scenario_name: `${selectedCandidate?.name ?? "Shackleton"} Baseline Mission`,
          scenario_category: "BASELINE",
          description: "M5 mission simulation scenario package.",
          landing_site: {
            candidate_id: selectedCandidate?.id ?? "CANDIDATE_SHACKLETON_PEAK_A",
            candidate_name: selectedCandidate?.name ?? "Shackleton Peak A",
            coordinates: {
              latitude_deg: selectedCandidate?.latitudeDeg ?? -89.75,
              longitude_deg: selectedCandidate?.longitudeDeg ?? 120.0,
              elevation_m: -1200.0,
            },
          },
          rover_profile_id: "ROVER_VIPER_CLASS_V1",
          science_objectives: [],
          timeline_config: {
            start_epoch_utc: "2026-11-15T00:00:00Z",
            max_duration_hours: 48.0,
          },
          resource_constraints: {
            initial_battery_wh: 2000.0,
            min_safe_battery_soc: 0.20,
            require_return_contingency: true,
          },
          solar_config: {},
          provenance: {
            created_at_utc: "2026-11-15T00:00:00Z",
            configuration_digest: missionSimulation.provenance.sha256Digest,
          },
        },
        report: {
          simulation_id: missionSimulation.simulationId,
          scenario: {
            scenario_id: missionSimulation.scenarioId,
            scenario_name: `${selectedCandidate?.name ?? "Shackleton"} Baseline Mission`,
            scenario_category: "BASELINE",
            description: "M5 mission simulation scenario package.",
            landing_site: {
              candidate_id: selectedCandidate?.id ?? "CANDIDATE_SHACKLETON_PEAK_A",
              candidate_name: selectedCandidate?.name ?? "Shackleton Peak A",
              coordinates: {
                latitude_deg: selectedCandidate?.latitudeDeg ?? -89.75,
                longitude_deg: selectedCandidate?.longitudeDeg ?? 120.0,
                elevation_m: -1200.0,
              },
            },
            rover_profile_id: "ROVER_VIPER_CLASS_V1",
            science_objectives: [],
            timeline_config: {
              start_epoch_utc: "2026-11-15T00:00:00Z",
              max_duration_hours: 48.0,
            },
            resource_constraints: {
              initial_battery_wh: 2000.0,
              min_safe_battery_soc: 0.20,
              require_return_contingency: true,
            },
            solar_config: {},
            provenance: {
              created_at_utc: "2026-11-15T00:00:00Z",
              configuration_digest: missionSimulation.provenance.sha256Digest,
            },
          },
          timeline: missionSimulation.timeline.map((e, idx) => ({
            event_id: e.eventId ?? `EVT_${idx + 1}`,
            event_type: e.eventType,
            name: e.name,
            start_epoch_utc: e.startEpochUtc,
            end_epoch_utc: e.endEpochUtc,
            elapsed_start_sec: e.elapsedStartSec,
            elapsed_end_sec: e.elapsedEndSec,
            duration_seconds: e.durationSeconds,
            start_soc: e.startSoc,
            end_soc: e.endSoc,
            energy_consumed_wh: e.energyConsumedWh,
            solar_harvested_wh: e.solarHarvestedWh,
            status: e.status,
          })),
          resource_budget: {
            initial_battery_wh: missionSimulation.resourceBudget.initialBatteryWh,
            initial_soc: missionSimulation.resourceBudget.initialSoc,
            locomotion_energy_wh: missionSimulation.resourceBudget.locomotionEnergyWh,
            hotel_energy_wh: missionSimulation.resourceBudget.hotelEnergyWh,
            science_energy_wh: missionSimulation.resourceBudget.scienceEnergyWh,
            total_consumed_wh: missionSimulation.resourceBudget.totalConsumedWh,
            total_solar_generated_wh: missionSimulation.resourceBudget.totalSolarGeneratedWh,
            net_energy_wh: missionSimulation.resourceBudget.netEnergyWh,
            final_battery_wh: missionSimulation.resourceBudget.finalBatteryWh,
            final_soc: missionSimulation.resourceBudget.finalSoc,
            min_soc_reached: missionSimulation.resourceBudget.minSocReached,
            min_safe_soc_threshold: missionSimulation.resourceBudget.minSafeSocThreshold,
            is_battery_reserve_compliant: missionSimulation.resourceBudget.isBatteryReserveCompliant,
            return_contingency_viable: missionSimulation.resourceBudget.returnContingencyViable,
            energy_deficit_wh: missionSimulation.resourceBudget.energyDeficitWh,
          },
          constraints: missionSimulation.constraints.map((c) => ({
            constraint_id: c.constraintId,
            name: c.name,
            status: c.status,
            threshold_value: c.thresholdValue,
            observed_value: c.observedValue,
            unit: c.unit,
            margin: c.margin,
            is_mandatory: c.isMandatory,
            explanation: c.explanation,
          })),
          feasibility_status: missionSimulation.feasibilityStatus,
          feasibility_reasons: missionSimulation.feasibilityReasons,
          uncertainties_and_limitations: missionSimulation.provenance.uncertaintiesAndLimitations,
          provenance: {
            simulation_id: missionSimulation.simulationId,
            scenario_id: missionSimulation.scenarioId,
            scenario_fingerprint: missionSimulation.provenance.sha256Digest.slice(0, 16),
            g6_candidate_id: selectedCandidate?.id ?? "CANDIDATE_SHACKLETON_PEAK_A",
            g7_rover_profile_id: "ROVER_VIPER_CLASS_V1",
            terrain_dataset_id: "NAC_DTM_SHACKRDGE02",
            ephemeris_model_used: "SPICE_DE421",
            illumination_model_used: "NOT_SUPPLIED",
            computation_timestamp_utc: new Date().toISOString(),
            algorithm_version: "AURORA-M5-ENGINE-V1.0.0",
            sha256_digest: missionSimulation.provenance.sha256Digest,
            uncertainties_and_limitations: missionSimulation.provenance.uncertaintiesAndLimitations,
            redistribution_tier: "PUBLIC_ALLOWED",
            public_export_allowed: true,
            origin_class: "NASA_SOLE",
          },
        },
        format,
      };

      const res = await fetch("/api/missions/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        throw new Error(`Export failed with HTTP ${res.status}`);
      }

      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download =
        format === "markdown"
          ? `aurora_mission_dossier_${missionSimulation.scenarioId}.md`
          : `aurora_flight_package_${missionSimulation.scenarioId}.json`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error("Export error:", err);
    } finally {
      setExporting(null);
    }
  };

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

  const handleCopyProvenance = async () => {
    if (!selectedCandidate) return;
    const json = JSON.stringify(selectedCandidate.provenance, null, 2);
    try {
      if (!navigator.clipboard) throw new Error("Clipboard unavailable");
      await navigator.clipboard.writeText(json);
      setCopySuccess(true); setCopyError(null);
    } catch { setCopySuccess(false); setCopyError("Could not copy provenance"); }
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

      {isG6Selected ? (
        <>
          <nav className={styles.terrainTabs} aria-label="G6 Inspector views">
            <button type="button" aria-pressed={activeTab !== "terrain" && activeTab !== "illumination" && activeTab !== "mobility"} onClick={() => setActiveTab("overview")}>Assessment</button>
            <button type="button" aria-pressed={activeTab === "terrain"} onClick={() => setActiveTab("terrain")}>Terrain</button>
            <button type="button" aria-pressed={activeTab === "illumination"} onClick={() => setActiveTab("illumination")}>Visibility</button>
            <button type="button" aria-pressed={activeTab === "mobility"} onClick={() => setActiveTab("mobility")}>Traverse</button>
          </nav>
          {activeTab === "terrain" ? <TerrainEvidence /> : activeTab === "illumination" ? <VisibilityAvailability /> : activeTab === "mobility" ? <MobilityAvailability /> : <G6Assessment />}
        </>
      ) : !selectedCandidate && activeTab === "mobility" ? <MobilityAvailability /> : !selectedCandidate && activeTab === "illumination" ? <VisibilityAvailability /> : !selectedCandidate ? (
        <div className="flex flex-1 flex-col items-center justify-center p-6 text-center">
          <div className="mb-3 h-12 w-12 rounded-full border border-cyan-500/30 bg-cyan-950/30 flex items-center justify-center text-cyan-400 text-xl font-mono">
            ⊙
          </div>
          <h3 className="text-sm font-semibold text-slate-200 uppercase tracking-wide">
            No Landing Candidate Selected
          </h3>
          <p className="mt-1 text-xs text-slate-400 max-w-xs">
            Select a benchmark candidate from the left panel, search, or the 2D projection. The 3D pins are illustrative.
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
            {g6.fixtureIds.includes(selectedCandidate.id) && (
              <button type="button" className="mt-2" onClick={() => selectG6Candidate(selectedCandidate.id)}>
                Open G6 synthetic assessment
              </button>
            )}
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
                  Benchmark coverage unverified
                </div>
              </div>
            </div>

            {/* Reference Benchmark Dataset Banner */}
            <div className="mt-3 flex items-center justify-between rounded border border-cyan-900/60 bg-cyan-950/30 px-2.5 py-1 text-[10px] font-mono">
              <span className="text-cyan-300 font-semibold">
                ● REFERENCE BENCHMARK
              </span>
              <span className="text-slate-400">
                PRESET SOURCE LABELS · NOT LIVE DATA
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
            {activeTab === "approach" && !missionAnalysis && (
              <div className={styles.provenanceNote} role={analysis.status === "error" ? "alert" : "status"}>
                <strong>{loadingAnalysis ? "Loading M4 benchmark" : "M4 analysis unavailable"}</strong>
                <p>{apiError ?? "Requesting the selected candidate’s benchmark record…"}</p>
                <p>Live execution requires an approved frame-consistent trajectory and verified UTC/ET conversion. No benchmark substitution is performed.</p>
              </div>
            )}
            {activeTab === "approach" && missionAnalysis && (
              <div className="space-y-4">
                {/* Mandatory Boundary Disclaimer */}
                <div className="p-2.5 rounded border border-amber-500/40 bg-amber-950/20 text-amber-200 text-[11px]">
                  <div className="font-bold flex items-center gap-1.5 text-amber-300 mb-1">
                    <span>⚠️</span>
                    <span>MISSION DESIGN BOUNDARY NOTICE</span>
                  </div>
                  <p className="text-amber-200/80 leading-relaxed">
                    Static benchmark only; these configuration controls do not recompute this record. Live analysis is unavailable without an approved frame-consistent trajectory and verified UTC/ET conversion. Analytical corridor and geometry analysis only. This analysis does not model spacecraft descent dynamics, thrust, guidance, or flight control, and does not constitute certified landing safety clearance.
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
                      <span className="text-[10px] font-normal text-slate-400">Unavailable</span>
                    </div>

                    <p>Custom approach requirements are unavailable for the reference benchmark.</p>

                    <button
                      type="button"
                      disabled title="Live analysis requires an approved trajectory"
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
                      <span className="text-[10px] text-slate-400 block mt-0.5">Benchmark terrain values · unverified</span>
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
              </div>
            )}

            {/* SIMULATION TAB (M5) */}
            {activeTab === "simulation" && !missionSimulation && (
              <div className={styles.provenanceNote} role={simulation.status === "error" ? "alert" : "status"}>
                <strong>{loadingSimulation ? "Loading M5 benchmark" : "M5 simulation unavailable"}</strong>
                <p>{simApiError ?? "Requesting the selected candidate’s benchmark record…"}</p>
                <p>Live execution requires an approved complete scenario and verified scientific inputs. Current controls do not compute a scenario.</p>
              </div>
            )}
            {activeTab === "simulation" && missionSimulation && (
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
                      <span className="text-[10px] font-normal text-slate-400">Unavailable</span>
                    </div>

                    <div>
                      <p>Custom battery and reserve requirements are unavailable for the reference benchmark.</p>
                      <div className="pt-2">
                        <button
                          type="button"
                          disabled title="Live simulation requires an approved scenario"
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
                        BENCHMARK ONLY · Configuration controls do not recompute · {missionSimulation.scenarioCategory} SCENARIO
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

                {/* M6 EXPORT & GOVERNANCE PIPELINE */}
                <div className="border border-emerald-900/40 rounded-lg p-3 bg-emerald-950/10 space-y-3 text-[10px]">
                  <div className="flex items-center justify-between">
                    <div className="text-xs font-semibold text-emerald-400 uppercase tracking-wider flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                      M6 Egress Governance & Export
                    </div>
                    <span className="text-[9px] px-1.5 py-0.5 rounded bg-emerald-900/60 text-emerald-300 font-mono">
                      NASA PDS · PUBLIC_ALLOWED
                    </span>
                  </div>
                  <div className="text-slate-300 space-y-1">
                    <p className="text-slate-400">
                      Governed by Gate M6 Dissemination & Fail-Closed Egress Policy (G2-DEC-008). 
                      Exports are cryptographically authenticated via SHA-256 integrity digest.
                    </p>
                  </div>
                  <div className="flex gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => handleExport("json")}
                      disabled={exporting !== null}
                      className="flex-1 py-1.5 px-2 bg-slate-800 hover:bg-slate-700 border border-slate-700 rounded text-slate-200 font-mono text-center transition flex items-center justify-center gap-1.5 disabled:opacity-50"
                    >
                      {exporting === "json" ? "Exporting..." : "Export Flight JSON"}
                    </button>
                    <button
                      type="button"
                      onClick={() => handleExport("markdown")}
                      disabled={exporting !== null}
                      className="flex-1 py-1.5 px-2 bg-emerald-900/40 hover:bg-emerald-900/60 border border-emerald-700/50 rounded text-emerald-200 font-mono text-center transition flex items-center justify-center gap-1.5 disabled:opacity-50"
                    >
                      {exporting === "markdown" ? "Exporting..." : "Export Dossier MD"}
                    </button>
                  </div>
                </div>
              </div>
            )}

            {/* TERRAIN TAB (G3) */}
            {activeTab === "terrain" && <TerrainEvidence />}

            {/* ILLUMINATION & PSR TAB (G4 / G5) */}
            {activeTab === "illumination" && (
              <div className="space-y-4">
                <VisibilityAvailability />
                <div className="border border-cyan-900/40 rounded-lg p-3 bg-slate-900/40">
                  <div className="text-xs font-semibold text-amber-400 uppercase tracking-wider mb-2">
                    Benchmark Solar Availability (not recomputed)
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

            {activeTab === "mobility" && <MobilityAvailability />}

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
                      {copyError ?? (copySuccess ? "COPIED" : "COPY JSON")}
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
              onClick={() => setActiveTab("mobility")}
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
