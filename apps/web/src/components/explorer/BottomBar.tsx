"use client";

import { parsePreviewEpochUtc, stepEpochUtc } from "@/lib/explorer/safety";
import styles from "./workspace.module.css";
import { useEffect, useEffectEvent, useState, type FormEvent } from "react";
import { useExplorer } from "@/lib/explorer/context";

import { MAX_PREVIEW_EPOCH_MS, previewEpochMs, previewSpeeds } from "@/lib/explorer/preview-clock";

export function BottomBar({ onOpenVisibility }: { onOpenVisibility: (trigger: HTMLButtonElement) => void }) {
  const {
    state,
    setViewMode,
    setEpoch,
    stepPreviewEpoch,
    previewClock,
    setPreviewSpeed,
    setSimulatingEpoch
  } = useExplorer();

  const [draft, setDraft] = useState<string | null>(null);
  const [invalid, setInvalid] = useState(false);
  const [sampledAt, setSampledAt] = useState(0);
  const epochMs = previewEpochMs(previewClock, sampledAt);
  const epochUtc = new Date(epochMs).toISOString();
  const canAdvance = epochMs < MAX_PREVIEW_EPOCH_MS;
  const updateClockLabel = useEffectEvent(() => {
    const now = performance.now();
    if (previewEpochMs(previewClock, now) >= MAX_PREVIEW_EPOCH_MS) setSimulatingEpoch(false);
    setSampledAt(now);
  });
  useEffect(() => {
    if (!state.isSimulatingEpoch) return;
    const timer = window.setInterval(() => updateClockLabel(), 100);
    return () => window.clearInterval(timer);
  }, [state.isSimulatingEpoch]);

  function applyPreview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const epoch = parsePreviewEpochUtc(draft ?? epochUtc);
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
      <div className={styles.epoch} aria-label="Epoch preview controls" title="UTC preview clock">
        <span>Epoch preview</span>
        <time dateTime={epochUtc}>{epochUtc.replace("T", " ").replace(/(?:\.\d{3})?Z$/, "")} UTC</time>
        <div>
          <button type="button" title="Step back 24 hours" disabled={!stepEpochUtc(epochUtc, -24)} onClick={() => stepPreviewEpoch(-24)}>−24h</button>
          <button type="button" title="Step back 6 hours" disabled={!stepEpochUtc(epochUtc, -6)} onClick={() => stepPreviewEpoch(-6)}>−6h</button>
          <button type="button" disabled={!canAdvance && !state.isSimulatingEpoch} aria-pressed={state.isSimulatingEpoch} onClick={() => setSimulatingEpoch(!state.isSimulatingEpoch)}>{state.isSimulatingEpoch ? "Pause preview" : "Play preview"}</button>
          <button type="button" title="Advance 6 hours" disabled={!stepEpochUtc(epochUtc, 6)} onClick={() => stepPreviewEpoch(6)}>+6h</button>
          <button type="button" title="Advance 24 hours" disabled={!stepEpochUtc(epochUtc, 24)} onClick={() => stepPreviewEpoch(24)}>+24h</button>
        </div>
        <div role="group" aria-label="Preview speed">
          {previewSpeeds.map(speed => (
            <button key={speed} type="button" aria-pressed={previewClock.speed === speed}
              title={`${speed}× demo playback speed`} onClick={() => setPreviewSpeed(speed)}>{speed}×</button>
          ))}
        </div>
      </div>
      <details className={styles.layerPresets}>
        <summary>UTC preview settings</summary>
        <div>
          <p>The globe follows the Moon’s average rotation rate. At 1×, playback advances 6 hours on the preview clock every 1.5 seconds.</p>
          <form onSubmit={applyPreview} aria-label="UTC preview settings">
            <label htmlFor="preview-epoch">Preview epoch (UTC)</label>
            <input id="preview-epoch" value={draft ?? epochUtc} maxLength={24}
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
        <div><p>No overlays for this view.</p></div>
      </details>
      <span className={styles.workspaceStatus} title={state.statusMessage}>{state.statusMessage}</span>
    </footer>
  );
}
