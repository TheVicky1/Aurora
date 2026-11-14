"use client";

import { useEffect, useState } from "react";
import type { StakeholderPosture, TradeStudyResult } from "@/lib/explorer/types";

interface M7TradeStudyProps {
  onInspectCandidate?: (candidateId: string) => void;
}

export function M7TradeStudy({ onInspectCandidate }: M7TradeStudyProps) {
  const [posture, setPosture] = useState<StakeholderPosture>("BALANCED_BASELINE");
  const [baselineId, setBaselineId] = useState<string>("CANDIDATE_SHACKLETON_PEAK_A");
  const [studyResult, setStudyResult] = useState<TradeStudyResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState<"json" | "markdown" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const postures: { id: StakeholderPosture; label: string; desc: string }[] = [
    {
      id: "BALANCED_BASELINE",
      label: "Balanced Baseline",
      desc: "Equal 25% allocation across safety, mobility, survival, and science.",
    },
    {
      id: "SAFETY_CONSERVATIVE",
      label: "Safety First",
      desc: "45% landing terrain safety + 30% battery survival reserve.",
    },
    {
      id: "SCIENCE_MAXIMIZED",
      label: "Science Max",
      desc: "55% weight on PSR cold-trap dwell and sampling return.",
    },
    {
      id: "MOBILITY_FOCUSED",
      label: "Mobility Reach",
      desc: "45% weight on rover traversability, distance, and Wh/m efficiency.",
    },
  ];

  useEffect(() => {
    let isCancelled = false;
    async function fetchTradeStudy() {
      setLoading(true);
      setError(null);
      try {
        const res = await fetch("/api/missions/trade-study", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            posture,
            baseline_candidate_id: baselineId,
            format: "json",
          }),
        });
        if (!res.ok) {
          throw new Error(`Trade study evaluation failed (HTTP ${res.status})`);
        }
        const data = await res.json();
        if (!isCancelled) {
          setStudyResult(data);
        }
      } catch (err) {
        if (!isCancelled) {
          setError(err instanceof Error ? err.message : "Failed to load trade study.");
        }
      } finally {
        if (!isCancelled) {
          setLoading(false);
        }
      }
    }

    fetchTradeStudy();
    return () => {
      isCancelled = true;
    };
  }, [posture, baselineId]);

  const handleExport = async (format: "json" | "markdown") => {
    setExporting(format);
    try {
      const res = await fetch("/api/missions/trade-study", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          posture,
          baseline_candidate_id: baselineId,
          format,
        }),
      });
      if (!res.ok) throw new Error("Export failed");

      if (format === "markdown") {
        const text = await res.text();
        const blob = new Blob([text], { type: "text/markdown;charset=utf-8" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `aurora_trade_study_${posture.toLowerCase()}.md`;
        a.click();
        URL.revokeObjectURL(url);
      } else {
        const json = await res.json();
        const blob = new Blob([JSON.stringify(json, null, 2)], { type: "application/json" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `aurora_trade_study_${posture.toLowerCase()}.json`;
        a.click();
        URL.revokeObjectURL(url);
      }
    } catch {
      alert("Trade study export failed. Ensure simulator is connected.");
    } finally {
      setExporting(null);
    }
  };

  return (
    <div className="space-y-6 text-xs text-slate-300">
      {/* Top Banner */}
      <div className="bg-gradient-to-r from-cyan-950/70 via-slate-900 to-indigo-950/70 border border-cyan-500/30 rounded-lg p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 uppercase">
                Gate M7 · Pareto Optimization
              </span>
              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 uppercase">
                M6 Egress Governed
              </span>
            </div>
            <h3 className="text-sm font-bold text-white tracking-wide mt-1">
              Multi-Candidate Trade Study & Decision Package
            </h3>
            <p className="text-[11px] text-slate-400 mt-0.5">
              Rigorous non-dominated Pareto sorting across Landing Safety (G6/M4), Mobility Reach (G7), Thermal Survival (M5), and Science Yield.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={loading || exporting !== null}
              onClick={() => handleExport("markdown")}
              className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-600 font-semibold transition disabled:opacity-50"
            >
              {exporting === "markdown" ? "Exporting…" : "Export Dossier (.md)"}
            </button>
            <button
              type="button"
              disabled={loading || exporting !== null}
              onClick={() => handleExport("json")}
              className="px-3 py-1.5 rounded bg-cyan-950 hover:bg-cyan-900 text-cyan-300 border border-cyan-500/50 font-semibold transition disabled:opacity-50"
            >
              {exporting === "json" ? "Exporting…" : "Export JSON"}
            </button>
          </div>
        </div>
      </div>

      {/* Stakeholder Posture Controls */}
      <div className="bg-slate-900/60 border border-slate-800 rounded-lg p-3">
        <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-2">
          Prioritization Posture (Stakeholder Weights)
        </div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
          {postures.map((p) => {
            const isSelected = posture === p.id;
            return (
              <button
                key={p.id}
                type="button"
                onClick={() => setPosture(p.id)}
                className={`text-left p-2.5 rounded border transition ${
                  isSelected
                    ? "bg-cyan-950/80 border-cyan-500 text-white shadow-md shadow-cyan-950/50"
                    : "bg-slate-900/40 border-slate-800 text-slate-400 hover:border-slate-700 hover:text-slate-200"
                }`}
              >
                <div className="font-bold text-[11px] text-cyan-300 flex items-center justify-between">
                  <span>{p.label}</span>
                  {isSelected && <span className="text-cyan-400">●</span>}
                </div>
                <div className="text-[10px] text-slate-400 mt-1 leading-snug">{p.desc}</div>
              </button>
            );
          })}
        </div>
      </div>

      {loading && (
        <div className="py-8 text-center text-cyan-400 animate-pulse font-mono text-xs">
          Calculating Goldberg non-dominated Pareto frontier across candidate sites…
        </div>
      )}

      {error && (
        <div className="p-4 rounded border border-rose-900/50 bg-rose-950/20 text-rose-300 text-xs">
          {error}
        </div>
      )}

      {studyResult && !loading && (
        <>
          {/* Candidates Pareto Ranking Table */}
          <div className="bg-slate-900/50 border border-slate-800 rounded-lg overflow-hidden">
            <div className="px-4 py-3 bg-slate-900/80 border-b border-slate-800 flex items-center justify-between">
              <span className="font-bold text-slate-200 text-xs uppercase tracking-wide">
                Evaluated Landing Sites · Pareto Ranking
              </span>
              <span className="text-[10px] text-cyan-400 font-mono">
                Top Recommendation: {studyResult.recommended_candidate_id}
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 bg-slate-950/60 text-slate-400 font-mono text-[10px] uppercase">
                    <th className="py-2 px-3">Candidate Site</th>
                    <th className="py-2 px-3 text-center">Pareto Front</th>
                    <th className="py-2 px-3 text-right">Safety</th>
                    <th className="py-2 px-3 text-right">Mobility</th>
                    <th className="py-2 px-3 text-right">Survival</th>
                    <th className="py-2 px-3 text-right">Science</th>
                    <th className="py-2 px-3 text-right">Composite</th>
                    <th className="py-2 px-3 text-center">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-850">
                  {studyResult.candidates.map((c) => {
                    const isOptimal = c.is_pareto_optimal;
                    const isRecommended = c.candidate_id === studyResult.recommended_candidate_id;
                    const isBaseline = c.candidate_id === studyResult.baseline_candidate_id;

                    return (
                      <tr
                        key={c.candidate_id}
                        className={`transition ${
                          isRecommended
                            ? "bg-cyan-950/40"
                            : isBaseline
                            ? "bg-slate-850/30"
                            : "hover:bg-slate-800/30"
                        }`}
                      >
                        <td className="py-2.5 px-3">
                          <div className="font-bold text-slate-100 flex items-center gap-1.5">
                            {c.candidate_name}
                            {isRecommended && (
                              <span className="text-[9px] px-1 py-0.2 rounded bg-cyan-500/20 text-cyan-300 border border-cyan-500/50">
                                Best Pick
                              </span>
                            )}
                            {isBaseline && (
                              <span className="text-[9px] px-1 py-0.2 rounded bg-slate-700 text-slate-300">
                                Baseline
                              </span>
                            )}
                          </div>
                          <div className="text-[10px] text-slate-500 font-mono">{c.candidate_id}</div>
                        </td>

                        <td className="py-2.5 px-3 text-center">
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                              isOptimal
                                ? "bg-amber-500/20 text-amber-300 border border-amber-500/40"
                                : "bg-slate-800 text-slate-400"
                            }`}
                          >
                            {isOptimal ? "★ Front 1" : `Front ${c.pareto_rank}`}
                          </span>
                        </td>

                        <td className="py-2.5 px-3 text-right font-mono text-emerald-400">
                          {c.landing_safety_score.toFixed(1)}
                        </td>
                        <td className="py-2.5 px-3 text-right font-mono text-cyan-400">
                          {c.mobility_efficiency_score.toFixed(1)}
                        </td>
                        <td className="py-2.5 px-3 text-right font-mono text-amber-400">
                          {c.energy_survival_score.toFixed(1)}
                        </td>
                        <td className="py-2.5 px-3 text-right font-mono text-indigo-400">
                          {c.science_return_score.toFixed(1)}
                        </td>

                        <td className="py-2.5 px-3 text-right font-mono font-bold text-white text-xs">
                          {c.composite_utility_score.toFixed(2)}
                        </td>

                        <td className="py-2.5 px-3 text-center">
                          <div className="flex items-center justify-center gap-1.5">
                            {!isBaseline && (
                              <button
                                type="button"
                                onClick={() => setBaselineId(c.candidate_id)}
                                className="text-[10px] px-1.5 py-0.5 rounded border border-slate-700 hover:border-slate-500 text-slate-400 hover:text-slate-200"
                                title="Set as reference baseline for delta trade matrix"
                              >
                                Set Base
                              </button>
                            )}
                            {onInspectCandidate && (
                              <button
                                type="button"
                                onClick={() => onInspectCandidate(c.candidate_id)}
                                className="text-[10px] px-1.5 py-0.5 rounded border border-cyan-800 hover:border-cyan-600 text-cyan-400 hover:text-cyan-200"
                              >
                                View
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Pairwise Delta Trade Matrix */}
          {studyResult.trade_matrix && studyResult.trade_matrix.length > 0 && (
            <div className="bg-slate-900/50 border border-slate-800 rounded-lg overflow-hidden">
              <div className="px-4 py-2.5 bg-slate-900/80 border-b border-slate-800 flex items-center justify-between">
                <span className="font-bold text-slate-200 text-xs uppercase tracking-wide">
                  Pairwise Trade Matrix (Deltas relative to {studyResult.baseline_candidate_id})
                </span>
                <span className="text-[10px] text-slate-400">
                  Direct Trade-Off Accountability
                </span>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-800 bg-slate-950/60 text-slate-400 font-mono text-[10px] uppercase">
                      <th className="py-2 px-3">Candidate Site</th>
                      <th className="py-2 px-3 text-right">Δ Safety</th>
                      <th className="py-2 px-3 text-right">Δ Mobility</th>
                      <th className="py-2 px-3 text-right">Δ Survival</th>
                      <th className="py-2 px-3 text-right">Δ Science</th>
                      <th className="py-2 px-3 text-right">Δ Composite</th>
                      <th className="py-2 px-3 text-right">Marginal Trade (ΔSci / -ΔSafe)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-850">
                    {studyResult.trade_matrix.map((row) => {
                      const isZero = row.candidate_id === studyResult.baseline_candidate_id;
                      return (
                        <tr key={row.candidate_id} className={isZero ? "bg-slate-850/20" : "hover:bg-slate-800/30"}>
                          <td className="py-2 px-3 font-semibold text-slate-200">
                            {row.candidate_name}
                          </td>
                          <td className={`py-2 px-3 text-right font-mono ${row.delta_safety_vs_baseline > 0 ? "text-emerald-400" : row.delta_safety_vs_baseline < 0 ? "text-rose-400" : "text-slate-400"}`}>
                            {row.delta_safety_vs_baseline > 0 ? `+${row.delta_safety_vs_baseline.toFixed(1)}` : row.delta_safety_vs_baseline.toFixed(1)}
                          </td>
                          <td className={`py-2 px-3 text-right font-mono ${row.delta_mobility_vs_baseline > 0 ? "text-emerald-400" : row.delta_mobility_vs_baseline < 0 ? "text-rose-400" : "text-slate-400"}`}>
                            {row.delta_mobility_vs_baseline > 0 ? `+${row.delta_mobility_vs_baseline.toFixed(1)}` : row.delta_mobility_vs_baseline.toFixed(1)}
                          </td>
                          <td className={`py-2 px-3 text-right font-mono ${row.delta_survival_vs_baseline > 0 ? "text-emerald-400" : row.delta_survival_vs_baseline < 0 ? "text-rose-400" : "text-slate-400"}`}>
                            {row.delta_survival_vs_baseline > 0 ? `+${row.delta_survival_vs_baseline.toFixed(1)}` : row.delta_survival_vs_baseline.toFixed(1)}
                          </td>
                          <td className={`py-2 px-3 text-right font-mono ${row.delta_science_vs_baseline > 0 ? "text-emerald-400" : row.delta_science_vs_baseline < 0 ? "text-rose-400" : "text-slate-400"}`}>
                            {row.delta_science_vs_baseline > 0 ? `+${row.delta_science_vs_baseline.toFixed(1)}` : row.delta_science_vs_baseline.toFixed(1)}
                          </td>
                          <td className={`py-2 px-3 text-right font-mono font-bold ${row.composite_utility_delta > 0 ? "text-cyan-300" : row.composite_utility_delta < 0 ? "text-rose-300" : "text-slate-400"}`}>
                            {row.composite_utility_delta > 0 ? `+${row.composite_utility_delta.toFixed(2)}` : row.composite_utility_delta.toFixed(2)}
                          </td>
                          <td className="py-2 px-3 text-right font-mono text-slate-300">
                            {row.marginal_trade_off_ratio != null ? `${row.marginal_trade_off_ratio.toFixed(2)}x` : "—"}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Provenance & Egress Compliance Card */}
          <div className="bg-slate-950/40 border border-slate-800 rounded p-3 text-[11px] text-slate-400 flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="text-slate-500 font-mono">Digest: </span>
              <span className="font-mono text-cyan-400">{studyResult.provenance_digest}</span>
            </div>
            <div className="flex items-center gap-3">
              <span>Tier: <strong className="text-slate-200">{studyResult.redistribution_tier}</strong></span>
              <span>Origin: <strong className="text-slate-200">{studyResult.origin_class}</strong></span>
              <span>Policy: <strong className="text-emerald-400">G2-DEC-008 PASS</strong></span>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
