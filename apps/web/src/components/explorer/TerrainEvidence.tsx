"use client";

import { useExplorer } from "@/lib/explorer/context";
import { selectTerrainEvidence } from "@/lib/explorer/terrain-evidence";
import styles from "./workspace.module.css";

function percent(value: number) {
  const percentage = String(Number((value * 100).toPrecision(15)));
  return `${percentage}%`;
}

export function TerrainEvidence() {
  const evidence = selectTerrainEvidence(useExplorer());

  return (
    <section className={styles.g6Section} aria-label="Candidate terrain evidence">
      <h3>{evidence.source === "benchmark" ? "Benchmark Topography (illustrative)" : "Terrain evidence"}</h3>
      {evidence.source === "none" && <p>Select a candidate to view terrain evidence.</p>}
      {evidence.source === "pending" && (
        <p role="status">G6 synthetic verification · {evidence.candidateId} · {evidence.status}.</p>
      )}
      {evidence.source === "benchmark" && (
        <>
          <p>{evidence.candidate.name} · {evidence.candidateId}</p>
          <dl className={styles.terrainMetrics}>
            <div><dt>Mean slope</dt><dd>{evidence.candidate.terrainStats.meanSlopeDeg}°</dd></div>
            <div><dt>Maximum slope</dt><dd>{evidence.candidate.terrainStats.maxSlopeDeg}°</dd></div>
            <div><dt>Preset RMS roughness</dt><dd>{evidence.candidate.terrainStats.rmsRoughnessM} m</dd></div>
            <div><dt>Preset elevation (minimum / mean / maximum)</dt><dd>{evidence.candidate.terrainStats.elevationMinM} / {evidence.candidate.terrainStats.elevationMeanM} / {evidence.candidate.terrainStats.elevationMaxM} m</dd></div>
            <div><dt>Unverified preset terrain coverage</dt><dd>{percent(evidence.candidate.terrainStats.spatialCoverageFraction)}</dd></div>
          </dl>
          <p>Vertical reference and terrain resolution are unverified for this benchmark.</p>
        </>
      )}
      {evidence.source === "synthetic" && <SyntheticTerrain evidence={evidence} />}
    </section>
  );
}

function SyntheticTerrain({ evidence }: {
  evidence: Extract<ReturnType<typeof selectTerrainEvidence>, { source: "synthetic" }>;
}) {
  const { assessment, warnings } = evidence.result;
  const terrain = assessment.terrain_statistics;
  const hasCells = terrain !== null && terrain.valid_terrain_cells > 0;
  const provenance = assessment.provenance;
  const threshold = evidence.submitted.requirements.min_terrain_coverage_fraction;
  const coverageStatus = assessment.constraint_evaluations.find(row => row.constraint_id === "C_MIN_TERRAIN_COVERAGE")?.status;
  return (
    <>
      <p>G6 synthetic verification · {evidence.candidateId} · fixed fixture footprint</p>
      {!hasCells && <p role="status">No valid terrain measurements. Slope, roughness, and elevation are unavailable.</p>}
      {hasCells && terrain.missing_terrain_cells > 0 && <p role="status">Partial terrain coverage. Statistics describe valid cells only.</p>}
      <dl className={styles.terrainMetrics}>
        {hasCells && (
          <>
            <div><dt>Mean slope</dt><dd>{terrain.mean_slope_deg}°</dd></div>
            <div><dt>Maximum slope</dt><dd>{terrain.max_slope_deg}°</dd></div>
            <div><dt>Median / 95th-percentile slope</dt><dd>{terrain.p50_slope_deg}° / {terrain.p95_slope_deg}°</dd></div>
            <div><dt>Median-referenced RMS elevation dispersion</dt><dd>{terrain.mean_roughness_m} m</dd></div>
            <div><dt>Mean absolute / maximum absolute elevation deviation</dt><dd>{terrain.mad_roughness_m} m / {terrain.max_roughness_m} m</dd></div>
            <div><dt>Vertical uncertainty</dt><dd>{terrain.vertical_uncertainty_m == null ? "Unavailable" : `${terrain.vertical_uncertainty_m} m`}</dd></div>
          </>
        )}
        <div><dt>Observed terrain coverage</dt><dd>{terrain ? percent(terrain.terrain_coverage_fraction) : "Unavailable"}</dd></div>
        <div><dt>Minimum terrain coverage in submitted requirements</dt><dd>{percent(threshold)} · {coverageStatus ?? "Unknown"}</dd></div>
        <div><dt>Valid / missing / total footprint cells</dt><dd>{terrain ? `${terrain.valid_terrain_cells} / ${terrain.missing_terrain_cells} / ${terrain.total_footprint_cells}` : "Unavailable"}</dd></div>
        <div><dt>Elevation, vertical datum and DEM resolution</dt><dd>Unavailable in this response</dd></div>
        <div><dt>Fixture dataset ID</dt><dd>{provenance.terrain_dataset_id}</dd></div>
        <div><dt>Terrain CRS</dt><dd>{provenance.terrain_crs}</dd></div>
        <div><dt>Fixture evidence timestamp (UTC)</dt><dd>{provenance.evaluation_timestamp_utc}</dd></div>
        <div><dt>Assessment engine</dt><dd>{provenance.assessment_engine_version ?? "Unavailable"}</dd></div>
      </dl>
      <p>Product version and terrain sampling scale are unavailable. Fixture statistics do not establish touchdown safety.</p>
      <ul aria-label="Terrain evidence warnings">
        {warnings.map((warning, index) => <li key={index}>{warning}</li>)}
      </ul>
    </>
  );
}
