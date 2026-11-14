import type { MissionConstraints } from "./types";
import { assertG6EvaluationRequest, type G6EvaluationRequest } from "./g6-contract";

export const missionFields = {
  maxSlopeDeg: { label: "Maximum footprint slope", unit: "°", minimum: 0, exclusive: true, maximum: 90,
    description: "Mandatory limit on the maximum observed slope." },
  maxRoughnessM: { label: "Mean roughness threshold", unit: "m", minimum: 0, exclusive: true, maximum: Infinity,
    description: "Preference warning for median-referenced RMS elevation dispersion." },
  minIlluminationFraction: { label: "Minimum mean illumination", unit: "%", minimum: 0, exclusive: false, maximum: 100,
    description: "Mandatory minimum mean illumination in the fixture evidence." },
  maxContinuousDarknessHours: { label: "Maximum continuous darkness", unit: "h", minimum: 0, exclusive: false, maximum: Infinity,
    description: "Mandatory limit on the longest uninterrupted darkness." },
  minTerrainCoverageFraction: { label: "Minimum valid terrain coverage", unit: "%", minimum: 0, exclusive: false, maximum: 100,
    description: "Minimum valid terrain evidence. Missing measurements remain unknown." },
  minIlluminationCoverageFraction: { label: "Minimum valid temporal illumination coverage", unit: "%", minimum: 0, exclusive: false, maximum: 100,
    description: "Minimum valid temporal evidence. Spatial illumination coverage is separate." }
} as const satisfies Record<keyof MissionConstraints, object>;

export type MissionField = keyof typeof missionFields;
export const missionFieldKeys = Object.keys(missionFields) as MissionField[];
export type MissionDraft = Record<MissionField, string>;

function scalePercent(value: number, exponent: number) {
  const [mantissa, power = "0"] = String(value).split("e");
  return Number(`${mantissa}e${Number(power) + exponent}`);
}

export function formatMissionDraft(values: MissionConstraints): MissionDraft {
  return Object.fromEntries(missionFieldKeys.map(key =>
    [key, String(missionFields[key].unit === "%" ? scalePercent(values[key], 2) : values[key])]
  )) as MissionDraft;
}

export function buildG6EvaluationRequest(candidateId: string, applied: MissionConstraints): G6EvaluationRequest {
  return {
    candidate_id: candidateId,
    requirements: {
      max_slope_deg: applied.maxSlopeDeg,
      max_roughness_m: applied.maxRoughnessM,
      min_illumination_fraction: applied.minIlluminationFraction,
      max_continuous_darkness_seconds: applied.maxContinuousDarknessHours * 3600,
      min_terrain_coverage_fraction: applied.minTerrainCoverageFraction,
      min_illumination_coverage_fraction: applied.minIlluminationCoverageFraction
    }
  };
}

export function parseMissionDraft(draft: MissionDraft) {
  const errors: Partial<Record<MissionField, string>> = {};
  const values = {} as MissionConstraints;
  for (const key of missionFieldKeys) {
    const field = missionFields[key];
    const input = draft[key].trim();
    const value = input.length <= 64 && /^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?$/i.test(input) ? Number(input) : NaN;
    const normalized = field.unit === "%" ? scalePercent(value, -2) : value;
    const underflow = value === 0 && /[1-9]/.test(input.split(/e/i)[0]);
    if (underflow || (value !== 0 && normalized === 0) || !Number.isFinite(value) || value < field.minimum || (field.exclusive && value === field.minimum) ||
        value > field.maximum || (key === "maxContinuousDarknessHours" && !Number.isFinite(value * 3600))) {
      const bounds = Number.isFinite(field.maximum) ? ` and at most ${field.maximum}` : "";
      errors[key] = `Enter a finite value ${field.exclusive ? "greater than" : "at least"} ${field.minimum}${bounds}.`;
      continue;
    }
    values[key] = normalized === 0 ? 0 : normalized;
  }
  if (Object.keys(errors).length) return { errors };
  assertG6EvaluationRequest(buildG6EvaluationRequest("requirements-validation", values));
  return { errors, values };
}
