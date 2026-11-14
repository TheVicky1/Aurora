"use client";

import { useExplorer } from "@/lib/explorer/context";
import { useExplorerPreview } from "@/lib/explorer/useExplorerPreview";
import styles from "./workspace.module.css";

export function MobilityAvailability() {
  const { state } = useExplorer();
  const candidateId = state.selectedCandidateId;
  const { data, retry } = useExplorerPreview(candidateId);
  const route = data?.traverse;
  return (
    <section aria-label="Rover mobility" className={styles.g6Section}>
      <h3>Rover mobility</h3>
      {route ? (
        <>
          <p>Synthetic G7 traverse · Standard Polar Rover</p>
          <svg viewBox="0 0 60 60" className={styles.traverseMap} role="img" aria-label="Synthetic traverse grid">
            <polyline points={route.path.map(([row, col]) => `${col + .5},${row + .5}`).join(" ")} fill="none" stroke="currentColor" strokeWidth="1" />
            {route.waypoints.map(([row, col], i) =>
              <circle key={i} cx={col + .5} cy={row + .5} r="1.5" fill="#f3d19b"><title>{i === 0 ? "Start" : "Goal"}</title></circle>)}
          </svg>
          <dl className={styles.terrainMetrics}>
            <div><dt>Route outcome</dt><dd>{route.status.replaceAll("_", " ")}</dd></div>
            {route.path.length > 1 && <>
              <div><dt>Distance</dt><dd>{route.distance_m.toFixed(1)} m</dd></div>
              <div><dt>Travel time</dt><dd>{(route.duration_s / 60).toFixed(1)} min</dd></div>
              <div><dt>Drive energy</dt><dd>{route.energy_wh.toFixed(1)} Wh</dd></div>
            </>}
          </dl>
        </>
      ) : <p role="status">{!candidateId ? "Select a candidate to check route availability."
        : data === undefined ? "Loading traverse preview…" : "No synthetic traverse is available for this fixture."}</p>}
      {data === null && <button type="button" onClick={retry}>Retry traverse preview</button>}
      <p>Preview waypoints and rover profile are fixed. Live route planning requires approved site terrain.</p>
    </section>
  );
}
