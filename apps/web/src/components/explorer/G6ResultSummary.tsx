import { g6ConstraintRows, type G6Assessment } from "@/lib/explorer/g6-domain";
import styles from "./workspace.module.css";

export function G6ResultSummary({ assessment }: { assessment: G6Assessment }) {
  const rows = g6ConstraintRows(assessment).filter(row => row.severity === "MANDATORY");
  const preferredStatus = assessment.outcome === "UNSUITABLE" ? "FAILED" : "UNKNOWN";
  const driver = rows.find(row => row.status === preferredStatus && row.measuredValue !== null)
    ?? rows.find(row => row.status === preferredStatus)
    ?? rows.find(row => row.id === "C_MAX_SLOPE");
  const minimumTerrain = rows.find(row => row.id === "C_MIN_TERRAIN_COVERAGE");
  const percent = (value: number) => `${(value * 100).toFixed(1)}%`;
  return (
    <div className={styles.resultSummary} data-outcome={assessment.outcome}>
      <strong>{assessment.outcome.replaceAll("_", " ")}</strong>
      {driver && (
        <div>
          <b>{driver.name}</b>
          <div>{driver.measuredValue === null ? "Measurement unavailable" : `Observed ${driver.measuredValue} ${driver.units}`}
            {" · "}{driver.status === "FAILED" ? "Limit" : "Requirement"} {driver.thresholdValue} {driver.units}</div>
        </div>
      )}
      <p>Terrain coverage: {percent(assessment.spatial_coverage_fraction)}
        {minimumTerrain && <> · Minimum {percent(minimumTerrain.thresholdValue)}</>}
      </p>
      <p>Temporal coverage: {percent(assessment.temporal_coverage_fraction)}</p>
      <p>Suitability score: {assessment.suitability_score === null ? "Withheld" : `${assessment.suitability_score} / 100`}</p>
      {assessment.outcome === "INSUFFICIENT_DATA" && <p>Choose another test site to continue the comparison.</p>}
    </div>
  );
}
