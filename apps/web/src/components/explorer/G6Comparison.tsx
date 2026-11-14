"use client";

import { useState } from "react";
import { useExplorer } from "@/lib/explorer/context";
import { comparisonLimit, compareScores, type ComparisonRow } from "@/lib/explorer/g6-comparison";
import { formatMissionDraft, missionFieldKeys, missionFields } from "@/lib/explorer/mission-requirements";
import { useG6Comparison } from "@/lib/explorer/useG6Comparison";
import { g6ConstraintRows } from "@/lib/explorer/g6-domain";
import { errorMessages } from "./G6Assessment";
import styles from "./workspace.module.css";

export function G6Comparison({ enabled, onInspect }: { enabled: boolean; onInspect: () => void }) {
  const { g6, state, requirements, selectG6Candidate } = useExplorer();
  const [selection, setSelection] = useState<string[]>([]);
  const ids = selection.filter(id => g6.fixtureIds.includes(id));
  const comparison = useG6Comparison(ids, state.constraints, g6.capabilities, g6.revision, enabled, requirements.dirty);
  const rows: ComparisonRow[] = ids.map(id => comparison.batch?.rows.get(id) ?? { status: "pending" });
  const scores = compareScores(rows);
  const applied = formatMissionDraft(state.constraints);
  const availability = g6.discovery.status === "error" ? errorMessages[g6.discovery.error]
    : g6.discovery.status === "loading" ? "Checking G6 availability…" : "No G6 fixtures available.";
  return (
    <section className={styles.g6Section} aria-label="G6 synthetic comparison">
      <h3>G6 synthetic verification</h3>
      <p>One set of applied requirements is used for every candidate. The server evaluates fixed fixture evidence. Analysis intervals, Earth visibility, and DEM resolution are unavailable in this API.</p>
      {g6.fixtureIds.length === 0 && <p role="status">{availability}</p>}
      {g6.discovery.status === "error" && <button type="button" onClick={g6.refreshCapabilities}>Refresh G6 availability</button>}
      <fieldset>
        <legend>Select 2–{comparisonLimit} fixtures ({ids.length} selected)</legend>
        {g6.fixtureIds.map(id => (
          <label key={id} className={styles.comparisonChoice}>
            <input type="checkbox" checked={ids.includes(id)}
              disabled={ids.length >= comparisonLimit && !ids.includes(id)}
              onChange={event => {
                const checked = event.target.checked;
                setSelection(checked ? [...ids, id] : ids.filter(item => item !== id));
              }} />
            <span>{id}</span>
          </label>
        ))}
      </fieldset>
      <details>
        <summary>Applied comparison requirements</summary>
        <dl>{missionFieldKeys.map(key => (
          <div key={key}><dt>{missionFields[key].label}</dt><dd>{applied[key]} {missionFields[key].unit}</dd></div>
        ))}</dl>
      </details>
      {requirements.dirty && <p role="status">Apply or discard mission edits before running a comparison.</p>}
      <div className={styles.requirementActions}>
        <button type="button" disabled={!comparison.canRun} onClick={comparison.run}>
          {comparison.batch ? "Run comparison again" : "Run G6 comparison"}
        </button>
        {comparison.batch?.running && <button type="button" onClick={comparison.cancel}>Cancel comparison</button>}
      </div>
      {comparison.batch && (
        <>
          <p role="status">
            {comparison.batch.running ? "Evaluating selected fixtures…" :
              scores.reason === "incomplete" ? "Comparison incomplete. Ordering withheld." :
                scores.reason === "incompatible" ? "Evidence scope or provenance differs. Ordering withheld." :
                  scores.reason === "too-few-eligible" ? "Fewer than two fixtures passed mandatory constraints. Ordering withheld." :
                    "Synthetic fixtures ordered by backend suitability score. Equal scores share a position."}
          </p>
          {scores.ranked.length > 0 && <ol aria-label="Synthetic score ordering">
            {scores.ranked.map(row => <li key={row.id}>Position {row.rank}: {row.id} · {row.score} / 100</li>)}
          </ol>}
          <div className={styles.comparisonGrid}>
            {ids.map((id, index) => (
              <article key={id} aria-label={id} className={styles.comparisonCard}>
                <h4>{id}</h4>
                <CandidateEvidence row={rows[index]} />
                <button type="button" onClick={() => { selectG6Candidate(id); onInspect(); }}>Select fixture in Explorer</button>
              </article>
            ))}
          </div>
        </>
      )}
    </section>
  );
}

function CandidateEvidence({ row }: { row: ComparisonRow }) {
  if (row.status !== "computed") {
    return <p>{row.status === "error" ? errorMessages[row.error] :
      row.status === "cancelled" ? "Evaluation cancelled" : "Awaiting result"}</p>;
  }
  const { assessment, warnings } = row.result;
  const provenance = assessment.provenance;
  return (
    <>
      <p>{assessment.outcome.replaceAll("_", " ")}</p>
      <p>Mandatory constraints: {assessment.hard_constraints_passed ? "Passed" : assessment.outcome === "INSUFFICIENT_DATA" ? "Undetermined" : "Failed"}</p>
      <p>Suitability score: {assessment.suitability_score === null ? "Withheld" : `${assessment.suitability_score} / 100`}</p>
      <ul aria-label="Constraint evidence">{g6ConstraintRows(assessment).map(constraint => (
        <li key={constraint.id}>
          {constraint.name} · {constraint.status} · {constraint.severity === "MANDATORY" ? "Mandatory" : "Preference warning"}
          <div>Observed {constraint.measuredValue === null ? "Unknown" : `${constraint.measuredValue} ${constraint.units}`} · Required {constraint.thresholdValue} {constraint.units}</div>
        </li>
      ))}</ul>
      <details>
        <summary>Evidence and provenance</summary>
        <p>Candidate name: {assessment.candidate_name}</p>
        <p>Scientific validity: {row.result.scientific_validity}</p>
        <p>Fixture evidence timestamp: {provenance.evaluation_timestamp_utc}</p>
        <p>Dataset and CRS: {provenance.terrain_dataset_id} · {provenance.terrain_crs}</p>
        <p>Illumination evidence: {provenance.simulation_reference_id}</p>
        <p>Candidate fingerprint: {provenance.candidate_fingerprint}</p>
        <p>Profile fingerprint: {provenance.mission_profile_fingerprint}</p>
        <p>Assessment method and score model: {provenance.calculation_method} · {provenance.scoring_model_version}</p>
        {assessment.illumination_statistics?.is_spatial_footprint_resolved === false && <p>Spatial illumination across the footprint is unresolved.</p>}
        {[...new Set([...warnings, ...assessment.conditions_and_caveats])].map(warning => <p key={warning}>{warning}</p>)}
      </details>
    </>
  );
}
