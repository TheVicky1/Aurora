"use client";

import { parsePreviewEpochUtc, stepEpochUtc } from "@/lib/explorer/safety";
import styles from "./workspace.module.css";
import { useEffect, useState, type FormEvent } from "react";
import { useExplorer } from "@/lib/explorer/context";

export function BottomBar({ onOpenVisibility }: { onOpenVisibility: (trigger: HTMLButtonElement) => void }) {
  const {
    state,
    setViewMode,
    setEpoch,
    stepPreviewEpoch,
    setSimulatingEpoch
  } = useExplorer();

  const [draft, setDraft] = useState<string | null>(null);
  const [invalid, setInvalid] = useState(false);
  const canAdvance = stepEpochUtc(state.activeEpochUtc, 6) !== null;
  useEffect(() => {
    if (!state.isSimulatingEpoch) return;
    const timer = window.setTimeout(() => {
      if (canAdvance) stepPreviewEpoch(6);
      else setSimulatingEpoch(false);
    }, 1500);
    return () => window.clearTimeout(timer);
  }, [state.isSimulatingEpoch, state.activeEpochUtc, canAdvance, stepPreviewEpoch, setSimulatingEpoch]);

  function applyPreview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const epoch = parsePreviewEpochUtc(draft ?? state.activeEpochUtc);
    if (!epoch) {
      setInvalid(true);
      event.currentTarget.querySelector("input")?.focus();
      return;
    }
    setEpoch(epoch);
    setDraft(null);
    setInvalid(false);
  }

  return (
    <footer className={styles.bottomBar}>
      <div className={styles.viewportModes} aria-label="Viewport mode">
        {([ ["3d_globe", "Globe"], ["3d_terrain", "Terrain Cutout"], ["2d_map", "2D Projection"] ] as const).map(([mode, label]) => (
          <button key={mode} type="button" aria-pressed={state.viewMode === mode} onClick={() => setViewMode(mode)}>{label}</button>
        ))}
      </div>
      <div className={styles.epoch} aria-label="Epoch preview controls" title="Display-only UTC clock. G6 uses a fixed fixture evidence timestamp.">
        <span>Epoch preview</span>
        <time dateTime={state.activeEpochUtc}>{state.activeEpochUtc.replace("T", " ").replace(/(?:\.000)?Z$/, "")} UTC</time>
        <div>
          <button type="button" title="Step back 24 hours" disabled={!stepEpochUtc(state.activeEpochUtc, -24)} onClick={() => stepPreviewEpoch(-24)}>−24h</button>
          <button type="button" title="Step back 6 hours" disabled={!stepEpochUtc(state.activeEpochUtc, -6)} onClick={() => stepPreviewEpoch(-6)}>−6h</button>
          <button type="button" disabled={!canAdvance && !state.isSimulatingEpoch} aria-pressed={state.isSimulatingEpoch} onClick={() => setSimulatingEpoch(!state.isSimulatingEpoch)}>{state.isSimulatingEpoch ? "Pause preview" : "Play preview"}</button>
          <button type="button" title="Advance 6 hours" disabled={!stepEpochUtc(state.activeEpochUtc, 6)} onClick={() => stepPreviewEpoch(6)}>+6h</button>
          <button type="button" title="Advance 24 hours" disabled={!stepEpochUtc(state.activeEpochUtc, 24)} onClick={() => stepPreviewEpoch(24)}>+24h</button>
        </div>
      </div>
      <details className={styles.layerPresets}>
        <summary>UTC preview settings</summary>
        <div>
          <p>Display-only time. Sun and Earth analysis are unavailable.</p>
          <form onSubmit={applyPreview} aria-label="UTC preview settings">
            <label htmlFor="preview-epoch">Preview epoch (UTC)</label>
            <input id="preview-epoch" value={draft ?? state.activeEpochUtc} maxLength={24}
              autoComplete="off" spellCheck={false} aria-invalid={invalid}
              aria-describedby={invalid ? "preview-format preview-error" : "preview-format"}
              onChange={event => { setSimulatingEpoch(false); setDraft(event.target.value); setInvalid(false); }} />
            <small id="preview-format">Use YYYY-MM-DDTHH:mm:ssZ.</small>
            {invalid && <p id="preview-error" role="alert">Enter a valid UTC date and time ending in Z.</p>}
            <button type="submit">Set preview epoch</button>
          </form>
          <button type="button" onClick={event => onOpenVisibility(event.currentTarget)}>Open visibility information</button>
        </div>
      </details>
      <details className={styles.layerPresets}>
        <summary>Scientific overlays</summary>
        <div><p>Unavailable in the current visualizer.</p></div>
      </details>
      <span className={styles.workspaceStatus} title={state.statusMessage}>{state.statusMessage}</span>
    </footer>
  );
}
