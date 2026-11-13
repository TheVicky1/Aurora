"use client";

import styles from "./workspace.module.css";

import { useEffect, useRef, useState } from "react";
import { useExplorer } from "@/lib/explorer/context";
import {
  LANDING_CANDIDATES,
  LUNAR_REGIONS,
  MISSION_TYPE_PRESETS,
  ROVER_PROFILES,
  TRAVERSE_ROUTES
} from "@/lib/explorer/data";
import type { MissionType } from "@/lib/explorer/types";

interface GuidedModeModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export function GuidedModeModal({ isOpen, onClose }: GuidedModeModalProps) {
  const {
    state,
    setMode,
    setMissionType,
    selectRegion,
    updateConstraints,
    selectCandidate,
    selectRoverProfile
  } = useExplorer();

  const [step, setStep] = useState<number>(1);

  const dialogRef = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = dialogRef.current;
    if (isOpen) dialog?.showModal();
    else dialog?.close();
    return () => { dialog?.close(); };
  }, [isOpen]);

  const handleFinish = () => {
    setMode("explore");
    onClose();
  };

  return (
    <dialog ref={dialogRef} className={styles.dialog} aria-labelledby="guided-dialog-title" onCancel={onClose}
      onKeyDown={(event) => {
        if (event.key !== "Tab") return;
        const controls = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(
          'button:not(:disabled), input:not(:disabled), select:not(:disabled), a[href], [tabindex="0"]'
        )).filter((element) => element.getClientRects().length > 0);
        const first = controls[0];
        const last = controls[controls.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
      }}
    >
      <div className={styles.dialogSurface}>
        {/* Modal Top Bar */}
        <div className="flex items-center justify-between border-b border-cyan-950/80 bg-slate-900/60 px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="h-8 w-8 rounded-lg bg-cyan-950 border border-cyan-500/50 flex items-center justify-center text-cyan-300 font-bold">
              🧭
            </div>
            <div>
              <h2 id="guided-dialog-title" className="text-sm font-bold tracking-wider text-white uppercase">
                Guided Lunar Mission Planning
              </h2>
              <div className="text-[10px] text-cyan-400">
                Step {step} of 5 · Structured Science & Engineering Workflow
              </div>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close dialog"
            className="text-slate-400 hover:text-white text-lg p-1"
          >
            ✕
          </button>
        </div>

        {/* Step Progress Tracker */}
        <div className="grid grid-cols-5 border-b border-slate-900 bg-slate-900/40 text-[10px] uppercase font-semibold">
          {[
            { num: 1, label: "Mission Type" },
            { num: 2, label: "Region" },
            { num: 3, label: "Constraints" },
            { num: 4, label: "Landing Sites" },
            { num: 5, label: "Mobility & Traverse" }
          ].map((s) => (
            <button
              key={s.num}
              aria-label={`Step ${s.num}: ${s.label}`}
              aria-current={step === s.num ? "step" : undefined}
              type="button"
              onClick={() => setStep(s.num)}
              className={`py-2 px-1 text-center border-b-2 transition ${
                step === s.num
                  ? "border-cyan-400 text-cyan-300 bg-cyan-950/30"
                  : step > s.num
                  ? "border-emerald-500/60 text-emerald-400"
                  : "border-transparent text-slate-500"
              }`}
            >
              <span className="mr-1">{step > s.num ? "✓" : s.num}.</span>
              <span className="hidden sm:inline">{s.label}</span>
            </button>
          ))}
        </div>

        {/* Modal Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-4">
          {/* STEP 1: Mission Type */}
          {step === 1 && (
            <div className="space-y-4">
              <div>
                <h3 className="text-base font-bold text-white">
                  Step 1: Select Mission Profile
                </h3>
                <p className="mt-1 font-sans text-xs text-slate-400">
                  Choose the operational class for your lunar mission. Each profile configures baseline slope tolerances, darkness allowances, and payload constraints.
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {MISSION_TYPE_PRESETS.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => {
                      setMissionType(m.id as MissionType);
                      updateConstraints(m.recommendedConstraints);
                    }}
                    className={`p-4 rounded-xl border text-left transition ${
                      state.missionType === m.id
                        ? "border-cyan-400 bg-cyan-950/40 shadow-lg shadow-cyan-950/50"
                        : "border-slate-800 bg-slate-900/40 hover:border-slate-700"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-bold text-white">{m.label}</span>
                      {state.missionType === m.id && (
                        <span className="text-xs text-cyan-400">✓ Selected</span>
                      )}
                    </div>
                    <p className="mt-2 font-sans text-xs text-slate-400 leading-relaxed">
                      {m.description}
                    </p>
                    <div className="mt-3 text-[10px] text-cyan-300 font-mono flex flex-wrap gap-2">
                      <span>Max Slope: {m.recommendedConstraints.maxSlopeDeg}°</span>
                      <span>Darkness: {m.recommendedConstraints.maxContinuousDarknessHours}h</span>
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* STEP 2: Region Selection */}
          {step === 2 && (
            <div className="space-y-4">
              <div>
                <h3 className="text-base font-bold text-white">
                  Step 2: Choose Lunar Region of Interest
                </h3>
                <p className="mt-1 font-sans text-xs text-slate-400">
                  Select an area on the lunar surface. High-resolution LOLA 20m digital elevation models and SPICE solar ephemerides are loaded for each region.
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {LUNAR_REGIONS.map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    onClick={() => selectRegion(r.id)}
                    className={`p-4 rounded-xl border text-left transition ${
                      state.selectedRegionId === r.id
                        ? "border-cyan-400 bg-cyan-950/40 shadow-lg shadow-cyan-950/50"
                        : "border-slate-800 bg-slate-900/40 hover:border-slate-700"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-bold text-white">{r.name}</span>
                      {state.selectedRegionId === r.id && (
                        <span className="text-xs text-cyan-400">✓ Selected</span>
                      )}
                    </div>
                    <div className="mt-1 text-[10px] text-cyan-400">
                      Lat {r.centerLatDeg.toFixed(2)}° · Lon {r.centerLonDeg.toFixed(2)}°
                    </div>
                    <p className="mt-2 font-sans text-xs text-slate-400 leading-relaxed">
                      {r.description}
                    </p>
                    <div className="mt-3 flex flex-wrap gap-1">
                      {r.features.map((f, i) => (
                        <span
                          key={i}
                          className="px-1.5 py-0.5 rounded bg-slate-800 text-[9px] text-slate-300"
                        >
                          {f}
                        </span>
                      ))}
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* STEP 3: Hard Constraints */}
          {step === 3 && (
            <div className="space-y-4">
              <div>
                <h3 className="text-base font-bold text-white">
                  Step 3: Define Engineering Hard Constraints
                </h3>
                <p className="mt-1 font-sans text-xs text-slate-400">
                  Aurora enforces a strict two-stage constraint model. Candidates violating any hard constraint fail Stage 1 immediately, and their suitability score is withheld.
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="border border-slate-800 rounded-xl p-4 bg-slate-900/40">
                  <div className="flex justify-between items-center mb-1">
                    <span className="text-xs font-semibold text-white">Max Allowable Slope</span>
                    <span className="text-xs font-bold text-cyan-400">{state.constraints.maxSlopeDeg}°</span>
                  </div>
                  <input
                    aria-label="Guided maximum slope"
                    type="range"
                    min="5"
                    max="30"
                    step="1"
                    value={state.constraints.maxSlopeDeg}
                    onChange={(e) => updateConstraints({ maxSlopeDeg: Number(e.target.value) })}
                    className="w-full accent-cyan-400"
                  />
                  <span className="text-[10px] text-slate-500 font-sans">
                    Lander stability tipping threshold
                  </span>
                </div>

                <div className="border border-slate-800 rounded-xl p-4 bg-slate-900/40">
                  <div className="flex justify-between items-center mb-1">
                    <span className="text-xs font-semibold text-white">Max RMS Roughness</span>
                    <span className="text-xs font-bold text-cyan-400">{state.constraints.maxRoughnessM} m</span>
                  </div>
                  <input
                    aria-label="Guided maximum roughness"
                    type="range"
                    min="0.2"
                    max="2.5"
                    step="0.1"
                    value={state.constraints.maxRoughnessM}
                    onChange={(e) => updateConstraints({ maxRoughnessM: Number(e.target.value) })}
                    className="w-full accent-cyan-400"
                  />
                  <span className="text-[10px] text-slate-500 font-sans">
                    Boulder hazard and leg displacement clearance
                  </span>
                </div>

                <div className="border border-slate-800 rounded-xl p-4 bg-slate-900/40">
                  <div className="flex justify-between items-center mb-1">
                    <span className="text-xs font-semibold text-white">Min Solar Fraction</span>
                    <span className="text-xs font-bold text-cyan-400">
                      {(state.constraints.minIlluminationFraction * 100).toFixed(0)}%
                    </span>
                  </div>
                  <input
                    aria-label="Guided minimum illumination"
                    type="range"
                    min="0.1"
                    max="0.9"
                    step="0.05"
                    value={state.constraints.minIlluminationFraction}
                    onChange={(e) => updateConstraints({ minIlluminationFraction: Number(e.target.value) })}
                    className="w-full accent-cyan-400"
                  />
                  <span className="text-[10px] text-slate-500 font-sans">
                    Minimum solar power availability threshold
                  </span>
                </div>

                <div className="border border-slate-800 rounded-xl p-4 bg-slate-900/40">
                  <div className="flex justify-between items-center mb-1">
                    <span className="text-xs font-semibold text-white">Max Continuous Darkness</span>
                    <span className="text-xs font-bold text-cyan-400">{state.constraints.maxContinuousDarknessHours}h</span>
                  </div>
                  <input
                    aria-label="Guided maximum darkness"
                    type="range"
                    min="12"
                    max="150"
                    step="6"
                    value={state.constraints.maxContinuousDarknessHours}
                    onChange={(e) => updateConstraints({ maxContinuousDarknessHours: Number(e.target.value) })}
                    className="w-full accent-cyan-400"
                  />
                  <span className="text-[10px] text-slate-500 font-sans">
                    Battery survival during occultation periods
                  </span>
                </div>
              </div>
            </div>
          )}

          {/* STEP 4: Candidate Assessment */}
          {step === 4 && (
            <div className="space-y-4">
              <div>
                <h3 className="text-base font-bold text-white">
                  Step 4: Landing Candidates Assessment (Gate G6)
                </h3>
                <p className="mt-1 font-sans text-xs text-slate-400">
                  Select a candidate site within the region to inspect suitability outcomes and constraint verification.
                </p>
              </div>

              <div className="space-y-2">
                {LANDING_CANDIDATES.filter((c) => c.regionId === state.selectedRegionId).map((cand) => (
                  <button
                    key={cand.id}
                    type="button"
                    onClick={() => selectCandidate(cand.id)}
                    className={`w-full p-4 rounded-xl border text-left flex items-center justify-between transition ${
                      state.selectedCandidateId === cand.id
                        ? "border-cyan-400 bg-cyan-950/40 shadow-lg shadow-cyan-950/50"
                        : "border-slate-800 bg-slate-900/40 hover:border-slate-700"
                    }`}
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-bold text-white">{cand.name}</span>
                        <span
                          className={`text-[10px] px-2 py-0.5 rounded font-bold ${
                            cand.outcome === "SUITABLE"
                              ? "bg-emerald-950 text-emerald-300 border border-emerald-500/40"
                              : cand.outcome === "CONDITIONALLY_SUITABLE"
                              ? "bg-amber-950 text-amber-300 border border-amber-500/40"
                              : "bg-rose-950 text-rose-300 border border-rose-500/40"
                          }`}
                        >
                          {cand.outcome}
                        </span>
                      </div>
                      <div className="mt-1 text-xs text-slate-400 font-sans">
                        {cand.explanationSummary}
                      </div>
                    </div>

                    <div className="text-right pl-4">
                      <div className="text-[10px] text-slate-500 uppercase">Suitability</div>
                      <div className="text-lg font-bold">
                        {cand.hardConstraintsPassed && cand.suitabilityScore !== null ? (
                          <span className="text-emerald-300">
                            {(cand.suitabilityScore * 100).toFixed(0)}%
                          </span>
                        ) : (
                          <span className="text-rose-400 text-xs">WITHHELD</span>
                        )}
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* STEP 5: Mobility & Rover */}
          {step === 5 && (
            <div className="space-y-4">
              <div>
                <h3 className="text-base font-bold text-white">
                  Step 5: Surface Mobility & Traverses (Gate G7)
                </h3>
                <p className="mt-1 font-sans text-xs text-slate-400">
                  Select a rover mobility platform. The energy model evaluates battery state of charge (SoC), dissipative braking down slopes, and multi-leg mission schedules.
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                {ROVER_PROFILES.map((rover) => (
                  <button
                    key={rover.id}
                    type="button"
                    onClick={() => selectRoverProfile(rover.id)}
                    className={`p-3 rounded-xl border text-left transition ${
                      state.roverProfile.id === rover.id
                        ? "border-cyan-400 bg-cyan-950/40 shadow-lg shadow-cyan-950/50"
                        : "border-slate-800 bg-slate-900/40 hover:border-slate-700"
                    }`}
                  >
                    <div className="flex justify-between items-center">
                      <span className="text-xs font-bold text-white">{rover.name}</span>
                      {state.roverProfile.id === rover.id && (
                        <span className="text-[10px] text-cyan-400">✓</span>
                      )}
                    </div>
                    <div className="mt-1 text-[10px] text-cyan-400">{rover.category} CLASS</div>
                    <div className="mt-2 text-[10px] text-slate-400 space-y-1">
                      <div>Mass: {rover.massKg} kg</div>
                      <div>Max Slope: {rover.maxInclineDeg}°</div>
                      <div>Battery: {rover.batteryCapacityWh} Wh</div>
                    </div>
                  </button>
                ))}
              </div>

              <div className="mt-4 p-4 rounded-xl border border-cyan-900/40 bg-slate-900/40">
                <div className="text-xs font-semibold text-cyan-400 uppercase tracking-wider mb-2">
                  Planned Traverse Route: {TRAVERSE_ROUTES[0].name}
                </div>
                <div className="grid grid-cols-3 gap-2 text-xs">
                  <div>
                    <span className="text-[10px] text-slate-500">Distance:</span>
                    <div className="font-bold text-white">{TRAVERSE_ROUTES[0].totalDistanceM.toLocaleString()} m</div>
                  </div>
                  <div>
                    <span className="text-[10px] text-slate-500">Duration:</span>
                    <div className="font-bold text-white">{(TRAVERSE_ROUTES[0].totalDurationSec / 3600).toFixed(1)} hrs</div>
                  </div>
                  <div>
                    <span className="text-[10px] text-slate-500">Feasibility:</span>
                    <div className="font-bold text-emerald-400">{TRAVERSE_ROUTES[0].feasibilityStatus}</div>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Modal Bottom Actions */}
        <div className="flex items-center justify-between border-t border-cyan-950/80 bg-slate-900/60 px-6 py-4">
          <button
            type="button"
            disabled={step === 1}
            onClick={() => setStep((s) => Math.max(1, s - 1))}
            className="rounded-lg border border-slate-700 bg-slate-800 px-4 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-700 disabled:opacity-40 transition"
          >
            ← Previous
          </button>

          <div className="text-xs text-slate-500">
            {step} / 5
          </div>

          {step < 5 ? (
            <button
              type="button"
              onClick={() => setStep((s) => Math.min(5, s + 1))}
              className="rounded-lg border border-cyan-500/50 bg-cyan-950/60 px-5 py-2 text-xs font-semibold text-cyan-300 hover:bg-cyan-900/60 transition shadow-lg shadow-cyan-950/30"
            >
              Next Step →
            </button>
          ) : (
            <button
              type="button"
              onClick={handleFinish}
              className="rounded-lg border border-emerald-500/50 bg-emerald-950/80 px-5 py-2 text-xs font-semibold text-emerald-300 hover:bg-emerald-900/80 transition shadow-lg shadow-emerald-950/40"
            >
              Enter Explorer with Plan ✓
            </button>
          )}
        </div>
      </div>
    </dialog>
  );
}
