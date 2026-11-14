"use client";

import { useExplorer } from "@/lib/explorer/context";
import { TRAVERSE_ROUTES } from "@/lib/explorer/data";
import { routeForCandidate } from "@/lib/explorer/safety";
import styles from "./workspace.module.css";

export function MobilityAvailability() {
  const { selectedCandidate, state } = useExplorer();
  const route = routeForCandidate(TRAVERSE_ROUTES, selectedCandidate?.id ?? null);

  return (
    <section aria-label="Rover mobility" className={styles.g6Section}>
      <h3>Rover mobility</h3>
      {state.selectedCandidateId ? (
        <>
          <p>Candidate: {state.selectedCandidateId}</p>
          {!route && <p role="status">Route unavailable: no explicit candidate association in the benchmark route records.</p>}
        </>
      ) : <p role="status">Select a candidate to check route availability.</p>}
      <p>G7 route planning is unavailable. Rover selection previews a profile without recalculating a route.</p>
      {route && (
        <details>
          <summary>Illustrative benchmark route</summary>
          <p>{route.name} · {route.routeId}</p>
          <dl className={styles.terrainMetrics}>
            <div><dt>Preset distance</dt><dd>{route.totalDistanceM} m</dd></div>
            <div><dt>Preset duration</dt><dd>{route.totalDurationSec} s</dd></div>
            <div><dt>Preset energy consumed</dt><dd>{route.totalEnergyConsumedWh} Wh</dd></div>
            <div><dt>Unverified benchmark outcome</dt><dd>{route.feasibilityStatus}</dd></div>
          </dl>
        </details>
      )}
    </section>
  );
}
