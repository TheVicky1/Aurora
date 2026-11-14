"use client";

import { stepEpochUtc } from "@/lib/explorer/safety";
import styles from "./workspace.module.css";
import { useEffect } from "react";
import { useExplorer } from "@/lib/explorer/context";

export function BottomBar() {
  const {
    state,
    setViewMode,
    setEpoch,
    setSimulatingEpoch
  } = useExplorer();

  // Epoch playback timer simulation
  useEffect(() => {
    if (!state.isSimulatingEpoch) return;

    const interval = setInterval(() => {
      setEpoch(stepEpochUtc(state.activeEpochUtc, 6));
    }, 1500);

    return () => clearInterval(interval);
  }, [state.isSimulatingEpoch, state.activeEpochUtc, setEpoch]);

  const stepEpoch = (hours: number) => {
    setEpoch(stepEpochUtc(state.activeEpochUtc, hours));
  };

  return (
    <footer className={styles.bottomBar}>
      <div className={styles.viewportModes} aria-label="Viewport mode">
        {([ ["3d_globe", "Globe"], ["3d_terrain", "Terrain Cutout"], ["2d_map", "2D Projection"] ] as const).map(([mode, label]) => (
          <button key={mode} type="button" aria-pressed={state.viewMode === mode} onClick={() => setViewMode(mode)}>{label}</button>
        ))}
      </div>
      <div className={styles.epoch} aria-label="Epoch preview controls" title="Display-only UTC clock. G6 uses a fixed fixture evidence timestamp.">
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
        <summary>Scientific overlays</summary>
        <div><p>Unavailable in the current visualizer.</p></div>
      </details>
      <span className={styles.workspaceStatus} title={state.statusMessage}>{state.statusMessage}</span>
    </footer>
  );
}
