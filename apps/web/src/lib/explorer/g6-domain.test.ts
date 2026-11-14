import { describe, expect, it } from "vitest";
import fixture from "./fixtures/synthetic-g6-domain.json";
import { decodeG6DomainAssessment, g6ConstraintRows, type G6AssessmentIdentity } from "./g6-domain";

const provenance = fixture.results.suitable.provenance;
const expected: G6AssessmentIdentity = {
  candidateId: fixture.candidate.candidate_id,
  candidateScientificVersion: fixture.candidate.scientific_version,
  candidateFingerprint: fixture.candidate.scientific_fingerprint,
  profileId: fixture.profile.profile_id,
  profileVersion: fixture.profile.version,
  profileFingerprint: provenance.mission_profile_fingerprint,
  terrainDatasetId: fixture.candidate.terrain_dataset_id,
  terrainCrs: fixture.candidate.footprint.crs
};

describe("canonical Python G6 domain boundary (not HTTP/scientific acceptance)", () => {
  it.each(["suitable", "warning", "failed", "unknown"] as const)("decodes the Python-computed %s case without changing its meaning", name => {
    const payload = structuredClone(fixture.results[name]);
    const result = decodeG6DomainAssessment(payload, expected);
    expect(result).toEqual(fixture.results[name]);
    expect(result).not.toBe(payload);
    payload.provenance.candidate_id = "changed-after-validation";
    expect(result.provenance.candidate_id).toBe(expected.candidateId);
    expect(result.suitability_score).toBe(fixture.results[name].suitability_score);
  });
  it("keeps backend 0..100 scores and warning severity", () => {
    const result = decodeG6DomainAssessment(fixture.results.suitable, expected);
    expect(result.suitability_score).toBeGreaterThan(1);
    expect(result.suitability_score).toBeLessThanOrEqual(100);
    const roughness = g6ConstraintRows(result).find(row => row.id === "C_MAX_ROUGHNESS")!;
    expect(roughness.severity).toBe("PREFERENCE_WARNING");
    expect(roughness.units).toBe("m");
  });
  it("does not turn a failed preference into a hard constraint failure", () => {
    const result = decodeG6DomainAssessment(fixture.results.warning, expected);
    const roughness = g6ConstraintRows(result).find(row => row.id === "C_MAX_ROUGHNESS")!;
    expect(roughness.status).toBe("FAILED");
    expect(roughness.severity).toBe("PREFERENCE_WARNING");
    expect(result.hard_constraints_passed).toBe(true);
    expect(result.suitability_score).not.toBeNull();
    expect(result.outcome).toBe("CONDITIONALLY_SUITABLE");
  });
  it("preserves unknown values and withheld scores, without borrowing preset data", () => {
    const result = decodeG6DomainAssessment(fixture.results.unknown, expected);
    expect(result.outcome).toBe("INSUFFICIENT_DATA");
    expect(result.suitability_score).toBeNull();
    expect(result.terrain_statistics).toBeNull();
    expect(result.illumination_statistics).toBeNull();
    const rows = g6ConstraintRows(result);
    expect(rows.some(row => row.status === "UNKNOWN" && row.measuredValue === null)).toBe(true);
    expect(rows.map(row => row.status)).toEqual(result.constraint_evaluations.map(row => row.status));
  });
  it.each([
    ["candidateId", "another-site"], ["candidateScientificVersion", 2],
    ["candidateFingerprint", "different-candidate"], ["profileId", "another-profile"],
    ["profileVersion", 2], ["profileFingerprint", "different-settings"],
    ["terrainDatasetId", "another-dataset"], ["terrainCrs", "another-crs"]
  ] as const)("rejects stale or mismatched expected %s", (key, value) => {
    expect(() => decodeG6DomainAssessment(fixture.results.suitable, { ...expected, [key]: value })).toThrow();
  });
  it.each(["candidate_id", "mission_profile_id"] as const)("rejects mismatched nested provenance %s", key => {
    const payload = structuredClone(fixture.results.suitable);
    payload.provenance[key] = "wrong";
    expect(() => decodeG6DomainAssessment(payload, expected)).toThrow();
  });
  it.each(["", "2026-11-14T00:00:00", "2026-02-30T00:00:00Z", "2026-11-14T00:00:00+05:30"])("rejects invalid/non-UTC evaluation time %s", timestamp => {
    const payload = structuredClone(fixture.results.suitable);
    payload.provenance.evaluation_timestamp_utc = timestamp;
    expect(() => decodeG6DomainAssessment(payload, expected)).toThrow();
  });
  it.each([101, -1, Number.NaN, Number.POSITIVE_INFINITY])("rejects invalid score %s", score => {
    expect(() => decodeG6DomainAssessment({ ...fixture.results.suitable, suitability_score: score }, expected)).toThrow();
  });
  it.each(["failed", "unknown"] as const)("rejects a numeric score on %s evidence", name => {
    expect(() => decodeG6DomainAssessment({ ...fixture.results[name], suitability_score: 50 }, expected)).toThrow();
  });
  it("rejects forged hard-constraint success and unknown mandatory scoring", () => {
    const failed = { ...structuredClone(fixture.results.failed), hard_constraints_passed: true };
    expect(() => decodeG6DomainAssessment(failed, expected)).toThrow();
    const unknown = structuredClone(fixture.results.suitable);
    unknown.constraint_evaluations.find(row => row.severity === "MANDATORY")!.status = "UNKNOWN";
    expect(() => decodeG6DomainAssessment(unknown, expected)).toThrow();
  });
  it.each(["suitability_score", "constraint_evaluations", "criterion_scores", "terrain_statistics", "illumination_statistics"] as const)("rejects omitted %s rather than inventing defaults", key => {
    const payload: Record<string, unknown> = structuredClone(fixture.results.suitable);
    delete payload[key];
    expect(() => decodeG6DomainAssessment(payload, expected)).toThrow();
  });
  it("rejects scored assessments without evidence and preserves legitimate zero measurements", () => {
    expect(() => decodeG6DomainAssessment({ ...fixture.results.suitable, constraint_evaluations: [] }, expected)).toThrow();
    expect(() => decodeG6DomainAssessment({ ...fixture.results.suitable, criterion_scores: [] }, expected)).toThrow();
    const result = decodeG6DomainAssessment(fixture.results.suitable, expected);
    expect(g6ConstraintRows(result).find(row => row.id === "C_MAX_SLOPE")?.measuredValue).toBe(0);
  });
  it("rejects malformed payloads, unknown fields, invalid statuses and missing trusted identity", () => {
    for (const payload of [null, [], {}, { ...fixture.results.suitable, undocumented: true }]) {
      expect(() => decodeG6DomainAssessment(payload, expected)).toThrow();
    }
    const payload = structuredClone(fixture.results.suitable);
    payload.constraint_evaluations[0].status = "UNAVAILABLE";
    expect(() => decodeG6DomainAssessment(payload, expected)).toThrow();
    expect(() => decodeG6DomainAssessment(fixture.results.suitable, { ...expected, profileFingerprint: "" })).toThrow();
  });
});
