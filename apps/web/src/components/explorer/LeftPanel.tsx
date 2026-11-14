"use client";

import { MissionRequirements, MissionTemplate } from "./MissionRequirements";
import { G6CandidatePicker } from "./G6Assessment";
import styles from "./workspace.module.css";

import { useEffect, useState, type JSX } from "react";

import { useExplorer } from "@/lib/explorer/context";
import { LAYER_METADATA_CATALOG, LUNAR_REGIONS, ROVER_PROFILES } from "@/lib/explorer/data";
import { formatCoordinate } from "@/lib/explorer/safety";
import type { MissionType, ScientificLayerId } from "@/lib/explorer/types";

export function LeftPanel({ onOpenGuidedWizard, onSelectFixture, onReviewAssessment, requirementsNavigation = 0 }: {
  onOpenGuidedWizard: () => void;
  onSelectFixture?: () => void;
  requirementsNavigation?: number;
  onReviewAssessment?: (trigger: HTMLButtonElement) => void;
}): JSX.Element {
  const {
    state,
    activeRegion,
    selectRegion,
    setMissionType,
    selectRoverProfile,
    toggleLeftPanel
  } = useExplorer();

  const [activeTab, setActiveTab] = useState<"mission" | "constraints" | "rover" | "layers">(
    "mission"
  );

  useEffect(() => {
    if (requirementsNavigation) {
      setActiveTab("constraints");
      document.getElementById("explorer-requirements-tab")?.focus();
    }
  }, [requirementsNavigation]);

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
      <div className={styles.missionHeading}>
        <h2>Plan a mission</h2>
        <button type="button" onClick={toggleLeftPanel} title="Collapse Panel" aria-label="Collapse Panel">◀</button>
      </div>
      <nav className={styles.missionTabs} aria-label="Mission settings">
        <button
          aria-pressed={activeTab === "mission"}
          onClick={() => setActiveTab("mission")}
          className={`flex-1 py-2 text-center border-b-2 transition-all ${
            activeTab === "mission"
              ? "border-cyan-400 text-cyan-300 font-bold bg-cyan-950/20"
              : "border-transparent text-slate-400 hover:text-slate-200"
          }`}
        >
          Mission
        </button>
        <button
          id="explorer-requirements-tab"
          aria-pressed={activeTab === "constraints"}
          onClick={() => setActiveTab("constraints")}
          className={`flex-1 py-2 text-center border-b-2 transition-all ${
            activeTab === "constraints"
              ? "border-cyan-400 text-cyan-300 font-bold bg-cyan-950/20"
              : "border-transparent text-slate-400 hover:text-slate-200"
          }`}
        >
          Constraints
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
          Rover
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
          Layers
        </button>
      </nav>

      <G6CandidatePicker onSelect={onSelectFixture} />
      {/* Tab Contents Scrollable Area */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4 text-xs font-mono text-slate-300 custom-scrollbar">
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
                <option value="crewed_outpost">Crewed polar outpost</option>
                <option value="robotic_volatiles">Robotic prospecting</option>
                <option value="permanent_base">Permanent lunar base</option>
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

            <MissionTemplate />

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

        {activeTab === "constraints" && <MissionRequirements onReview={onReviewAssessment} />}

        {/* TAB 3: ROVER CONFIGURATION (G7) */}
        {activeTab === "rover" && (
          <div className="space-y-4">
            <div>
              <label className="block text-slate-400 uppercase tracking-wider text-[11px] mb-1.5">
                Rover profile preview
              </label>
              <select
                aria-label="Rover profile preview"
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

            <p>Profile preview only. G7 route planning is unavailable.</p>
          </div>
        )}

        {/* TAB 4: GLOBAL TELEMETRY LAYERS (Matching Reference Video Switches!) */}
        {activeTab === "layers" && (
          <div className="space-y-2.5">
            <div className="text-[11px] text-slate-400 uppercase tracking-wider mb-2">
              Scientific overlays unavailable
            </div>

            <p>The current lunar visualizer has no scientific overlay support.</p>
            {(Object.keys(LAYER_METADATA_CATALOG) as ScientificLayerId[]).map((layerId) => {
              const meta = LAYER_METADATA_CATALOG[layerId];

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

                  <span className="text-slate-400">Unavailable</span>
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
          onClick={onOpenGuidedWizard}
          className="text-cyan-400 hover:text-cyan-200 underline"
        >
          Open Guided Setup
        </button>
      </div>
    </aside>
  );
}
