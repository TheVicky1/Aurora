"use client";

import { G6CandidatePicker } from "./G6Assessment";
import styles from "./workspace.module.css";

import { useState, type JSX } from "react";

import { useExplorer } from "@/lib/explorer/context";
import { LAYER_METADATA_CATALOG, LUNAR_REGIONS, ROVER_PROFILES } from "@/lib/explorer/data";
import { formatCoordinate } from "@/lib/explorer/safety";
import type { MissionType, ScientificLayerId } from "@/lib/explorer/types";

export function LeftPanel({ onOpenGuidedWizard, onSelectFixture }: {
  onOpenGuidedWizard: () => void;
  onSelectFixture?: () => void;
}): JSX.Element {
  const {
    state,
    evaluatedCandidates,
    activeRegion,
    selectRegion,
    setMissionType,
    updateConstraints,
    selectRoverProfile,
    toggleLayer,
    toggleLeftPanel,
    setMode
  } = useExplorer();

  const [activeTab, setActiveTab] = useState<"mission" | "constraints" | "rover" | "layers">(
    "mission"
  );

  if (!state.leftPanelOpen) {
    return (
      <button
        onClick={toggleLeftPanel}
        className={styles.reopenMission}
        aria-label="Open mission controls"
        title="Open Aurora Command Panel"
      >
        Mission controls
      </button>
    );
  }

  return (
    <aside id="mission-panel" aria-label="Mission controls" className={styles.missionPanel}>
      {/* Panel Header (Matching Video Reference) */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-cyan-900/50 bg-slate-900/70">
        <div className="flex items-center gap-2">
          <div className="w-2.5 h-2.5 rounded-full bg-emerald-400 animate-pulse" />
          <div>
            <div className="text-xs font-mono font-bold tracking-wider text-slate-100 uppercase">
              Mission control
            </div>
            <div className="text-[10px] font-mono text-emerald-400/90 tracking-tight">
              REFERENCE WORKSPACE · G3–G7
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          {/* Mode Selector Pill */}
          <button
            onClick={() => setMode(state.mode === "explore" ? "guided" : "explore")}
            className="text-[10px] font-mono font-semibold px-2 py-0.5 rounded border border-cyan-700/60 bg-cyan-950/60 hover:bg-cyan-900 text-cyan-300 transition-colors"
            title="Switch between Direct Explore Mode and Step-by-Step Guided Mode"
          >
            {state.mode === "guided" ? "GUIDED ON" : "EXPLORE MODE"}
          </button>

          {/* Minimize Button */}
          <button
            onClick={toggleLeftPanel}
            className="w-6 h-6 rounded flex items-center justify-center text-slate-400 hover:text-slate-100 hover:bg-slate-800 transition-colors text-xs"
            title="Collapse Panel"
          >
            ◀
          </button>
        </div>
      </div>
      <G6CandidatePicker onSelect={onSelectFixture} />

      {/* Overview Stat Cards (Matching Video Reference Dashboard cards) */}
      <div className="p-3 border-b border-cyan-900/40 grid grid-cols-3 gap-2 bg-slate-900/40">
        <div className="p-2 rounded bg-slate-900/80 border border-slate-800 text-center">
          <div className="text-[10px] font-mono text-slate-400">PREVIEW SITES</div>
          <div className="text-base font-mono font-bold text-cyan-400">{evaluatedCandidates.length}</div>
        </div>
        <div className="p-2 rounded bg-slate-900/80 border border-slate-800 text-center">
          <div className="text-[10px] font-mono text-slate-400">PREVIEW PASSED</div>
          <div className="text-base font-mono font-bold text-emerald-400">{evaluatedCandidates.filter(c => c.outcome === "SUITABLE").length}</div>
        </div>
        <div className="p-2 rounded bg-slate-900/80 border border-slate-800 text-center">
          <div className="text-[10px] font-mono text-slate-400">ROUTE LEGS</div>
          <div className="text-base font-mono font-bold text-purple-400" aria-label="Route legs unavailable" title="Unavailable: no explicit candidate-owned route">N/A</div>
        </div>
      </div>

      {/* Navigation Sub-Tabs */}
      <div className="flex border-b border-cyan-900/40 bg-slate-950/90 text-xs font-mono">
        <button
          aria-pressed={activeTab === "mission"}
          onClick={() => setActiveTab("mission")}
          className={`flex-1 py-2 text-center border-b-2 transition-all ${
            activeTab === "mission"
              ? "border-cyan-400 text-cyan-300 font-bold bg-cyan-950/20"
              : "border-transparent text-slate-400 hover:text-slate-200"
          }`}
        >
          MISSION
        </button>
        <button
          aria-pressed={activeTab === "constraints"}
          onClick={() => setActiveTab("constraints")}
          className={`flex-1 py-2 text-center border-b-2 transition-all ${
            activeTab === "constraints"
              ? "border-cyan-400 text-cyan-300 font-bold bg-cyan-950/20"
              : "border-transparent text-slate-400 hover:text-slate-200"
          }`}
        >
          CONSTRAINTS
        </button>
        <button
          aria-pressed={activeTab === "rover"}
          onClick={() => setActiveTab("rover")}
          className={`flex-1 py-2 text-center border-b-2 transition-all ${
            activeTab === "rover"
              ? "border-cyan-400 text-cyan-300 font-bold bg-cyan-950/20"
              : "border-transparent text-slate-400 hover:text-slate-200"
          }`}
        >
          ROVER
        </button>
        <button
          aria-pressed={activeTab === "layers"}
          onClick={() => setActiveTab("layers")}
          className={`flex-1 py-2 text-center border-b-2 transition-all ${
            activeTab === "layers"
              ? "border-cyan-400 text-cyan-300 font-bold bg-cyan-950/20"
              : "border-transparent text-slate-400 hover:text-slate-200"
          }`}
        >
          LAYERS
        </button>
      </div>

      {/* Tab Contents Scrollable Area */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4 text-xs font-mono text-slate-300 custom-scrollbar">
        <p className="text-xs">Benchmark preview. Rover/footprint preferences do not recompute metrics.</p>
        {/* TAB 1: MISSION CONFIGURATION */}
        {activeTab === "mission" && (
          <div className="space-y-4">
            <div>
              <label className="block text-slate-400 uppercase tracking-wider text-[11px] mb-1.5">
                Mission Category
              </label>
              <select
                aria-label="Mission category"
                value={state.missionType}
                onChange={(e) => setMissionType(e.target.value as MissionType)}
                className="w-full bg-slate-900 border border-cyan-800/80 rounded px-3 py-2 text-slate-200 focus:outline-none focus:border-cyan-400"
              >
                <option value="crewed_outpost">Crewed Polar Outpost (Artemis Basecamp)</option>
                <option value="robotic_volatiles">Robotic Volatiles Prospector (VIPER Class)</option>
                <option value="permanent_base">Permanent Lunar Infrastructure Base</option>
                <option value="science_scout">Agile Science Resource Scout</option>
              </select>
            </div>

            <div>
              <label className="block text-slate-400 uppercase tracking-wider text-[11px] mb-1.5">
                Target Lunar Region
              </label>
              <select
                aria-label="Target lunar region"
                value={state.selectedRegionId}
                onChange={(e) => selectRegion(e.target.value)}
                className="w-full bg-slate-900 border border-cyan-800/80 rounded px-3 py-2 text-slate-200 focus:outline-none focus:border-cyan-400"
              >
                {LUNAR_REGIONS.map((region) => (
                  <option key={region.id} value={region.id}>
                    {region.name}
                  </option>
                ))}
              </select>
            </div>

            {/* Region Details Box */}
            <div className="p-3 rounded-lg bg-slate-900/90 border border-cyan-950 space-y-2">
              <div className="font-bold text-cyan-300">{activeRegion.name}</div>
              <p className="text-[11px] text-slate-400 font-sans leading-relaxed">
                {activeRegion.description}
              </p>
              <div className="pt-2 border-t border-slate-800 grid grid-cols-2 gap-2 text-[11px]">
                <div>
                  <span className="text-slate-500">COORDS:</span> {formatCoordinate(activeRegion.centerLatDeg, true)},{" "}
                  {formatCoordinate(activeRegion.centerLonDeg, false)}
                </div>
                <div>
                  <span className="text-slate-500">DATUM:</span> {activeRegion.elevationDatumM}m
                </div>
                <div>
                  <span className="text-slate-500">MEAN SLOPE:</span> {activeRegion.meanSlopeDeg}°
                </div>
                <div>
                  <span className="text-slate-500">MAX SUN:</span>{" "}
                  {Math.round(activeRegion.peakSunFraction * 100)}%
                </div>
              </div>
            </div>

            {/* Key Region Features */}
            <div>
              <div className="text-[11px] text-slate-400 uppercase tracking-wider mb-1">
                Regional Features
              </div>
              <ul className="space-y-1 text-[11px] text-slate-300">
                {activeRegion.features.map((feat, idx) => (
                  <li key={idx} className="flex items-start gap-1.5">
                    <span className="text-cyan-400">•</span>
                    <span>{feat}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}

        {/* TAB 2: LANDING CONSTRAINTS (G6) */}
        {activeTab === "constraints" && (
          <div className="space-y-4">
            <div className="text-[11px] text-slate-400 uppercase tracking-wider">
              Mission requirements
            </div>

            <div>
              <div className="flex justify-between text-[11px] mb-1">
                <span>Max Allowable Slope:</span>
                <span className="text-cyan-400 font-bold">{state.constraints.maxSlopeDeg}°</span>
              </div>
              <input
                aria-label="Maximum allowable slope"
                type="range"
                min="0.5"
                max="25"
                step="0.5"
                value={state.constraints.maxSlopeDeg}
                onChange={(e) => updateConstraints({ maxSlopeDeg: parseFloat(e.target.value) })}
                className="w-full accent-cyan-400 cursor-pointer"
              />
              <span className="text-[10px] text-slate-500">Slopes exceeding threshold force UNSUITABLE</span>
            </div>

            <div>
              <div className="flex justify-between text-[11px] mb-1">
                <span>Max RMS Roughness:</span>
                <span className="text-cyan-400 font-bold">{state.constraints.maxRoughnessM}m</span>
              </div>
              <input
                aria-label="Maximum RMS roughness"
                type="range"
                min="0.1"
                max="0.6"
                step="0.05"
                value={state.constraints.maxRoughnessM}
                onChange={(e) => updateConstraints({ maxRoughnessM: parseFloat(e.target.value) })}
                className="w-full accent-cyan-400 cursor-pointer"
              />
              <span className="text-[10px] text-slate-500">Lander gear boulder clearance envelope</span>
            </div>

            <div>
              <div className="flex justify-between text-[11px] mb-1">
                <span>Min Illumination Fraction:</span>
                <span className="text-cyan-400 font-bold">
                  {Math.round(state.constraints.minIlluminationFraction * 100)}%
                </span>
              </div>
              <input
                aria-label="Minimum illumination fraction"
                type="range"
                min="0.4"
                max="0.95"
                step="0.05"
                value={state.constraints.minIlluminationFraction}
                onChange={(e) => updateConstraints({ minIlluminationFraction: parseFloat(e.target.value) })}
                className="w-full accent-cyan-400 cursor-pointer"
              />
              <span className="text-[10px] text-slate-500">Minimum continuous sunlight window</span>
            </div>

            <div>
              <div className="flex justify-between text-[11px] mb-1">
                <span>Max Darkness Horizon:</span>
                <span className="text-cyan-400 font-bold">
                  {state.constraints.maxContinuousDarknessHours}h
                </span>
              </div>
              <input
                aria-label="Maximum darkness horizon"
                type="range"
                min="12"
                max="72"
                step="2"
                value={state.constraints.maxContinuousDarknessHours}
                onChange={(e) =>
                  updateConstraints({ maxContinuousDarknessHours: parseFloat(e.target.value) })
                }
                className="w-full accent-cyan-400 cursor-pointer"
              />
              <span className="text-[10px] text-slate-500">Survival battery bridge duration</span>
            </div>

            <div className="pt-2 border-t border-slate-800">
              <label className="block text-slate-400 uppercase tracking-wider text-[11px] mb-1.5">
                Footprint Radius: {state.constraints.footprintRadiusM}m
              </label>
              <input
                aria-label="Footprint radius"
                type="range"
                min="100"
                max="1000"
                step="50"
                value={state.constraints.footprintRadiusM}
                onChange={(e) =>
                  updateConstraints({ footprintRadiusM: parseFloat(e.target.value) })
                }
                className="w-full accent-cyan-400 cursor-pointer"
              />
            </div>
          </div>
        )}

        {/* TAB 3: ROVER CONFIGURATION (G7) */}
        {activeTab === "rover" && (
          <div className="space-y-4">
            <div>
              <label className="block text-slate-400 uppercase tracking-wider text-[11px] mb-1.5">
                Active Rover Platform
              </label>
              <select
                aria-label="Active rover platform"
                value={state.roverProfile.id}
                onChange={(e) => selectRoverProfile(e.target.value)}
                className="w-full bg-slate-900 border border-cyan-800/80 rounded px-3 py-2 text-slate-200 focus:outline-none focus:border-cyan-400"
              >
                {ROVER_PROFILES.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="p-3 rounded-lg bg-slate-900/90 border border-cyan-950 space-y-2">
              <div className="font-bold text-cyan-300">{state.roverProfile.name}</div>
              <div className="grid grid-cols-2 gap-2 text-[11px] pt-1">
                <div>
                  <span className="text-slate-500">MASS:</span> {state.roverProfile.massKg} kg
                </div>
                <div>
                  <span className="text-slate-500">MAX INCLINE:</span> {state.roverProfile.maxInclineDeg}°
                </div>
                <div>
                  <span className="text-slate-500">SPEED:</span> {state.roverProfile.nominalSpeedMps} m/s
                </div>
                <div>
                  <span className="text-slate-500">CLEARANCE:</span> {state.roverProfile.clearanceM} m
                </div>
                <div>
                  <span className="text-slate-500">BATTERY:</span> {state.roverProfile.batteryCapacityWh} Wh
                </div>
                <div>
                  <span className="text-slate-500">SAFE RESERVE:</span>{" "}
                  {Math.round(state.roverProfile.minSafeBatterySoc * 100)}%
                </div>
                <div>
                  <span className="text-slate-500">SOLAR AREA:</span> {state.roverProfile.solarPanelAreaM2} m²
                </div>
                <div>
                  <span className="text-slate-500">HOTEL LOAD:</span> {state.roverProfile.basePowerW} W
                </div>
              </div>
            </div>

            <div className="text-[10px] text-slate-400 bg-slate-900/60 p-2.5 rounded border border-slate-800 leading-relaxed font-sans">
              ℹ️ Gate G7 Energy Mechanics: Downhill descent power dissipation is modeled through
              conservative mechanical braking ($P_{`{`}mech{`}`} \ge 0.0$ W) without free battery regeneration.
            </div>
          </div>
        )}

        {/* TAB 4: GLOBAL TELEMETRY LAYERS (Matching Reference Video Switches!) */}
        {activeTab === "layers" && (
          <div className="space-y-2.5">
            <div className="text-[11px] text-slate-400 uppercase tracking-wider mb-2">
              Layer preferences · no live scientific overlays
            </div>

            <p>Preferences only. Scientific overlays are not rendered by this interim visualizer.</p>
            {(Object.keys(LAYER_METADATA_CATALOG) as ScientificLayerId[]).map((layerId) => {
              const meta = LAYER_METADATA_CATALOG[layerId];
              const isActive = state.activeLayers[layerId];

              return (
                <div
                  key={layerId}
                  className="flex items-center justify-between p-2 rounded bg-slate-900/60 hover:bg-slate-900 border border-slate-800/80 transition-colors"
                >
                  <div className="flex-1 pr-2">
                    <div className="flex items-center gap-1.5">
                      <span className="text-[10px] px-1 py-0.2 rounded bg-cyan-950 text-cyan-300 border border-cyan-800/60">
                        {meta.gateSource}
                      </span>
                      <span className="font-semibold text-slate-200 text-[11px]">{meta.name}</span>
                    </div>
                    <div className="text-[10px] text-slate-500 truncate">{meta.description}</div>
                  </div>

                  {/* Toggle Switch (Matching Video Reference) */}
                  <button
                    onClick={() => toggleLayer(layerId)}
                    className={`w-9 h-5 flex items-center rounded-full p-0.5 transition-colors ${
                      isActive ? "bg-cyan-500" : "bg-slate-700"
                    }`}
                    title={`Prefer ${meta.name}`}
                    aria-label={`${meta.name} preference`}
                    aria-pressed={isActive}
                  >
                    <div
                      className={`w-4 h-4 rounded-full bg-white transition-transform ${
                        isActive ? "translate-x-4" : "translate-x-0"
                      }`}
                    />
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Panel Footer */}
      <div className="p-3 border-t border-cyan-900/40 bg-slate-900/80 text-[10px] font-mono text-slate-400 flex justify-between items-center">
        <span>CRS: IAU SOUTH POLE STEREO</span>
        <button
          onClick={() => { setMode("guided"); onOpenGuidedWizard(); }}
          className="text-cyan-400 hover:text-cyan-200 underline"
        >
          Open Guided Setup
        </button>
      </div>
    </aside>
  );
}
