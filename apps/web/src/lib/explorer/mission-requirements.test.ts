import { expect, it } from "vitest";
import { DEFAULT_CONSTRAINTS, MISSION_TYPE_PRESETS } from "./data";
import { buildG6EvaluationRequest, formatMissionDraft, parseMissionDraft, type MissionField } from "./mission-requirements";

it("round-trips the Explorer defaults and every template exactly", () => {
  for (const template of [{}, ...MISSION_TYPE_PRESETS.map(item => item.recommendedConstraints)]) {
    const expected = { ...DEFAULT_CONSTRAINTS, ...template };
    expect(parseMissionDraft(formatMissionDraft(expected))).toEqual({ values: expected, errors: {} });
  }
});

it("preserves valid zeroes, decimals and full supported bounds in the exact wire request", () => {
  const parsed = parseMissionDraft({
    maxSlopeDeg: "90", maxRoughnessM: "1.5", minIlluminationFraction: "0",
    maxContinuousDarknessHours: "0.5", minTerrainCoverageFraction: "92.35", minIlluminationCoverageFraction: "100"
  });
  expect(parsed.errors).toEqual({});
  expect(buildG6EvaluationRequest("candidate", parsed.values!)).toEqual({
    candidate_id: "candidate",
    requirements: { max_slope_deg: 90, max_roughness_m: 1.5, min_illumination_fraction: 0,
      max_continuous_darkness_seconds: 1800, min_terrain_coverage_fraction: 0.9235,
      min_illumination_coverage_fraction: 1 }
  });
});

it.each<[MissionField, string]>([
  ["maxSlopeDeg", ""], ["maxSlopeDeg", "0"], ["maxSlopeDeg", "90.1"],
  ["maxRoughnessM", "0"], ["maxRoughnessM", "Infinity"], ["maxRoughnessM", "50abc"],
  ["minIlluminationFraction", "100.01"], ["minTerrainCoverageFraction", "-0.01"],
  ["minIlluminationCoverageFraction", "1e-999"], ["minIlluminationCoverageFraction", "NaN"],
  ["maxContinuousDarknessHours", "1e308"], ["maxContinuousDarknessHours", "-0.1"],
  ["maxContinuousDarknessHours", "0x20"], ["maxContinuousDarknessHours", "0".repeat(65)]
])("rejects invalid %s input %s atomically", (key, value) => {
  const result = parseMissionDraft({ ...formatMissionDraft(DEFAULT_CONSTRAINTS), [key]: value });
  expect(result.values).toBeUndefined();
  expect(result.errors[key]).toBeTruthy();
});
