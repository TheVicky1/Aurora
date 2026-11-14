"use client";

import { useExplorer } from "@/lib/explorer/context";
import styles from "./workspace.module.css";

export function VisibilityAvailability() {
  const { state } = useExplorer();
  return (
    <section className={styles.g6Section} aria-label="Sun and Earth visibility availability">
      <h3>Visibility analysis unavailable</h3>
      {state.selectedCandidateId && <p>Selected candidate: {state.selectedCandidateId}</p>}
      <dl>
        <div><dt>Sun visibility</dt><dd>Candidate time-series service unavailable</dd></div>
        <div><dt>Earth line of sight</dt><dd>Surface observer time-series service unavailable</dd></div>
      </dl>
      <p>The UTC preview clock changes display time only. Benchmark values and fixed G6 evidence retain their own scope.</p>
    </section>
  );
}
