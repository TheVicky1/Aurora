"use client";

import { useEffect } from "react";
import { useExplorer } from "@/lib/explorer/context";
import type { ScientificLayerId } from "@/lib/explorer/types";

export function BottomBar() {
  const {
    state,
    setEpoch,
    setSimulatingEpoch,
    setLayerState
  } = useExplorer();

  // Epoch playback timer simulation
  useEffect(() => {
    if (!state.isSimulatingEpoch) return;

    const interval = setInterval(() => {
      const current = new Date(state.activeEpochUtc);
      current.setHours(current.getHours() + 6); // Advance 6 hours per tick
      setEpoch(current.toISOString());
    }, 1500);

    return () => clearInterval(interval);
  }, [state.isSimulatingEpoch, state.activeEpochUtc, setEpoch]);

  const stepEpoch = (hours: number) => {
    const current = new Date(state.activeEpochUtc);
    current.setHours(current.getHours() + hours);
    setEpoch(current.toISOString());
  };

  const handleQuickFilter = (preset: "all" | "topography" | "lighting" | "mobility") => {
    if (preset === "all") {
      const layers: ScientificLayerId[] = [
        "elevation",
        "slope",
        "roughness",
        "illumination",
        "shadows",
        "psr",
        "traversability",
        "obstacles",
        "routes"
      ];
      layers.forEach((l) => setLayerState(l, true));
    } else if (preset === "topography") {
      setLayerState("elevation", true);
      setLayerState("slope", true);
      setLayerState("roughness", true);
      setLayerState("illumination", false);
      setLayerState("shadows", false);
      setLayerState("psr", false);
      setLayerState("traversability", false);
      setLayerState("obstacles", false);
      setLayerState("routes", false);
    } else if (preset === "lighting") {
      setLayerState("elevation", false);
      setLayerState("slope", false);
      setLayerState("roughness", false);
      setLayerState("illumination", true);
      setLayerState("shadows", true);
      setLayerState("psr", true);
      setLayerState("traversability", false);
      setLayerState("obstacles", false);
      setLayerState("routes", false);
    } else if (preset === "mobility") {
      setLayerState("elevation", true);
      setLayerState("traversability", true);
      setLayerState("obstacles", true);
      setLayerState("routes", true);
    }
  };

  return (
    <footer className="fixed bottom-0 left-0 right-0 z-30 h-12 border-t border-cyan-950/60 bg-slate-950/90 px-4 backdrop-blur-xl flex items-center justify-between select-none text-xs font-mono">
      {/* Left: Scientific Data Sources & Status Message */}
      <div className="flex items-center gap-3">
        <div className="flex items-center gap-1.5 text-cyan-400">
          <span className="h-2 w-2 rounded-full bg-cyan-400 animate-pulse" />
          <span className="font-semibold uppercase tracking-wider text-[11px]">
            {state.statusMessage}
          </span>
        </div>
        <div className="hidden xl:flex items-center gap-2 text-[10px] text-slate-500 border-l border-slate-800 pl-3">
          <span>CRS: IAU_LUNAR_SOUTH_POLE (METERS)</span>
          <span>•</span>
          <span>SPICE: DE421 / MOON_PA_DE421</span>
          <span>•</span>
          <span>DEM: LOLA 20M</span>
        </div>
      </div>

      {/* Center: Epoch Temporal Simulation Controls */}
      <div className="flex items-center gap-2 bg-slate-900/60 border border-cyan-950/70 rounded-lg px-2 py-1">
        <button
          type="button"
          onClick={() => stepEpoch(-24)}
          className="text-slate-400 hover:text-white px-1.5 py-0.5 rounded hover:bg-slate-800 transition"
          title="Step back 24 hours"
        >
          -24h
        </button>
        <button
          type="button"
          onClick={() => stepEpoch(-6)}
          className="text-slate-400 hover:text-white px-1.5 py-0.5 rounded hover:bg-slate-800 transition"
          title="Step back 6 hours"
        >
          -6h
        </button>

        <button
          type="button"
          onClick={() => setSimulatingEpoch(!state.isSimulatingEpoch)}
          className={`px-2 py-0.5 rounded text-[11px] font-bold border transition ${
            state.isSimulatingEpoch
              ? "border-amber-500/50 bg-amber-950/40 text-amber-300"
              : "border-cyan-500/50 bg-cyan-950/40 text-cyan-300"
          }`}
        >
          {state.isSimulatingEpoch ? "⏸ PAUSE" : "▶ PLAY"}
        </button>

        <button
          type="button"
          onClick={() => stepEpoch(6)}
          className="text-slate-400 hover:text-white px-1.5 py-0.5 rounded hover:bg-slate-800 transition"
          title="Advance 6 hours"
        >
          +6h
        </button>
        <button
          type="button"
          onClick={() => stepEpoch(24)}
          className="text-slate-400 hover:text-white px-1.5 py-0.5 rounded hover:bg-slate-800 transition"
          title="Advance 24 hours"
        >
          +24h
        </button>

        <span className="text-cyan-300 font-bold ml-1 text-[11px]">
          {state.activeEpochUtc.substring(0, 16).replace("T", " ")} UTC
        </span>
      </div>

      {/* Right: Quick Filter Presets */}
      <div className="hidden md:flex items-center gap-1.5">
        <span className="text-[10px] uppercase text-slate-500 mr-1">Filter:</span>
        <button
          type="button"
          onClick={() => handleQuickFilter("all")}
          className="px-2 py-0.5 rounded border border-slate-800 hover:border-cyan-800 hover:text-cyan-300 text-slate-400 transition text-[10px]"
        >
          All Layers
        </button>
        <button
          type="button"
          onClick={() => handleQuickFilter("topography")}
          className="px-2 py-0.5 rounded border border-slate-800 hover:border-cyan-800 hover:text-cyan-300 text-slate-400 transition text-[10px]"
        >
          Topography
        </button>
        <button
          type="button"
          onClick={() => handleQuickFilter("lighting")}
          className="px-2 py-0.5 rounded border border-slate-800 hover:border-cyan-800 hover:text-cyan-300 text-slate-400 transition text-[10px]"
        >
          Illumination & PSR
        </button>
        <button
          type="button"
          onClick={() => handleQuickFilter("mobility")}
          className="px-2 py-0.5 rounded border border-slate-800 hover:border-cyan-800 hover:text-cyan-300 text-slate-400 transition text-[10px]"
        >
          Traverse
        </button>
      </div>
    </footer>
  );
}
