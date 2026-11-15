"use client";

import { useExplorer } from "@/lib/explorer/context";
import { useExplorerPreview } from "@/lib/explorer/useExplorerPreview";
import styles from "./workspace.module.css";

export function VisibilityAvailability() {
  const { state } = useExplorer();
  const candidateId = state.selectedCandidateId;
  const { data, retry } = useExplorerPreview(candidateId);
  const visibility = data?.visibility;
  return (
    <section className={styles.g6Section} aria-label="Sun and Earth visibility availability">
      <h3>Sun &amp; shadow</h3>
      {visibility ? (
        <>
          <p>Synthetic fixture at {visibility.epoch_utc}</p>
          <dl className={styles.terrainMetrics}>
            <div><dt>Mean Sun visibility</dt><dd>{(visibility.sun_fraction * 100).toFixed(1)}%</dd></div>
            <div><dt>Longest darkness</dt><dd>{(visibility.darkness_seconds / 3600).toFixed(1)} h</dd></div>
            <div><dt>PSR flag in this fixture</dt><dd>{visibility.psr_candidate ? "Present" : "Absent"}</dd></div>
            <div><dt>Footprint illumination</dt><dd>{visibility.spatially_resolved ? "Spatially resolved" : "Spatial variation unresolved"}</dd></div>
          </dl>
        </>
      ) : <p role="status">{!candidateId ? "Choose a site to inspect visibility."
        : data === undefined ? "Loading visibility preview…" : "No visibility preview for this site."}</p>}
      {data === null && <button type="button" onClick={retry}>Retry visibility preview</button>}
      <p>Earth line of sight requires a site-specific time series. The UTC clock controls the viewport preview.</p>
    </section>
  );
}
