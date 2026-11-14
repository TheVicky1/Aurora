import { describe, expect, it } from "vitest";

import { evaluateCandidateUnderConstraints } from "@/lib/explorer/context";
import {
  DEFAULT_CONSTRAINTS,
  LANDING_CANDIDATES,
  LUNAR_REGIONS,
  MISSION_TYPE_PRESETS,
  ROVER_PROFILES,
  SCIENTIFIC_LAYERS,
  TRAVERSE_ROUTES
} from "@/lib/explorer/data";

describe("Gate G8: Lunar Mission Explorer Data Integrity & Contracts", () => {
  it("enforces G6 Stage 1 hard constraint gate: suitabilityScore is strictly null when hard constraints fail", () => {
    for (const candidate of LANDING_CANDIDATES) {
      if (!candidate.hardConstraintsPassed || candidate.outcome === "UNSUITABLE") {
        expect(candidate.suitabilityScore).toBeNull();
        expect(candidate.failedConstraints.length).toBeGreaterThan(0);
      } else {
        expect(candidate.suitabilityScore).toBeTypeOf("number");
        expect(candidate.suitabilityScore!).toBeGreaterThanOrEqual(0);
        expect(candidate.suitabilityScore!).toBeLessThanOrEqual(1.0);
        expect(candidate.failedConstraints.length).toBe(0);
      }
    }
  });

  it("ensures unverified benchmark records are explicitly labeled and do not claim authoritative cryptographic digests", () => {
    for (const candidate of LANDING_CANDIDATES) {
      const { provenance } = candidate;
      expect(provenance.candidateId).toBe(candidate.id);
      expect(provenance.candidateFingerprint).toBe("BENCHMARK_PRESET_RECORD_UNVERIFIED_FINGERPRINT");
      expect(provenance.terrainDatasetId).toBeTruthy();
      expect(provenance.terrainCrs).toBe("IAU_LUNAR_SOUTH_POLE_POLAR_STEREOGRAPHIC");
      expect(provenance.simulationId).toBeTruthy();
      expect(provenance.algorithmVersion).toBeTruthy();
      expect(provenance.sha256Digest).toBe("BENCHMARK_PRESET_RECORD_UNVERIFIED_HASH");
      expect(provenance.evaluationTimestampUtc).toMatch(/^\d{4}-\d{2}-\d{2}T/);
      expect(candidate.assessmentSource).toBe("BENCHMARK_PRESET");
    }
  });

  it("tags dynamically evaluated candidates as CLIENT_PREVIEW_RESCORING", () => {
    const evaluated = evaluateCandidateUnderConstraints(LANDING_CANDIDATES[0], DEFAULT_CONSTRAINTS);
    expect(evaluated.assessmentSource).toBe("CLIENT_PREVIEW_RESCORING");
  });

  it("ensures each candidate has valid Polar Stereographic coordinates within South Pole domain", () => {
    for (const candidate of LANDING_CANDIDATES) {
      expect(candidate.latitudeDeg).toBeLessThan(-75); // South polar zone
      expect(candidate.latitudeDeg).toBeGreaterThanOrEqual(-90);
      expect(candidate.longitudeDeg).toBeGreaterThanOrEqual(-180);
      expect(candidate.longitudeDeg).toBeLessThanOrEqual(360);
      expect(Number.isFinite(candidate.polarStereoXM)).toBe(true);
      expect(Number.isFinite(candidate.polarStereoYM)).toBe(true);
    }
  });

  it("enforces G7 dissipative braking rule: rover energy consumed is non-negative and base power is positive", () => {
    for (const rover of ROVER_PROFILES) {
      expect(rover.basePowerW).toBeGreaterThan(0);
      expect(rover.massKg).toBeGreaterThan(0);
      expect(rover.batteryCapacityWh).toBeGreaterThan(0);
      expect(rover.minSafeBatterySoc).toBeGreaterThan(0);
      expect(rover.minSafeBatterySoc).toBeLessThan(1.0);
    }

    for (const route of TRAVERSE_ROUTES) {
      expect(route.totalDistanceM).toBeGreaterThan(0);
      expect(route.totalDurationSec).toBeGreaterThan(0);
      expect(route.totalEnergyConsumedWh).toBeGreaterThan(0);
      expect(route.minSocReached).toBeGreaterThanOrEqual(0);

      // Verify each segment does not produce negative energy consumed
      for (const segment of route.segments) {
        expect(segment.estimatedEnergyWh).toBeGreaterThanOrEqual(0);
        expect(segment.lengthM).toBeGreaterThan(0);
      }
    }
  });

  it("provides all 9 required scientific telemetry layers across Gates G3 to G7", () => {
    const requiredLayers = [
      "elevation",
      "slope",
      "roughness",
      "illumination",
      "shadows",
      "psr",
      "traversability",
      "obstacles",
      "routes"
    ];

    const presentIds = SCIENTIFIC_LAYERS.map((l) => l.id);
    for (const req of requiredLayers) {
      expect(presentIds).toContain(req);
    }

    expect(SCIENTIFIC_LAYERS.length).toBe(9);
    for (const layer of SCIENTIFIC_LAYERS) {
      expect(layer.name).toBeTruthy();
      expect(layer.gateSource).toMatch(/^G[3-7]$/);
      expect(layer.legendColors.length).toBeGreaterThan(1);
    }
  });

  it("verifies lunar exploration regions have valid features, center coordinates and elevation datums", () => {
    expect(LUNAR_REGIONS.length).toBeGreaterThanOrEqual(4);
    for (const region of LUNAR_REGIONS) {
      expect(region.id).toBeTruthy();
      expect(region.name).toBeTruthy();
      expect(region.centerLatDeg).toBeLessThan(-75);
      expect(Number.isFinite(region.elevationDatumM)).toBe(true);
      expect(region.features.length).toBeGreaterThan(0);
      expect(region.recommendedLandingSites.length).toBeGreaterThan(0);
    }
  });

  it("verifies mission type presets provide valid default constraints", () => {
    expect(DEFAULT_CONSTRAINTS.maxSlopeDeg).toBeGreaterThan(0);
    expect(DEFAULT_CONSTRAINTS.minTerrainCoverageFraction).toBe(0.9);
    expect(MISSION_TYPE_PRESETS.length).toBe(4);
    for (const preset of MISSION_TYPE_PRESETS) {
      expect(preset.id).toBeTruthy();
      expect(preset.label).toBeTruthy();
      expect(preset.recommendedConstraints.maxSlopeDeg).toBeGreaterThan(0);
      expect(preset.recommendedConstraints.maxRoughnessM).toBeGreaterThan(0);
      expect(preset.recommendedConstraints.minIlluminationFraction).toBeGreaterThan(0);
      expect(preset.recommendedConstraints.maxContinuousDarknessHours).toBeGreaterThan(0);
    }
  });

  it("dynamically re-evaluates candidate suitability and withholds score when constraints are tightened", () => {
    const candidate = LANDING_CANDIDATES[0]; // Shackleton Ridge Peak Alpha (maxSlope = 14.8)
    expect(candidate.hardConstraintsPassed).toBe(true);

    // Tighten slope constraint to 5 degrees: candidate must fail Stage 1
    const tightened = evaluateCandidateUnderConstraints(candidate, {
      ...DEFAULT_CONSTRAINTS,
      maxSlopeDeg: 5.0
    });

    expect(tightened.hardConstraintsPassed).toBe(false);
    expect(tightened.outcome).toBe("UNSUITABLE");
    expect(tightened.suitabilityScore).toBeNull(); // Score strictly withheld!
    expect(tightened.failedConstraints.length).toBeGreaterThan(0);
    expect(tightened.failedConstraints[0]).toContain("slope");

    // Relax slope constraint to 20 degrees: candidate must pass and produce score
    const relaxed = evaluateCandidateUnderConstraints(candidate, {
      ...DEFAULT_CONSTRAINTS,
      maxSlopeDeg: 20.0
    });

    expect(relaxed.hardConstraintsPassed).toBe(true);
    expect(relaxed.suitabilityScore).toBeTypeOf("number");
    expect(relaxed.suitabilityScore!).toBeGreaterThan(0);
  });

  it("strictly enforces illumination constraint match, evaluates messages, and aligns criterionScores", () => {
    const candidate = LANDING_CANDIDATES[0]; // sunVisibilityFraction = 0.862

    // Tighten min illumination to 0.95 (above 86.2%): must fail hard constraint
    const tightenedIllum = evaluateCandidateUnderConstraints(candidate, {
      ...DEFAULT_CONSTRAINTS,
      minIlluminationFraction: 0.95
    });

    expect(tightenedIllum.hardConstraintsPassed).toBe(false);
    expect(tightenedIllum.outcome).toBe("UNSUITABLE");
    expect(tightenedIllum.suitabilityScore).toBeNull();
    expect(tightenedIllum.failedConstraints.some((f) => f.includes("Sun visibility"))).toBe(true);

    const illumResult = tightenedIllum.constraintResults.find(
      (c) => c.constraintId === "MIN_ILLUMINATION"
    );
    expect(illumResult).toBeDefined();
    expect(illumResult!.status).toBe("FAILED");
    expect(illumResult!.thresholdValue).toBe(0.95);
    expect(illumResult!.message).toContain("below required threshold");

    // Rebuild criterionScores reflects the preview scoring weights
    expect(tightenedIllum.criterionScores.length).toBe(4);
    expect(tightenedIllum.criterionScores[0].weightedContribution).toBe(0);

    // When passing, criterionScores match suitabilityScore
    const passedCandidate = evaluateCandidateUnderConstraints(candidate, {
      ...DEFAULT_CONSTRAINTS,
      maxSlopeDeg: 20.0,
      minIlluminationFraction: 0.7
    });
    expect(passedCandidate.hardConstraintsPassed).toBe(true);
    expect(passedCandidate.suitabilityScore).toBeTypeOf("number");

    const totalContribution = passedCandidate.criterionScores.reduce(
      (acc, c) => acc + c.weightedContribution,
      0
    );
    // Total contribution should closely match suitabilityScore * 100
    expect(Math.abs(totalContribution - (passedCandidate.suitabilityScore! * 100))).toBeLessThanOrEqual(0.2);
  });
});
