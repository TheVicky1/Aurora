"use client";

import { useExplorer } from "@/lib/explorer/context";
import { g6ConstraintRows } from "@/lib/explorer/g6-domain";
import { G6ResultSummary } from "./G6ResultSummary";
import { errorMessages } from "./G6Assessment";
import styles from "./workspace.module.css";

export function MapAssessmentControls() {
  const { mapAssessment, g6, requirements } = useExplorer();
  return (
    <div className={styles.g6Section}>
      <p>Evaluates candidate sites against your applied requirements.</p>
      {requirements.dirty && <p role="status">Apply or discard edits. Any displayed results use the last applied requirements.</p>}
      {g6.discovery.status === "loading" && <p role="status">Loading test sites…</p>}
      {g6.discovery.status === "error" && <>
        <p role="status">{errorMessages[g6.discovery.error]}</p>
        <button type="button" onClick={g6.refreshCapabilities}>Retry loading test sites</button>
      </>}
      {g6.discovery.status === "ready" && mapAssessment.supportedIds.length === 0 &&
        <p role="status">No test data for the map sites.</p>}
      <button type="button" disabled={!mapAssessment.canRun} onClick={mapAssessment.run}>
        {mapAssessment.batch ? "Evaluate map sites again" : "Evaluate map sites"}
      </button>
      {mapAssessment.batch?.running && <button type="button" onClick={mapAssessment.cancel}>Cancel map evaluation</button>}
    </div>
  );
}

export function MapSiteAssessment({ id, details = false }: { id: string; details?: boolean }) {
  const { mapAssessment, g6 } = useExplorer();
  const row = mapAssessment.batch?.rows.get(id);
  if (!row) {
    const unsupported = g6.discovery.status === "ready" && !mapAssessment.supportedIds.includes(id);
    return <p role="status">{unsupported ? "No test data for this site." : "Run an assessment to see results."}</p>;
  }
  if (row.status !== "computed") {
    return <p role="status">{row.status === "error" ? errorMessages[row.error] :
      row.status === "cancelled" ? "Evaluation cancelled." : "Evaluating site…"}</p>;
  }
  const { assessment } = row.result;
  return (
    <>
      {!details && <G6ResultSummary assessment={assessment} />}
      {details && <>
        <p>Evidence source {row.result.data_source_mode} · Scoring version {assessment.provenance.scoring_model_version}</p>
        {assessment.terrain_statistics && (
          <p>Terrain coverage uses {assessment.terrain_statistics.valid_terrain_cells} valid cells out of {assessment.terrain_statistics.total_footprint_cells} footprint cells.</p>
        )}
        <h4>Constraint evidence</h4>
        <ul>{g6ConstraintRows(assessment).map(constraint => (
          <li key={constraint.id}>
            {constraint.name} · {constraint.status} · Observed {constraint.measuredValue === null ? "unknown" : `${constraint.measuredValue} ${constraint.units}`} · Required {constraint.thresholdValue} {constraint.units}
          </li>
        ))}</ul>
        <h4>Criterion scoring breakdown</h4>
        {assessment.criterion_scores.length === 0 && <p>Criterion scores are withheld.</p>}
        <ul>{assessment.criterion_scores.map(criterion => (
          <li key={criterion.criterion_id}>
            {criterion.name} · {(criterion.normalized_score * 100).toFixed(1)}% normalized
            · {(criterion.weight * 100).toFixed(1)}% weight · {criterion.weighted_contribution.toFixed(2)} points
            <p>{criterion.rationale}</p>
          </li>
        ))}</ul>
      </>}
    </>
  );
}
