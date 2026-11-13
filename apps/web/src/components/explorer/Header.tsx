"use client";

import { useEffect, useMemo, useState } from "react";
import { useExplorer } from "@/lib/explorer/context";
import { LANDING_CANDIDATES, LUNAR_REGIONS } from "@/lib/explorer/data";

interface HeaderProps {
  onOpenGuidedWizard: () => void;
  onOpenComparisonModal: () => void;
}

export function Header({
  onOpenGuidedWizard,
  onOpenComparisonModal
}: HeaderProps) {
  const {
    state,
    setMode,
    setViewMode,
    selectRegion,
    selectCandidate,
    setSearchQuery
  } = useExplorer();

  const [utcTime, setUtcTime] = useState<string>("00:00:00 UTC");
  const [searchFocused, setSearchFocused] = useState<boolean>(false);
  const [internalQuery, setInternalQuery] = useState<string>("");

  // Live ticking UTC clock
  useEffect(() => {
    const updateTime = () => {
      const now = new Date();
      setUtcTime(
        `${now.toISOString().substring(11, 19)} UTC`
      );
    };
    updateTime();
    const interval = setInterval(updateTime, 1000);
    return () => clearInterval(interval);
  }, []);

  // Filter search results
  const searchResults = useMemo(() => {
    if (!internalQuery.trim()) return [];
    const q = internalQuery.toLowerCase();
    const regions = LUNAR_REGIONS.filter(
      (r) =>
        r.name.toLowerCase().includes(q) ||
        r.features.some((f) => f.toLowerCase().includes(q))
    ).map((r) => ({
      type: "region" as const,
      id: r.id,
      title: r.name,
      subtitle: `Region · Lat ${r.centerLatDeg.toFixed(1)}°`
    }));

    const candidates = LANDING_CANDIDATES.filter(
      (c) =>
        c.name.toLowerCase().includes(q) ||
        c.id.toLowerCase().includes(q)
    ).map((c) => ({
      type: "candidate" as const,
      id: c.id,
      title: c.name,
      subtitle: `Candidate · ${c.outcome} · Lat ${c.latitudeDeg.toFixed(2)}°`
    }));

    return [...regions, ...candidates].slice(0, 6);
  }, [internalQuery]);

  const handleSelectSearchResult = (result: (typeof searchResults)[0]) => {
    if (result.type === "region") {
      selectRegion(result.id);
    } else {
      selectCandidate(result.id);
    }
    setInternalQuery("");
    setSearchFocused(false);
  };

  return (
    <header className="fixed top-0 left-0 right-0 z-40 h-14 border-b border-cyan-950/60 bg-slate-950/85 px-4 backdrop-blur-xl flex items-center justify-between select-none">
      {/* Left: Brand & Telemetry Status */}
      <div className="flex items-center gap-4">
        <a
          href="/"
          className="flex items-center gap-2 group transition hover:opacity-90"
          title="Return to Home"
        >
          <div className="h-8 w-8 rounded-lg bg-gradient-to-br from-cyan-500 to-blue-600 flex items-center justify-center font-mono font-bold text-slate-950 text-base shadow-lg shadow-cyan-500/20">
            A
          </div>
          <div>
            <div className="flex items-center gap-1.5">
              <span className="font-mono text-xs font-bold tracking-wider text-white">
                AURORA EXPLORER
              </span>
              <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-cyan-950/80 text-cyan-300 border border-cyan-800/50">
                G8
              </span>
            </div>
            <div className="flex items-center gap-1.5 text-[9px] font-mono text-cyan-400">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
              <span>BENCHMARK DATASET · LOLA 20M / DE421</span>
            </div>
          </div>
        </a>

        {/* View Mode Switcher */}
        <div className="hidden lg:flex items-center rounded-lg border border-cyan-950/80 bg-slate-900/60 p-0.5 text-xs font-mono">
          <button
            type="button"
            onClick={() => setViewMode("3d_globe")}
            className={`px-2.5 py-1 rounded transition ${
              state.viewMode === "3d_globe"
                ? "bg-cyan-950 text-cyan-300 font-semibold border border-cyan-800/50"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Globe
          </button>
          <button
            type="button"
            onClick={() => setViewMode("3d_terrain")}
            className={`px-2.5 py-1 rounded transition ${
              state.viewMode === "3d_terrain"
                ? "bg-cyan-950 text-cyan-300 font-semibold border border-cyan-800/50"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Terrain Cutout
          </button>
          <button
            type="button"
            onClick={() => setViewMode("2d_map")}
            className={`px-2.5 py-1 rounded transition ${
              state.viewMode === "2d_map"
                ? "bg-cyan-950 text-cyan-300 font-semibold border border-cyan-800/50"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            2D Projection
          </button>
        </div>
      </div>

      {/* Center: Search Bar with Autocomplete */}
      <div className="relative flex-1 max-w-md mx-4">
        <div className="relative">
          <span className="absolute inset-y-0 left-3 flex items-center text-slate-500 font-mono text-xs">
            ⌕
          </span>
          <input
            type="text"
            value={internalQuery}
            onChange={(e) => {
              setInternalQuery(e.target.value);
              setSearchQuery(e.target.value);
            }}
            onFocus={() => setSearchFocused(true)}
            placeholder="Search craters, ridges, landing candidates (e.g. Shackleton, Malapert)..."
            className="w-full rounded-lg border border-cyan-900/40 bg-slate-900/60 py-1.5 pl-8 pr-3 text-xs font-mono text-slate-200 placeholder-slate-500 focus:border-cyan-500/60 focus:bg-slate-900/90 focus:outline-none"
          />
        </div>

        {/* Search Results Dropdown */}
        {searchFocused && searchResults.length > 0 && (
          <div
            className="absolute top-full left-0 right-0 mt-1 rounded-lg border border-cyan-900/60 bg-slate-950/95 shadow-2xl backdrop-blur-md overflow-hidden z-50 text-xs font-mono"
            onMouseLeave={() => setSearchFocused(false)}
          >
            {searchResults.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => handleSelectSearchResult(item)}
                className="w-full text-left px-3 py-2 border-b border-slate-900 hover:bg-cyan-950/40 transition flex items-center justify-between"
              >
                <div>
                  <div className="text-white font-semibold">{item.title}</div>
                  <div className="text-[10px] text-slate-400">{item.subtitle}</div>
                </div>
                <span className="text-[10px] text-cyan-400 uppercase">
                  {item.type}
                </span>
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Right: Mode Switcher, Comparison & UTC Clock */}
      <div className="flex items-center gap-3">
        {/* Comparison Drawer Trigger */}
        <button
          type="button"
          onClick={onOpenComparisonModal}
          className="relative hidden sm:flex items-center gap-1.5 rounded-lg border border-cyan-900/60 bg-slate-900/60 px-3 py-1.5 text-xs font-mono text-slate-300 hover:border-cyan-500/60 hover:text-white transition"
          title="Compare Landing Candidates"
        >
          <span>Compare</span>
          {state.comparisonCandidateIds.length > 0 && (
            <span className="rounded-full bg-cyan-500/20 px-1.5 text-[10px] font-bold text-cyan-300 border border-cyan-500/40">
              {state.comparisonCandidateIds.length}
            </span>
          )}
        </button>

        {/* Guided Walkthrough Launcher */}
        <button
          type="button"
          onClick={onOpenGuidedWizard}
          className="hidden md:flex items-center gap-1.5 rounded-lg border border-blue-500/50 bg-blue-950/40 px-3 py-1.5 text-xs font-mono text-blue-300 hover:bg-blue-900/50 transition font-medium"
        >
          <span>🧭 Guided Workflow</span>
        </button>

        {/* Mode Toggle Pill */}
        <div className="flex items-center rounded-lg border border-cyan-950/80 bg-slate-900/60 p-0.5 text-xs font-mono">
          <button
            type="button"
            onClick={() => setMode("explore")}
            className={`px-2.5 py-1 rounded transition ${
              state.mode === "explore"
                ? "bg-cyan-950 text-cyan-300 font-semibold border border-cyan-800/50"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Explore
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("guided");
              onOpenGuidedWizard();
            }}
            className={`px-2.5 py-1 rounded transition ${
              state.mode === "guided"
                ? "bg-cyan-950 text-cyan-300 font-semibold border border-cyan-800/50"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Guided
          </button>
        </div>

        {/* UTC Clock */}
        <div className="hidden sm:block text-right font-mono text-xs">
          <div className="text-white font-semibold">{utcTime}</div>
          <div className="text-[10px] text-cyan-400/80">SUB-SOLAR 1.54°</div>
        </div>
      </div>
    </header>
  );
}
