"use client";

import styles from "./workspace.module.css";

import { useEffect } from "react";
import { useExplorer } from "@/lib/explorer/context";
import type { ScientificLayerId } from "@/lib/explorer/types";

export function BottomBar() {
  const {
    state,
    setViewMode,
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
    <footer className={styles.bottomBar}>
      <div className={styles.viewportModes} aria-label="Viewport mode">
        {([ ["3d_globe", "Globe"], ["3d_terrain", "Terrain Cutout"], ["2d_map", "2D Projection"] ] as const).map(([mode, label]) => (
          <button key={mode} type="button" aria-pressed={state.viewMode === mode} onClick={() => setViewMode(mode)}>{label}</button>
        ))}
      </div>
      <div className={styles.epoch} aria-label="Epoch preview controls">
        <span>Epoch preview</span>
        <time dateTime={state.activeEpochUtc}>{state.activeEpochUtc.substring(0, 16).replace("T", " ")} UTC</time>
        <div>
          <button type="button" title="Step back 24 hours" onClick={() => stepEpoch(-24)}>−24h</button>
          <button type="button" title="Step back 6 hours" onClick={() => stepEpoch(-6)}>−6h</button>
          <button type="button" aria-pressed={state.isSimulatingEpoch} onClick={() => setSimulatingEpoch(!state.isSimulatingEpoch)}>{state.isSimulatingEpoch ? "Pause preview" : "Play preview"}</button>
          <button type="button" title="Advance 6 hours" onClick={() => stepEpoch(6)}>+6h</button>
          <button type="button" title="Advance 24 hours" onClick={() => stepEpoch(24)}>+24h</button>
        </div>
      </div>
      <details className={styles.layerPresets}>
        <summary>Layer preferences</summary>
        <div>
          <p>Stored preferences only; scientific overlays are not rendered.</p>
          {([ ["all", "All layers"], ["topography", "Topography"], ["lighting", "Illumination & PSR"], ["mobility", "Traverse"] ] as const).map(([preset, label]) => (
            <button type="button" key={preset} onClick={() => handleQuickFilter(preset)}>{label}</button>
          ))}
        </div>
      </details>
      <span className={styles.workspaceStatus} title={state.statusMessage}>{state.statusMessage}</span>
    </footer>
  );
}
