"use client";

import { useExplorerPreview } from "@/lib/explorer/useExplorerPreview";
import styles from "./workspace.module.css";

export function TerrainCutout({ candidateId, onOpenTerrain }: {
  candidateId: string | null;
  onOpenTerrain: (trigger: HTMLButtonElement) => void;
}) {
  const { data, error, retry } = useExplorerPreview(candidateId);
  const grid = data?.terrain;
  if (!candidateId || !grid) {
    const message = !candidateId ? "Choose a site to view its terrain."
      : data === undefined ? "Loading terrain preview…"
        : error === "preview_route_missing" ? "Restart the local simulator to load this version’s terrain preview."
          : error === "fixture_not_found" ? "This site has no registered terrain preview."
            : data === null ? "The terrain preview could not be loaded."
          : "This fixture has no elevation grid.";
    return <div className={styles.globeFallback}><p role="status">{message}</p>
      {data === null && error !== "fixture_not_found" && <button type="button" onClick={retry}>Retry terrain preview</button>}
    </div>;
  }

  const heights = grid.flat();
  const low = Math.min(...heights);
  const high = Math.max(...heights);
  const point = (r: number, c: number) =>
    `${250 + (c - r) * 12},${90 + (r + c) * 5 - (grid[r][c] - low) / Math.max(1, high - low) * 56}`;
  return (
    <figure className={styles.cutout}>
      <svg viewBox="0 0 500 310" role="img" aria-label="Synthetic terrain elevation cutout">
        {grid.slice(0, -1).flatMap((row, r) => row.slice(0, -1).map((height, c) => {
          const tone = Math.round(58 + 92 * (height - low) / Math.max(1, high - low));
          return <polygon key={`${r}:${c}`} points={[point(r, c), point(r, c + 1), point(r + 1, c + 1), point(r + 1, c)].join(" ")}
            fill={`rgb(${tone} ${tone} ${tone})`} stroke="#303030" strokeWidth="0.35" />;
        }))}
      </svg>
      <figcaption>{candidateId.startsWith("SYNTHETIC-G6-") ? "Illustrative slope surface" : "Synthetic elevation grid"} · 60 m display sampling · {low.toFixed(1)} to {high.toFixed(1)} m{candidateId.startsWith("SYNTHETIC-G6-") && " · Relative heights, separate from assessment evidence"}</figcaption>
      <button type="button" onClick={event => onOpenTerrain(event.currentTarget)}>Open Terrain Inspector</button>
    </figure>
  );
}
