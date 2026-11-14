"use client";

import type { G6ErrorKind } from "@/lib/explorer/g6-client";
import { TerrainEvidence } from "./TerrainEvidence";
import { g6ConstraintRows } from "@/lib/explorer/g6-domain";
import { useExplorer } from "@/lib/explorer/context";
import styles from "./workspace.module.css";

export const errorMessages: Record<G6ErrorKind, string> = {
  cancelled: "Assessment cancelled.",
  timeout: "The G6 request timed out.",
  network: "Could not reach the G6 service.",
  "candidate-unavailable": "This candidate is unavailable for G6 assessment.",
  "service-unavailable": "The simulator could not be reached for G6. Check availability again in a moment.",
  "g6-endpoint-missing": "The simulator is running, but this version does not provide G6.",
  "invalid-input": "G6 rejected the assessment inputs. Review the applied constraints.",
  "invalid-response": "The simulator returned an incompatible G6 response.",
  "http-error": "The G6 service returned an unexpected response."
};

const requirements = {
  max_slope_deg: ["Maximum footprint slope", "deg"],
  max_roughness_m: ["Mean roughness preference", "m"],
  min_illumination_fraction: ["Minimum mean illumination", "fraction"],
  max_continuous_darkness_seconds: ["Maximum continuous darkness", "s"],
  min_terrain_coverage_fraction: ["Minimum terrain coverage", "fraction"],
  min_illumination_coverage_fraction: ["Minimum temporal illumination coverage", "fraction"]
} as const;

export function G6CandidatePicker({ onSelect }: { onSelect?: () => void }) {
  const { g6, state, isG6Selected, selectCandidate, selectG6Candidate } = useExplorer();
  const ids = g6.fixtureIds;
  const selected = state.selectedCandidateId ?? "";
  return (
    <section className={styles.g6Section} aria-label="G6 candidate selection">
      <label>
        <span>Synthetic assessment</span>
        <select
          aria-label="G6 synthetic verification candidate"
          value={isG6Selected && ids.includes(selected) ? selected : ""}
          disabled={ids.length === 0}
          onChange={event => {
            const id = event.target.value;
            if (id) selectG6Candidate(id);
            else selectCandidate(null);
            if (id) onSelect?.();
          }}
        >
          <option value="">Choose a test site</option>
          {ids.map(id => <option key={id} value={id}>{id}</option>)}
        </select>
      </label>
      {g6.discovery.status === "loading" && <p role="status">Checking G6 availability…</p>}
      {g6.discovery.status === "error" && (
        <>
          <p role="status">{errorMessages[g6.discovery.error]}</p>
          <button type="button" onClick={g6.refreshCapabilities}>Check G6 availability again</button>
        </>
      )}
      {g6.evaluation.status === "computed" &&
        <p>Selected fixture hard constraints passed: {g6.evaluation.result.assessment.hard_constraints_passed ? "Yes" : "No"}</p>}
      {g6.discovery.status === "ready" && ids.length === 0 && <p role="status">No G6 fixtures available.</p>}
    </section>
  );
}

