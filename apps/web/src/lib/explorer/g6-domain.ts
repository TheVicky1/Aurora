import Ajv2020 from "ajv/dist/2020";
import { Instant } from "@js-joda/core";
import catalog from "../../../../../packages/shared-contracts/assessment-v1.schema.json";
import type { AssessmentContractCatalog } from "@/generated/assessment-contracts";

/** Types shared with the Python assessment domain. */
export type G6Candidate = AssessmentContractCatalog["candidate_site"];
export type G6MissionProfile = AssessmentContractCatalog["mission_profile"];
type RawG6Assessment = AssessmentContractCatalog["candidate_assessment"];
type EvidenceFields = "suitability_score" | "constraint_evaluations" | "criterion_scores" |
  "terrain_statistics" | "illumination_statistics" | "failed_constraints" | "conditions_and_caveats";
export type G6Assessment = RawG6Assessment & Required<Pick<RawG6Assessment, EvidenceFields>>;

/** Must come from trusted registered candidate/profile records, never presets. */
export interface G6AssessmentIdentity {
  candidateId: string;
  candidateScientificVersion: number;
  candidateFingerprint: string;
  profileId: string;
  profileVersion: number;
  profileFingerprint: string;
  terrainDatasetId: string;
  terrainCrs: string;
}

export class G6DomainValidationError extends Error {
  constructor(readonly issues: readonly string[]) {
    super(`Invalid G6 domain assessment: ${issues.join("; ")}`);
    this.name = "G6DomainValidationError";
  }
}

const ajv = new Ajv2020({ allErrors: true, strict: true, ownProperties: true });
ajv.addKeyword({ keyword: "x-contract-version", schemaType: "number", valid: true });
if (catalog["x-contract-version"] !== 1) throw new Error("Unsupported G6 domain contract version");
ajv.addSchema(catalog, catalog.$id);
export function assessmentValidator<K extends keyof AssessmentContractCatalog>(key: K) {
  return ajv.compile<AssessmentContractCatalog[K]>({ $ref: `${catalog.$id}#/properties/${key}` });
}

const validateAssessment = assessmentValidator("candidate_assessment");

function hasExplicitEvidence(payload: RawG6Assessment): payload is G6Assessment {
  return payload.suitability_score !== undefined && payload.constraint_evaluations !== undefined &&
    payload.criterion_scores !== undefined && payload.terrain_statistics !== undefined &&
    payload.illumination_statistics !== undefined && payload.failed_constraints !== undefined &&
    payload.conditions_and_caveats !== undefined;
}

function canonicalUtc(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:[0-5]\d(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(value)) return false;
  try { Instant.parse(value); return true; } catch { return false; }
}

/**
 * Check domain structure and provenance consistency. This does NOT validate
 * physical measurements, kernel/data authorization or interval attribution.
 * It cannot replace validation of the future canonical G6 HTTP response.
 */
export function decodeG6DomainAssessment(payload: unknown, expected: G6AssessmentIdentity): G6Assessment {
  return decodeG6AssessmentEvidence(payload, expected.candidateId, expected);
}

/** The HTTP contract supplies request identity but no independently trusted provenance record. */
export function decodeG6AssessmentEvidence(
  payload: unknown,
  candidateId: string,
  expected?: G6AssessmentIdentity
): G6Assessment {
  if (!validateAssessment(payload)) {
    throw new G6DomainValidationError((validateAssessment.errors ?? []).map(error => `${error.instancePath || "/"}: ${error.message}`));
  }
  if (!hasExplicitEvidence(payload)) {
    throw new G6DomainValidationError(["Assessment must explicitly include score, statistics and evidence arrays; omitted values are not assumed"]);
  }
  const issues: string[] = [];
  const provenance = payload.provenance;
  const checks: Array<[boolean, string]> = [
    [Boolean(candidateId.trim()) && payload.candidate_id === candidateId && provenance.candidate_id === candidateId, "Candidate attribution mismatch"],
    [Boolean(payload.profile_id.trim()) && payload.profile_id === provenance.mission_profile_id, "Mission profile attribution mismatch"],
    [provenance.candidate_scientific_version === provenance.candidate_version, "Candidate scientific version mismatch"],
    [canonicalUtc(provenance.evaluation_timestamp_utc), "Evaluation timestamp must be canonical UTC"]
  ];
  if (expected) {
    checks.push(
      [provenance.mission_profile_id === expected.profileId, "Mission profile attribution mismatch"],
      [provenance.candidate_scientific_version === expected.candidateScientificVersion, "Candidate scientific version mismatch"],
      [Boolean(expected.candidateFingerprint.trim()) && provenance.candidate_fingerprint === expected.candidateFingerprint, "Candidate fingerprint mismatch"],
      [provenance.mission_profile_version === expected.profileVersion, "Mission profile version mismatch"],
      [Boolean(expected.profileFingerprint.trim()) && provenance.mission_profile_fingerprint === expected.profileFingerprint, "Mission profile fingerprint mismatch"],
      [Boolean(expected.terrainDatasetId.trim() && expected.terrainCrs.trim()) &&
        provenance.terrain_dataset_id === expected.terrainDatasetId && provenance.terrain_crs === expected.terrainCrs, "Terrain provenance mismatch"]
    );
  }
  for (const [valid, issue] of checks) if (!valid) issues.push(issue);
  const mandatory = payload.constraint_evaluations.filter(item => item.severity === "MANDATORY");
  if (payload.hard_constraints_passed && mandatory.some(item => item.status !== "PASSED")) {
    issues.push("Failed or unknown mandatory evidence contradicts hard-constraint status");
  }
  if (payload.suitability_score !== null && (mandatory.length === 0 || payload.criterion_scores.length === 0)) {
    issues.push("Numeric suitability requires explicit mandatory and criterion evidence");
  }
  if (payload.suitability_score !== null && (
    !payload.hard_constraints_passed || !payload.is_evaluable ||
    ["UNSUITABLE", "INSUFFICIENT_DATA", "NOT_EVALUATED"].includes(payload.outcome) ||
    mandatory.some(item => item.status === "UNKNOWN")
  )) issues.push("Suitability score must be withheld for failed, unknown or non-evaluable evidence");
  if (issues.length) throw new G6DomainValidationError(issues);
  return structuredClone(payload);
}

/** Preserve backend measurements, units, severity and tri-state evidence verbatim. */
export function g6ConstraintRows(assessment: G6Assessment) {
  return assessment.constraint_evaluations.map(item => ({
    id: item.constraint_id,
    name: item.name,
    measuredValue: item.observed_value ?? null,
    thresholdValue: item.threshold_value,
    units: item.units,
    severity: item.severity,
    status: item.status,
    margin: item.margin ?? null,
    rationale: item.rationale
  }));
}
