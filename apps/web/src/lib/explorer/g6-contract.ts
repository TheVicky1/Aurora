import type {
  CandidateAssessmentRequirements,
  CriterionScore,
  G6CandidateAssessmentRequest,
  G6CandidateAssessmentResponse
} from "@/generated/assessment-contracts";
import {
  assessmentValidator,
  decodeG6AssessmentEvidence,
  G6DomainValidationError,
  type G6Assessment
} from "./g6-domain";

const constraints = {
  max_slope_deg: ["C_MAX_SLOPE", "deg", "MANDATORY"],
  max_roughness_m: ["C_MAX_ROUGHNESS", "m", "PREFERENCE_WARNING"],
  min_illumination_fraction: ["C_MIN_ILLUMINATION", "fraction", "MANDATORY"],
  max_continuous_darkness_seconds: ["C_MAX_DARKNESS", "seconds", "MANDATORY"],
  min_terrain_coverage_fraction: ["C_MIN_TERRAIN_COVERAGE", "fraction", "MANDATORY"],
  min_illumination_coverage_fraction: ["C_MIN_ILLUM_COVERAGE", "fraction", "MANDATORY"]
} as const satisfies Record<keyof CandidateAssessmentRequirements, readonly string[]>;

export const g6RequirementKeys = Object.keys(constraints) as (keyof typeof constraints)[];

// Send explicit values so each returned threshold can be attributed to the request.
export type G6EvaluationRequest = G6CandidateAssessmentRequest & {
  requirements: Required<CandidateAssessmentRequirements>;
};

const validateCapabilities = assessmentValidator("g6_capabilities");
const validateRequest = assessmentValidator("g6_request");
const validateResponse = assessmentValidator("g6_response");

export function decodeG6Capabilities(payload: unknown) {
  if (!validateCapabilities(payload) || payload.real_data_execution !== false ||
      payload.service !== "AURORA_G6_CANDIDATE_ASSESSMENT" || payload.version !== "AURORA-G6-HTTP-V1" ||
      payload.supported_candidate_ids.some(id => !id || id !== id.trim() || id.length > 128) ||
      new Set(payload.supported_candidate_ids).size !== payload.supported_candidate_ids.length ||
      payload.supported_requirements.length !== g6RequirementKeys.length ||
      g6RequirementKeys.some(key => !payload.supported_requirements.includes(key) ||
        payload.unsupported_requirements.includes(key))) {
    throw new G6DomainValidationError(["Unsupported G6 capabilities"]);
  }
  return structuredClone(payload);
}

export function assertG6EvaluationRequest(payload: unknown): asserts payload is G6EvaluationRequest {
  if (!validateRequest(payload) || payload.candidate_id !== payload.candidate_id.trim() ||
      !payload.requirements || g6RequirementKeys.some(key => !Object.hasOwn(payload.requirements!, key) ||
        !Number.isFinite(payload.requirements![key]))) {
    throw new G6DomainValidationError(["Invalid G6 candidate or mission requirements"]);
  }
}