export function G6Assessment({ summary = false, showTerrain = false }: { summary?: boolean; showTerrain?: boolean }) {
  const { g6, state, requirements: configuration } = useExplorer();
  const { evaluation, request } = g6;
  const computed = evaluation.status === "computed" ? evaluation.result : null;
  const result = computed?.assessment;
  const evaluated = evaluation.status === "computed" ? evaluation.submitted : null;
  const displayed = evaluated ?? request;
  const provenance = result?.provenance;
  const coverage = (value: number) => `${(value * 100).toFixed(1)}%`;

  return (
    <section className={styles.g6Section} aria-label="G6 synthetic assessment">
      <h3>G6 synthetic verification</h3>
      <p>Server-owned fixtures use fixed evidence. Explorer epoch, footprint, observer height, Earth visibility and rover controls are outside this assessment.</p>
      {state.selectedCandidateId && <p>Candidate <strong>{state.selectedCandidateId}</strong></p>}
      {!request && (
        <div>
          <p role="status">{g6.discovery.status === "loading" ? "Checking G6 availability…"
            : g6.discovery.status === "error" ? errorMessages[g6.discovery.error]
              : "Choose an available test site to run an assessment."}</p>
          {!summary && g6.discovery.status === "error" &&
            <button type="button" onClick={g6.refreshCapabilities}>Retry G6 availability</button>}
        </div>
      )}
      {displayed && (
        <>
          <details>
            <summary>{evaluated ? "Evaluated" : "Applied"} G6 requirements</summary>
            <dl>
              {Object.entries(requirements).map(([key, [label, unit]]) => (
                <div key={key}>
                  <dt>{label}</dt>
                  <dd>{displayed?.requirements[key as keyof typeof requirements]} {unit}</dd>
                </div>
              ))}
            </dl>
          </details>
        </>
      )}
      {request && !summary && (
        <>
          {configuration.dirty && <p role="status">Apply or discard edits in Mission requirements before running G6.</p>}
          {!g6.validRequest && <p role="alert">Review the applied constraints before running G6.</p>}
          <button type="button" disabled={!g6.validRequest || configuration.dirty || evaluation.status === "loading"} onClick={g6.run}>
            {evaluation.status === "error" || evaluation.status === "cancelled" ? "Retry G6 assessment" : "Run G6 assessment"}
          </button>
          {evaluation.status === "loading" && <button type="button" onClick={g6.cancel}>Cancel assessment</button>}
          {evaluation.status === "error" && evaluation.error === "candidate-unavailable" &&
            <button type="button" onClick={g6.refreshCapabilities}>Refresh G6 candidates</button>}
        </>
      )}
      <div role="status" aria-live="polite">
        {evaluation.status === "loading" && "Evaluating synthetic fixture…"}
        {evaluation.status === "cancelled" && "Assessment cancelled."}
        {evaluation.status === "idle" && request && "Awaiting evaluation."}
        {result && <strong>{result.outcome.replaceAll("_", " ")}</strong>}
      </div>
      {evaluation.status === "error" && <p role="alert">{errorMessages[evaluation.error]}</p>}
      {showTerrain && <details><summary>Terrain evidence</summary><TerrainEvidence /></details>}
      {result && computed && provenance && (
        <div className={styles.g6Evidence}>
          <p>{result.explanation_summary}</p>
          <p>Hard constraints: {result.hard_constraints_passed ? "Passed" :
            result.outcome === "INSUFFICIENT_DATA" ? "Undetermined" : "Failed"}</p>
          <p>Suitability score: {result.suitability_score === null ? "Withheld" : `${result.suitability_score} / 100`}</p>
          <p>Terrain coverage: {coverage(result.spatial_coverage_fraction)} · Temporal coverage: {coverage(result.temporal_coverage_fraction)}</p>
          {result.illumination_statistics?.is_spatial_footprint_resolved === false && <p>Spatial illumination across the footprint is unresolved.</p>}
          <ul aria-label="Constraint evidence">
            {g6ConstraintRows(result).map(row => (
              <li key={row.id}>
                <strong>{row.name}</strong> · {row.status} · {row.severity === "MANDATORY" ? "Mandatory" : "Preference warning"}
                <div>Observed {row.measuredValue === null ? "Unknown" : `${row.measuredValue} ${row.units}`} · Threshold {row.thresholdValue} {row.units}</div>
                <div>{row.rationale}</div>
              </li>
            ))}
          </ul>
          <details>
            <summary>Scientific validity and provenance</summary>
            <dl>
              <div><dt>Execution</dt><dd>{computed.execution_status}</dd></div>
              <div><dt>Scientific validity</dt><dd>{computed.scientific_validity}</dd></div>
              <div><dt>Evidence source</dt><dd>{computed.data_source_mode}</dd></div>
              <div><dt>Fixture evidence timestamp (UTC)</dt><dd>{provenance.evaluation_timestamp_utc}</dd></div>
              <div><dt>Terrain dataset and reference system</dt><dd>{provenance.terrain_dataset_id} · {provenance.terrain_crs}</dd></div>
              <div><dt>Simulation reference</dt><dd>{provenance.simulation_reference_id}</dd></div>
              <div><dt>Candidate scientific version and fingerprint</dt><dd>{provenance.candidate_scientific_version} · {provenance.candidate_fingerprint}</dd></div>
              <div><dt>Mission profile, version and fingerprint</dt><dd>{provenance.mission_profile_id} · {provenance.mission_profile_version} · {provenance.mission_profile_fingerprint}</dd></div>
              <div><dt>Assessment engine and scoring model</dt><dd>{provenance.assessment_engine_version} · {provenance.scoring_model_version}</dd></div>
              <div><dt>Calculation method</dt><dd>{provenance.calculation_method}</dd></div>
            </dl>
          </details>
          <ul aria-label="Assessment warnings">
            {[...new Set([...computed.warnings, ...result.conditions_and_caveats])].map(warning => <li key={warning}>{warning}</li>)}
          </ul>
        </div>
      )}
    </section>
  );
}
