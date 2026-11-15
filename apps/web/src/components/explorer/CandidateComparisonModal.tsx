"use client";

import { AppliedBenchmarkRequirements } from "./MissionRequirements";
import { G6Comparison } from "./G6Comparison";
import { G6Assessment } from "./G6Assessment";
import { M7TradeStudy } from "./M7TradeStudy";
import styles from "./workspace.module.css";

import { useEffect, useRef, useState } from "react";
import { MapAssessmentControls, MapSiteAssessment } from "./MapAssessment";
import { useExplorer } from "@/lib/explorer/context";
import { LANDING_CANDIDATES } from "@/lib/explorer/data";

interface CandidateComparisonModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export function CandidateComparisonModal({
  isOpen,
  onClose
}: CandidateComparisonModalProps) {
  const {
    state,
    isG6Selected,
    comparisonCandidates,
    toggleCompareCandidate,
    selectCandidate
  } = useExplorer();

  const [activeTab, setActiveTab] = useState<"sites" | "benchmark" | "g6" | "m7">("sites");
  const showG6 = activeTab === "g6";
  const dialogRef = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = dialogRef.current;
    if (isOpen) dialog?.showModal();
    else dialog?.close();
    return () => { dialog?.close(); };
  }, [isOpen]);

  const dialogTitle =
    activeTab === "sites" ? "Map site comparison" : activeTab === "g6"
      ? "Test site comparison"
      : activeTab === "m7"
      ? "Mission trade-offs"
      : "Reference site comparison";

  return (
    <dialog ref={dialogRef} className={styles.dialog} aria-labelledby="comparison-dialog-title" onCancel={onClose}
      onKeyDown={(event) => {
        if (event.key !== "Tab") return;
        const controls = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(
          'button:not(:disabled), input:not(:disabled), select:not(:disabled), summary, a[href], [tabindex="0"]'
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
              ⇄
            </div>
            <div>
              <h2 id="comparison-dialog-title" className="text-sm font-bold tracking-wider text-white uppercase">
                {dialogTitle}
              </h2>
              {activeTab === "benchmark" && (
                <div className="text-[10px] text-cyan-400">
                  Comparing {comparisonCandidates.length} Selected Sites Across Topography, Illumination & Provenance
                </div>
              )}
              {activeTab === "m7" && (
                <div className="text-[10px] text-emerald-400">
                  Compare competing mission priorities
                </div>
              )}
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

        <nav className={styles.terrainTabs} aria-label="Comparison evidence source">
          <button type="button" aria-pressed={activeTab === "sites"} onClick={() => setActiveTab("sites")}>Map site scores</button>
          <button type="button" aria-pressed={activeTab === "benchmark"} onClick={() => setActiveTab("benchmark")}>Benchmark preview</button>
          <button type="button" aria-pressed={activeTab === "g6"} onClick={() => setActiveTab("g6")}>Test sites</button>
          <button type="button" aria-pressed={activeTab === "m7"} onClick={() => setActiveTab("m7")}>Mission trade-offs</button>
        </nav>

        {activeTab === "sites" && (
          <section className={styles.comparisonScroll} aria-label="Backend map site comparison">
            <MapAssessmentControls />
            <fieldset>
              <legend>Sites to compare</legend>
              {LANDING_CANDIDATES.map(site => (
                <label className={styles.comparisonChoice} key={site.id}>
                  <input type="checkbox" checked={state.comparisonCandidateIds.includes(site.id)} onChange={() => toggleCompareCandidate(site.id)} />
                  {site.name}
                </label>
              ))}
            </fieldset>
            <div className={styles.comparisonGrid}>
              {comparisonCandidates.map(site => (
                <article className={styles.comparisonCard} key={site.id} aria-label={site.name}>
                  <h4>{site.name}</h4>
                  <MapSiteAssessment id={site.id} />
                </article>
              ))}
            </div>
          </section>
        )}

        {activeTab === "m7" && (
          <div className="flex-1 overflow-auto p-6">
            <M7TradeStudy
              onInspectCandidate={(cid) => {
                selectCandidate(cid);
                onClose();
              }}
            />
          </div>
        )}

        <div className={styles.comparisonScroll} hidden={activeTab !== "g6"}>
          <G6Comparison enabled={isOpen && showG6} onInspect={onClose} />
        </div>
        {activeTab === "benchmark" && <>
        {isG6Selected && <G6Assessment summary />}

      {/* Candidate Selector Bar */}
        <div className="border-b border-slate-900 bg-slate-900/40 p-3 flex items-center gap-2 overflow-x-auto text-xs">
          <span className="text-[10px] text-slate-400 uppercase mr-1">Available Candidates:</span>
          {LANDING_CANDIDATES.map((cand) => {
            const isSelected = state.comparisonCandidateIds.includes(cand.id);
            return (
              <button
                key={cand.id}
                type="button"
                onClick={() => toggleCompareCandidate(cand.id)}
                className={`px-2.5 py-1 rounded border text-xs whitespace-nowrap transition ${
                  isSelected
                    ? "border-cyan-500 bg-cyan-950/60 text-cyan-300 font-semibold"
                    : "border-slate-800 bg-slate-900/50 text-slate-400 hover:text-slate-200"
                }`}
              >
                {isSelected ? "✓ " : "+ "} {cand.name}
              </button>
            );
          })}
        </div>

        <AppliedBenchmarkRequirements />
        {/* Comparison Table */}
        <div className="flex-1 overflow-auto p-6">
          {comparisonCandidates.length === 0 ? (
            <div className="text-center py-12 text-slate-400 text-xs">
              No candidates selected for comparison. Add 2 or more candidates using the buttons above.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-xs">
                <thead>
                  <tr className="border-b border-slate-800 text-left">
                    <th className="py-3 px-4 text-slate-400 font-normal w-48">Criteria</th>
                    {comparisonCandidates.map((cand) => (
                      <th key={cand.id} className="py-3 px-4 min-w-[200px]">
                        <div className="text-white font-bold text-sm">{cand.name}</div>
                        <div className="text-[10px] text-cyan-400 font-mono mt-0.5">
                          {cand.id}
                        </div>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {/* Outcome */}
                  <tr>
                    <td className="py-2.5 px-4 text-slate-400">Assessment Outcome</td>
                    {comparisonCandidates.map((cand) => (
                      <td key={cand.id} className="py-2.5 px-4">
                        <span
                          className={`inline-block px-2 py-0.5 rounded text-[10px] font-bold ${
                            cand.outcome === "SUITABLE"
                              ? "bg-emerald-950 text-emerald-300 border border-emerald-500/40"
                              : cand.outcome === "CONDITIONALLY_SUITABLE"
                              ? "bg-amber-950 text-amber-300 border border-amber-500/40"
                              : "bg-rose-950 text-rose-300 border border-rose-500/40"
                          }`}
                        >
                          {cand.outcome}
                        </span>
                      </td>
                    ))}
                  </tr>

                  {/* Suitability Score */}
                  <tr>
                    <td className="py-2.5 px-4 text-slate-400">Suitability Score</td>
                    {comparisonCandidates.map((cand) => (
                      <td key={cand.id} className="py-2.5 px-4">
                        {cand.hardConstraintsPassed && cand.suitabilityScore !== null ? (
                          <span className="text-base font-bold text-emerald-300">
                            {(cand.suitabilityScore * 100).toFixed(1)} / 100
                          </span>
                        ) : (
                          <span className="text-xs font-semibold text-rose-400">
                            WITHHELD (HARD CONSTRAINT FAILED)
                          </span>
                        )}
                      </td>
                    ))}
                  </tr>

                  {/* Hard Constraints */}
                  <tr>
                    <td className="py-2.5 px-4 text-slate-400">Hard Constraints Gate</td>
                    {comparisonCandidates.map((cand) => (
                      <td key={cand.id} className="py-2.5 px-4">
                        <span
                          className={`font-semibold ${
                            cand.hardConstraintsPassed ? "text-emerald-400" : "text-rose-400"
                          }`}
                        >
                          {cand.hardConstraintsPassed ? "ALL PASSED" : "FAILED"}
                        </span>
                      </td>
                    ))}
                  </tr>

                  {/* Coordinates */}
                  <tr>
                    <td className="py-2.5 px-4 text-slate-400">Coordinates</td>
                    {comparisonCandidates.map((cand) => (
                      <td key={cand.id} className="py-2.5 px-4 text-slate-300 font-mono text-[11px]">
                        {cand.latitudeDeg.toFixed(2)}° S, {cand.longitudeDeg.toFixed(2)}° E
                      </td>
                    ))}
                  </tr>

                  {/* Slope */}
                  <tr>
                    <td className="py-2.5 px-4 text-slate-400">Mean / Max Slope</td>
                    {comparisonCandidates.map((cand) => (
                      <td key={cand.id} className="py-2.5 px-4 text-slate-200">
                        {cand.terrainStats.meanSlopeDeg.toFixed(1)}° / {cand.terrainStats.maxSlopeDeg.toFixed(1)}°
                      </td>
                    ))}
                  </tr>

                  {/* Roughness */}
                  <tr>
                    <td className="py-2.5 px-4 text-slate-400">RMS Roughness</td>
                    {comparisonCandidates.map((cand) => (
                      <td key={cand.id} className="py-2.5 px-4 text-slate-200">
                        {cand.terrainStats.rmsRoughnessM.toFixed(2)} m
                      </td>
                    ))}
                  </tr>

                  {/* Solar Availability */}
                  <tr>
                    <td className="py-2.5 px-4 text-slate-400">Sun Visibility</td>
                    {comparisonCandidates.map((cand) => (
                      <td key={cand.id} className="py-2.5 px-4 text-amber-300 font-bold">
                        {(cand.illuminationStats.sunVisibilityFraction * 100).toFixed(1)}%
                      </td>
                    ))}
                  </tr>

                  {/* Continuous Darkness */}
                  <tr>
                    <td className="py-2.5 px-4 text-slate-400">Max Continuous Darkness</td>
                    {comparisonCandidates.map((cand) => (
                      <td key={cand.id} className="py-2.5 px-4 text-slate-200">
                        {cand.illuminationStats.maxContinuousDarknessHours} hrs
                      </td>
                    ))}
                  </tr>

                  {/* PSR Area */}
                  <tr>
                    <td className="py-2.5 px-4 text-slate-400">Permanent Shadow (PSR)</td>
                    {comparisonCandidates.map((cand) => (
                      <td key={cand.id} className="py-2.5 px-4 text-purple-300">
                        {(cand.illuminationStats.persistentShadowFraction * 100).toFixed(1)}%
                      </td>
                    ))}
                  </tr>

                  {/* Provenance Digest */}
                  <tr>
                    <td className="py-2.5 px-4 text-slate-400">Scientific SHA-256 Digest</td>
                    {comparisonCandidates.map((cand) => (
                      <td key={cand.id} className="py-2.5 px-4 text-[10px] text-cyan-400/80 font-mono break-all">
                        {cand.provenance.sha256Digest.startsWith("BENCHMARK")
                          ? "UNVERIFIED_BENCHMARK_PRESET"
                          : `${cand.provenance.sha256Digest.substring(0, 16)}...`}
                      </td>
                    ))}
                  </tr>

                  {/* Actions */}
                  <tr>
                    <td className="py-3 px-4 text-slate-400">Select Primary Site</td>
                    {comparisonCandidates.map((cand) => (
                      <td key={cand.id} className="py-3 px-4">
                        <button
                          type="button"
                          onClick={() => {
                            selectCandidate(cand.id);
                            onClose();
                          }}
                          className="rounded border border-cyan-500/50 bg-cyan-950/60 px-3 py-1.5 text-xs text-cyan-300 hover:bg-cyan-900/60 transition"
                        >
                          Select Site →
                        </button>
                      </td>
                    ))}
                  </tr>
                </tbody>
              </table>
            </div>
          )}
        </div>

        </>}

        {/* Modal Bottom Actions */}
        <div className="flex items-center justify-end border-t border-cyan-950/80 bg-slate-900/60 px-6 py-3">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-700 bg-slate-800 px-4 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-700 transition"
          >
            Close Matrix
          </button>
        </div>
      </div>
    </dialog>
  );
}
