import { evaluateG6, G6RequestError, type G6ErrorKind } from "./g6-client";
import type { G6EvaluationRequest } from "./g6-contract";

export const comparisonLimit = 7;
const concurrency = 2;

type Result = Awaited<ReturnType<typeof evaluateG6>>;
export type ComparisonRow =
  | { status: "pending" | "cancelled" }
  | { status: "error"; error: G6ErrorKind }
  | { status: "computed"; result: Result };

export async function evaluateComparison(
  requests: G6EvaluationRequest[],
  signal: AbortSignal,
  publish: (id: string, row: ComparisonRow) => void
) {
  let next = 0;
  async function worker() {
    while (!signal.aborted && next < requests.length) {
      const request = requests[next++];
      try {
        const result = await evaluateG6(request, signal);
        if (!signal.aborted) publish(request.candidate_id, { status: "computed", result });
      } catch (error) {
        if (!signal.aborted) publish(request.candidate_id, {
          status: "error", error: error instanceof G6RequestError ? error.kind : "invalid-response"
        });
      }
    }
  }
  await Promise.all(Array.from({ length: Math.min(concurrency, requests.length) }, worker));
}

function evidenceKey(result: Result): string | null {
  const p = result.assessment.provenance;
  const fields = [
    result.scientific_validity, result.data_source_mode, p.mission_profile_id,
    p.mission_profile_version, p.mission_profile_fingerprint, p.assessment_engine_version,
    p.scoring_model_version, p.terrain_dataset_id, p.terrain_crs, p.simulation_reference_id,
    p.evaluation_timestamp_utc, p.calculation_method,
    result.assessment.illumination_statistics?.is_spatial_footprint_resolved
  ];
  return fields.every(field => field != null && field !== "") ? JSON.stringify(fields) : null;
}

export function compareScores(rows: ComparisonRow[]) {
  const computed = rows.flatMap(row => row.status === "computed" ? [row.result] : []);
  if (computed.length !== rows.length) return { reason: "incomplete", ranked: [] } as const;
  if (computed.length < 2) return { reason: "incomplete", ranked: [] } as const;
  const key = evidenceKey(computed[0]);
  if (!key || computed.some(result => evidenceKey(result) !== key)) {
    return { reason: "incompatible", ranked: [] } as const;
  }
  const eligible = computed.flatMap(({ assessment }) =>
    assessment.hard_constraints_passed && assessment.is_evaluable && assessment.suitability_score !== null
      ? [{ id: assessment.candidate_id, score: assessment.suitability_score }] : []
  );
  if (eligible.length < 2) return { reason: "too-few-eligible", ranked: [] } as const;
  eligible.sort((a, b) => b.score - a.score || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
  let rank = 1;
  return {
    reason: "comparable",
    ranked: eligible.map((row, index) => {
      if (index && row.score !== eligible[index - 1].score) rank = index + 1;
      return { ...row, rank };
    })
  } as const;
}
