import type {
  CandidateAssessmentRequirements,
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
  return { ...structuredClone(payload), assessment };
}
