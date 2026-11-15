"use client";

import type { G6ErrorKind } from "@/lib/explorer/g6-client";
import { G6ResultSummary } from "./G6ResultSummary";
import { TerrainEvidence } from "./TerrainEvidence";
import { g6ConstraintRows } from "@/lib/explorer/g6-domain";
import { testSiteName } from "@/lib/explorer/data";
import { useExplorer } from "@/lib/explorer/context";
import styles from "./workspace.module.css";

export const errorMessages: Record<G6ErrorKind, string> = {
  cancelled: "Assessment cancelled.",
  timeout: "The assessment took too long. Try again.",
  network: "Could not connect. Try again.",
  "candidate-unavailable": "Choose another test site.",
  "service-unavailable": "Could not connect. Try again.",
  "g6-endpoint-missing": "This simulator cannot run assessments.",
  "invalid-input": "Review your mission requirements and try again.",
  "invalid-response": "Could not read the assessment result.",
  "http-error": "Could not complete the assessment. Try again."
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
    <section className={styles.g6Section} aria-label="Test site selection">
      <label>
        <span>Synthetic assessment</span>
        <select
          aria-label="Test site"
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
          {ids.map(id => <option key={id} value={id}>{testSiteName(id)}</option>)}
        </select>
      </label>
      {g6.discovery.status === "loading" && <p role="status">Loading test sites…</p>}
      {g6.discovery.status === "error" && (
        <>
          <p role="status">{errorMessages[g6.discovery.error]}</p>
          <button type="button" onClick={g6.refreshCapabilities}>Retry loading test sites</button>
        </>
      )}
      {g6.evaluation.status === "computed" &&
        <p>Selected fixture hard constraints passed: {g6.evaluation.result.assessment.hard_constraints_passed ? "Yes" : "No"}</p>}
      {g6.discovery.status === "ready" && ids.length === 0 && <p role="status">No test sites found.</p>}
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

  return (
    <section className={styles.g6Section} aria-label="Synthetic site assessment">
      <h3>Synthetic site assessment</h3>
      <details>
        <summary>What this assessment uses</summary>
        <p>Uses fixed synthetic data and your applied mission requirements.</p>
      </details>
      {state.selectedCandidateId && <p>Candidate <strong>{testSiteName(state.selectedCandidateId)}</strong></p>}
      {!request && (
        <div>
          <p role="status">{g6.discovery.status === "loading" ? "Loading test sites…"
            : g6.discovery.status === "error" ? errorMessages[g6.discovery.error]
              : "Choose an available test site to run an assessment."}</p>
          {!summary && g6.discovery.status === "error" &&
            <button type="button" onClick={g6.refreshCapabilities}>Retry loading test sites</button>}
        </div>
      )}
      {displayed && (
        <>
          <details>
            <summary>{evaluated ? "Evaluated" : "Applied"} requirements</summary>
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
          {configuration.dirty && <p role="status">Apply or discard edits before running the assessment.</p>}
          {!g6.validRequest && <p role="alert">Review the applied constraints before running the assessment.</p>}
          <button type="button" disabled={!g6.validRequest || configuration.dirty || evaluation.status === "loading"} onClick={g6.run}>
            {evaluation.status === "error" || evaluation.status === "cancelled" ? "Retry assessment" : "Run assessment"}
          </button>
          {evaluation.status === "loading" && <button type="button" onClick={g6.cancel}>Cancel assessment</button>}
          {evaluation.status === "error" && evaluation.error === "candidate-unavailable" &&
            <button type="button" onClick={g6.refreshCapabilities}>Reload test sites</button>}
        </>
      )}
      <div role="status" aria-live="polite">
        {evaluation.status === "loading" && "Evaluating site…"}
        {evaluation.status === "cancelled" && "Assessment cancelled."}
        {result && <G6ResultSummary assessment={result} />}
      </div>
      {evaluation.status === "error" && <p role="alert">{errorMessages[evaluation.error]}</p>}
      {showTerrain && <details><summary>Terrain evidence</summary><TerrainEvidence /></details>}
      {result && computed && provenance && (
        <div className={styles.g6Evidence}>
          <details>
            <summary>Constraint evidence</summary>
            <p>{result.explanation_summary}</p>
          <ul aria-label="Constraint evidence">
            {g6ConstraintRows(result).map(row => (
              <li key={row.id}>
                <strong>{row.name}</strong> · {row.status} · {row.severity === "MANDATORY" ? "Mandatory" : "Preference warning"}
                <div>Observed {row.measuredValue === null ? "Unknown" : `${row.measuredValue} ${row.units}`} · Threshold {row.thresholdValue} {row.units}</div>
                <div>{row.rationale}</div>
              </li>
            ))}
          </ul>
          </details>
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