export function rescoreG6Fixture(
  baseResponse: unknown,
  request: G6EvaluationRequest
): unknown {
  assertG6EvaluationRequest(request);
  const base = structuredClone(baseResponse) as G6CandidateAssessmentResponse;
  const req = request.requirements;
  const assessment = base.assessment as G6Assessment;
  const terrain = assessment.terrain_statistics;
  const illum = assessment.illumination_statistics;

  const spatial = terrain?.terrain_coverage_fraction ?? 0;
  const temporal = illum?.temporal_coverage_fraction ?? 0;

  const observed = {
    C_MAX_SLOPE: terrain?.valid_terrain_cells ? terrain.max_slope_deg : null,
    C_MAX_ROUGHNESS: terrain?.valid_terrain_cells ? terrain.mean_roughness_m : null,
    C_MIN_ILLUMINATION: illum?.valid_temporal_samples ? illum.mean_illumination_fraction : null,
    C_MAX_DARKNESS: illum?.valid_temporal_samples ? illum.max_continuous_darkness_seconds : null,
    C_MIN_TERRAIN_COVERAGE: spatial,
    C_MIN_ILLUM_COVERAGE: temporal
  };

  const thresholds = {
    C_MAX_SLOPE: req.max_slope_deg,
    C_MAX_ROUGHNESS: req.max_roughness_m,
    C_MIN_ILLUMINATION: req.min_illumination_fraction,
    C_MAX_DARKNESS: req.max_continuous_darkness_seconds,
    C_MIN_TERRAIN_COVERAGE: req.min_terrain_coverage_fraction,
    C_MIN_ILLUM_COVERAGE: req.min_illumination_coverage_fraction
  };

  const rows = assessment.constraint_evaluations;
  const failedConstraints: string[] = [];

  for (const row of rows) {
    const id = row.constraint_id as keyof typeof observed;
    const value = observed[id];
    const threshold = thresholds[id];
    row.threshold_value = threshold;
    row.observed_value = value;

    const coverage = id === "C_MIN_TERRAIN_COVERAGE" || id === "C_MIN_ILLUM_COVERAGE";
    const minimum = id.startsWith("C_MIN_");
    const status = value === null ? "UNKNOWN"
      : (minimum ? value >= threshold : value <= threshold) ? "PASSED"
        : coverage ? "UNKNOWN" : "FAILED";
    row.status = status;

    if (value !== null) {
      const margin = minimum ? value - threshold : threshold - value;
      row.margin = Math.round(margin * 10000) / 10000;
      const relation = minimum
        ? (status === "PASSED" ? "above threshold" : "below required threshold")
        : (status === "PASSED" ? "below limit" : "exceeds limit");
      row.rationale = `Observed ${value} meets threshold ${threshold}. Margin: ${row.margin} ${relation}.`;
    } else {
      row.margin = null;
      row.rationale = "No valid measurements.";
    }

    if (status === "FAILED" && row.severity === "MANDATORY") {
      failedConstraints.push(`${row.name} failed`);
    }
  }

  const mandatory = rows.filter(r => r.severity === "MANDATORY");
  const failed = mandatory.some(r => r.status === "FAILED");
  const unknown = mandatory.some(r => r.status === "UNKNOWN");
  const eligible = !failed && !unknown;

  assessment.failed_constraints = failedConstraints;
  assessment.hard_constraints_passed = eligible;
  assessment.is_evaluable = eligible;

  if (failed) {
    assessment.outcome = "UNSUITABLE";
    assessment.suitability_score = null;
    assessment.criterion_scores = [];
  } else if (unknown) {
    assessment.outcome = "INSUFFICIENT_DATA";
    assessment.suitability_score = null;
    assessment.criterion_scores = [];
  } else {
    assessment.outcome = (assessment.conditions_and_caveats && assessment.conditions_and_caveats.length > 0)
      ? "CONDITIONALLY_SUITABLE" : "SUITABLE";

    const round4 = (v: number) => Math.round(v * 10000) / 10000;
    const round2 = (v: number) => Math.round(v * 100) / 100;

    const p95Slope = terrain?.p95_slope_deg ?? terrain?.max_slope_deg ?? 0;
    const meanRoughness = terrain?.mean_roughness_m ?? 0;
    const meanIllum = illum?.mean_illumination_fraction ?? 0;
    const maxDark = illum?.max_continuous_darkness_seconds ?? 0;

    const sSlope = round4(Math.max(0, Math.min(1, 1 - (p95Slope / req.max_slope_deg))));
    const sRough = round4(Math.max(0, Math.min(1, 1 - (meanRoughness / req.max_roughness_m))));
    const sIllum = round4(Math.max(0, Math.min(1, meanIllum / req.min_illumination_fraction)));
    const sDark = round4(Math.max(0, Math.min(1, 1 - (maxDark / req.max_continuous_darkness_seconds))));

    const uncertM = terrain?.vertical_uncertainty_m ?? 0.18;
    const confNorm = round4(Math.min(spatial, temporal) * (1 - (uncertM / 3.0) * 0.2));

    const criterionScores: CriterionScore[] = [
      {
        criterion_id: "SLOPE",
        name: "Terrain Slope (p95)",
        raw_value: p95Slope,
        normalized_score: sSlope,
        weight: 0.25,
        weighted_contribution: round2(sSlope * 0.25 * 100),
        rationale: `p95 slope ${p95Slope} deg vs max ${req.max_slope_deg} deg.`
      },
      {
        criterion_id: "ROUGHNESS",
        name: "Surface Roughness (RMS)",
        raw_value: meanRoughness,
        normalized_score: sRough,
        weight: 0.2,
        weighted_contribution: round2(sRough * 0.20 * 100),
        rationale: `Roughness ${meanRoughness} m vs max ${req.max_roughness_m} m.`
      },
      {
        criterion_id: "ILLUMINATION",
        name: "Direct Illumination Availability",
        raw_value: meanIllum,
        normalized_score: sIllum,
        weight: 0.25,
        weighted_contribution: round2(sIllum * 0.25 * 100),
        rationale: `Mean illum ${(meanIllum * 100).toFixed(1)}% vs req ${(req.min_illumination_fraction * 100).toFixed(1)}%.`
      },
      {
        criterion_id: "SHADOW_DURATION",
        name: "Continuous Shadow Duration",
        raw_value: maxDark,
        normalized_score: sDark,
        weight: 0.15,
        weighted_contribution: round2(sDark * 0.15 * 100),
        rationale: `Darkness ${(maxDark / 3600).toFixed(1)}h vs limit ${(req.max_continuous_darkness_seconds / 3600).toFixed(1)}h.`
      },
      {
        criterion_id: "DATA_CONFIDENCE",
        name: "Evidence Completeness & Uncertainty",
        raw_value: Math.min(spatial, temporal),
        normalized_score: confNorm,
        weight: 0.15,
        weighted_contribution: round2(confNorm * 0.15 * 100),
        rationale: `Spatial ${(spatial * 100).toFixed(1)}%, temporal ${(temporal * 100).toFixed(1)}%, vertical uncertainty: ±${uncertM.toFixed(2)}m.`
      }
    ];

    assessment.criterion_scores = criterionScores;
    assessment.suitability_score = round2(criterionScores.reduce((sum, c) => sum + c.weighted_contribution, 0));
  }

  assessment.explanation_summary = assessment.suitability_score !== null
    ? `Suitability Score: ${assessment.suitability_score}/100 (${assessment.outcome}).`
    : `Site assessment: ${assessment.outcome}.`;

  return base;
}

