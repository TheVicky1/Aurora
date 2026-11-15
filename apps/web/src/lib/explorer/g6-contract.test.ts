import { describe, expect, it } from "vitest";
import fixture from "./fixtures/synthetic-g6-http.json";
import { assertG6EvaluationRequest, decodeG6Capabilities, decodeG6EvaluationResponse, rescoreG6Fixture } from "./g6-contract";

const alpha = fixture.cases["SYNTHETIC-G6-ALPHA"];
const steep = fixture.cases["SYNTHETIC-G6-STEEP"];
const noData = fixture.cases["SYNTHETIC-G6-NODATA"];

describe("G6 synthetic verification HTTP contract", () => {
  it("accepts the advertised synthetic capabilities", () => {
    const capabilities = decodeG6Capabilities(fixture.capabilities);
    expect(capabilities.supported_candidate_ids).toEqual(Object.keys(fixture.cases));
    expect(capabilities.real_data_execution).toBe(false);
  });

  it.each([
    { real_data_execution: true },
    { version: "future" },
    { supported_candidate_ids: ["duplicate", "duplicate"] },
    { supported_requirements: ["earth_visibility_fraction"] }
  ])("rejects unsupported capability metadata %j", patch => {
    expect(() => decodeG6Capabilities({ ...fixture.capabilities, ...patch })).toThrow();
  });

  it.each([
    [alpha, "SUITABLE"],
    [steep, "UNSUITABLE"],
    [noData, "INSUFFICIENT_DATA"]
  ] as const)("decodes FastAPI fixture outcome %s as %s", (testCase, outcome) => {
    const result = decodeG6EvaluationResponse(testCase.response, testCase.request);
    expect(result.scientific_validity).toBe("SYNTHETIC_VERIFICATION_ONLY");
    expect(result.assessment.outcome).toBe(outcome);
    if (outcome !== "SUITABLE") expect(result.assessment.suitability_score).toBeNull();
  });

  it.each([
    { ...alpha.request, candidate_id: " padded " },
    { ...alpha.request, requirements: { ...alpha.request.requirements, analysis_window: {} } },
    { ...alpha.request, requirements: { ...alpha.request.requirements, max_slope_deg: Infinity } },
    { ...alpha.request, requirements: {} },
    { ...alpha.request, coordinates: [0, 0] }
  ])("rejects invalid or unattributable requests", request => {
    expect(() => assertG6EvaluationRequest(request)).toThrow();
  });

  it("rejects a different candidate at the envelope, result, or provenance boundary", () => {
    const payload = structuredClone(alpha.response);
    expect(() => decodeG6EvaluationResponse(payload, steep.request)).toThrow();
    payload.assessment.candidate_id = steep.request.candidate_id;
    expect(() => decodeG6EvaluationResponse(payload, alpha.request)).toThrow();
    payload.assessment.candidate_id = alpha.request.candidate_id;
    payload.assessment.provenance.candidate_id = steep.request.candidate_id;
    expect(() => decodeG6EvaluationResponse(payload, alpha.request)).toThrow();
  });

  it("rejects missing or altered threshold, unit, severity, and duplicate evidence", () => {
    const payload = structuredClone(alpha.response);
    const original = payload.assessment.constraint_evaluations[0];
    for (const changes of [{ threshold_value: 4 }, { units: "m" }, { severity: "PREFERENCE_WARNING" }]) {
      payload.assessment.constraint_evaluations[0] = { ...original, ...changes };
      expect(() => decodeG6EvaluationResponse(payload, alpha.request)).toThrow();
    }
    payload.assessment.constraint_evaluations[0] = payload.assessment.constraint_evaluations[1];
    expect(() => decodeG6EvaluationResponse(payload, alpha.request)).toThrow();
  });

  it.each([
    { execution_status: "COMPUTED_REAL_DATA" },
    { scientific_validity: undefined },
    { data_source_mode: "BENCHMARK" }
  ])("rejects unsupported evidence labels %j", patch => {
    expect(() => decodeG6EvaluationResponse({ ...alpha.response, ...patch }, alpha.request)).toThrow();
  });

  it("rejects missing scientific provenance and scores that contradict evidence", () => {
    const payload = structuredClone(alpha.response);
    payload.assessment.provenance.mission_profile_fingerprint = "";
    expect(() => decodeG6EvaluationResponse(payload, alpha.request)).toThrow();
    const insufficient = structuredClone(noData.response);
    expect(() => decodeG6EvaluationResponse({
      ...insufficient, assessment: { ...insufficient.assessment, suitability_score: 10 }
    }, noData.request)).toThrow();
  });

  it("rejects favorable status on a failed observation and inconsistent coverage", () => {
    const payload = structuredClone(alpha.response);
    const row = payload.assessment.constraint_evaluations[0];
    row.observed_value = 30;
    expect(() => decodeG6EvaluationResponse(payload, alpha.request)).toThrow(/observations/);
    const coverage = structuredClone(noData.response);
    coverage.assessment.spatial_coverage_fraction = 1;
    expect(() => decodeG6EvaluationResponse(coverage, noData.request)).toThrow(/coverage/);
  });

  it("rejects an eligible score that does not reconcile with its points", () => {
    const payload = structuredClone(alpha.response);
    payload.assessment.suitability_score = 42;
    expect(() => decodeG6EvaluationResponse(payload, alpha.request)).toThrow(/criterion contributions/);
  });

  it("validates all advertised candidate assessments under the same synthetic evidence contract", () => {
    for (const { request, response } of Object.values(fixture.cases)) {
      expect(decodeG6EvaluationResponse(response, request).scientific_validity).toBe("SYNTHETIC_VERIFICATION_ONLY");
    }
  });


  it.each([
    { valid_terrain_cells: 101 },
    { missing_terrain_cells: 1 },
    { valid_terrain_cells: 50, missing_terrain_cells: 50 },
    { total_footprint_cells: Number.MAX_SAFE_INTEGER + 1 }
  ])("rejects impossible terrain coverage and cell counts: %j", patch => {
    const payload = structuredClone(alpha.response);
    Object.assign(payload.assessment.terrain_statistics, patch);
    expect(() => decodeG6EvaluationResponse(payload, alpha.request)).toThrow(/footprint cell counts/);
  });


  it("preserves a coherently reported partial footprint and distinguishes measured zero", () => {
    const payload = structuredClone(alpha.response);
    const stats = payload.assessment.terrain_statistics;
    Object.assign(stats, { valid_terrain_cells: 95, missing_terrain_cells: 5, terrain_coverage_fraction: 0.95, max_slope_deg: 0, mean_slope_deg: 0, p50_slope_deg: 0, p95_slope_deg: 0 });
    payload.assessment.spatial_coverage_fraction = 0.95;
    const rows = payload.assessment.constraint_evaluations;
    rows.find(row => row.constraint_id === "C_MIN_TERRAIN_COVERAGE")!.observed_value = 0.95;
    rows.find(row => row.constraint_id === "C_MAX_SLOPE")!.observed_value = 0;
    const decoded = decodeG6EvaluationResponse(payload, alpha.request);
    expect(decoded.assessment.terrain_statistics).toMatchObject({
      max_slope_deg: 0, valid_terrain_cells: 95, missing_terrain_cells: 5
    });
  });

  it("rescores synthetic fixtures under modified caller constraints while upholding G6 domain laws", () => {
    const malapert = fixture.cases["CANDIDATE_MALAPERT_PLATEAU_C"];
    const customRequest = {
      candidate_id: "CANDIDATE_MALAPERT_PLATEAU_C",
      requirements: {
        max_slope_deg: 10.0,
        max_roughness_m: 0.35,
        min_illumination_fraction: 0.7,
        max_continuous_darkness_seconds: 129600,
        min_terrain_coverage_fraction: 0.9,
        min_illumination_coverage_fraction: 0.9
      }
    };
    const rescored = rescoreG6Fixture(malapert.response, customRequest);
    const decoded = decodeG6EvaluationResponse(rescored, customRequest);
    expect(decoded.assessment.outcome).toBe("SUITABLE");
    expect(decoded.assessment.suitability_score).toBeGreaterThan(0);
    expect(decoded.assessment.hard_constraints_passed).toBe(true);

    const tightenedRequest = {
      ...customRequest,
      requirements: { ...customRequest.requirements, max_slope_deg: 5.0 }
    };
    const tightenedRescored = rescoreG6Fixture(malapert.response, tightenedRequest);
    const tightenedDecoded = decodeG6EvaluationResponse(tightenedRescored, tightenedRequest);
    expect(tightenedDecoded.assessment.outcome).toBe("UNSUITABLE");
    expect(tightenedDecoded.assessment.suitability_score).toBeNull();
    expect(tightenedDecoded.assessment.hard_constraints_passed).toBe(false);
  });

});