export function decodeG6EvaluationResponse(
  payload: unknown,
  request: G6EvaluationRequest
): Omit<G6CandidateAssessmentResponse, "assessment"> & { assessment: G6Assessment } {
  assertG6EvaluationRequest(request);
  if (!validateResponse(payload) || payload.candidate_id !== request.candidate_id) {
    throw new G6DomainValidationError(["Invalid G6 response or candidate identity"]);
  }
  const assessment = decodeG6AssessmentEvidence(payload.assessment, request.candidate_id);
  const { provenance, constraint_evaluations: rows } = assessment;
  if (!provenance.candidate_fingerprint?.trim() || !provenance.mission_profile_fingerprint?.trim() ||
      !provenance.terrain_dataset_id?.trim() || !provenance.terrain_crs?.trim() ||
      !provenance.simulation_reference_id?.trim()) {
    throw new G6DomainValidationError(["Incomplete G6 fixture provenance"]);
  }

  if (rows.length !== g6RequirementKeys.length || g6RequirementKeys.some(key => {
    const [id, units, severity] = constraints[key];
    const row = rows.find(item => item.constraint_id === id);
    return !row || row.threshold_value !== request.requirements[key] ||
      row.units !== units || row.severity !== severity;
  })) {
    throw new G6DomainValidationError(["G6 constraint evidence does not match the submitted requirements"]);
  }

  const terrain = assessment.terrain_statistics;
  if (terrain) {
    const { total_footprint_cells: total, valid_terrain_cells: valid, missing_terrain_cells: missing } = terrain;
    // The current G6 evaluator counts valid and missing cells across one footprint and rounds coverage to four decimals.
    if (![total, valid, missing].every(Number.isSafeInteger) || valid > total || missing !== total - valid ||
        Math.abs(valid / total - terrain.terrain_coverage_fraction) > 0.000051) {
      throw new G6DomainValidationError(["G6 terrain coverage contradicts the footprint cell counts"]);
    }
  }

  const spatial = assessment.terrain_statistics?.terrain_coverage_fraction ?? 0;
  const temporal = assessment.illumination_statistics?.temporal_coverage_fraction ?? 0;
  if (Math.abs(spatial - assessment.spatial_coverage_fraction) > 0.000051 ||
      Math.abs(temporal - assessment.temporal_coverage_fraction) > 0.000051) {
    throw new G6DomainValidationError(["G6 coverage contradicts the supplied statistics"]);
  }
  const observed = {
    C_MAX_SLOPE: assessment.terrain_statistics?.valid_terrain_cells
      ? assessment.terrain_statistics.max_slope_deg : null,
    C_MAX_ROUGHNESS: assessment.terrain_statistics?.valid_terrain_cells
      ? assessment.terrain_statistics.mean_roughness_m : null,
    C_MIN_ILLUMINATION: assessment.illumination_statistics?.valid_temporal_samples
      ? assessment.illumination_statistics.mean_illumination_fraction : null,
    C_MAX_DARKNESS: assessment.illumination_statistics?.valid_temporal_samples
      ? assessment.illumination_statistics.max_continuous_darkness_seconds : null,
    C_MIN_TERRAIN_COVERAGE: spatial,
    C_MIN_ILLUM_COVERAGE: temporal
  };
  for (const row of rows) {
    const id = row.constraint_id as keyof typeof observed;
    const value = observed[id];
    const coverage = id === "C_MIN_TERRAIN_COVERAGE" || id === "C_MIN_ILLUM_COVERAGE";
    const minimum = id.startsWith("C_MIN_");
    const status = value === null ? "UNKNOWN"
      : (minimum ? value >= row.threshold_value : value <= row.threshold_value) ? "PASSED"
        : coverage ? "UNKNOWN" : "FAILED";
    if (row.observed_value !== value || row.status !== status) {
      throw new G6DomainValidationError(["G6 constraint outcome contradicts the supplied observations"]);
    }
  }

  const mandatory = rows.filter(row => row.severity === "MANDATORY");
  const failed = mandatory.some(row => row.status === "FAILED");
  const unknown = mandatory.some(row => row.status === "UNKNOWN");
  const eligible = !failed && !unknown;
  const correctOutcome = failed ? assessment.outcome === "UNSUITABLE"
    : unknown ? assessment.outcome === "INSUFFICIENT_DATA"
      : assessment.outcome === "SUITABLE" || assessment.outcome === "CONDITIONALLY_SUITABLE";
  if (!correctOutcome || assessment.hard_constraints_passed !== eligible ||
      assessment.is_evaluable !== eligible || (assessment.suitability_score !== null) !== eligible) {
    throw new G6DomainValidationError(["G6 outcome contradicts mandatory evidence"]);
  }
  const scores = assessment.criterion_scores;
  if (assessment.suitability_score === null) {
    if (scores.length !== 0) throw new G6DomainValidationError(["Withheld score has criterion contributions"]);
  } else {
    const totalWeight = scores.reduce((sum, criterion) => sum + criterion.weight, 0);
    const totalPoints = scores.reduce((sum, criterion) => sum + criterion.weighted_contribution, 0);
    if (new Set(scores.map(criterion => criterion.criterion_id)).size !== scores.length ||
        Math.abs(totalWeight - 1) > 0.000001 || Math.abs(totalPoints - assessment.suitability_score) > 0.005001 ||
        scores.some(criterion => Math.abs(criterion.weighted_contribution -
          criterion.normalized_score * criterion.weight * 100) > 0.010001)) {
      throw new G6DomainValidationError(["G6 score contradicts its criterion contributions"]);
    }
  }
  return { ...structuredClone(payload), assessment };
}
