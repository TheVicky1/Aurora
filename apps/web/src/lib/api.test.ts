import { describe, expect, it } from "vitest";

import { getCapabilities, submitSimulation } from "@/lib/api";
import type { SimulationRequest } from "@/generated/simulator-contracts";

const request: SimulationRequest = {
  coordinate: { latitude_deg: -89.5, longitude_deg: 45, elevation_datum_m: null, height_m: 0, frame: "MOON_ME" },
  start_time_utc: "2026-11-13T01:30:00Z",
  mission: { id: "short_lander", duration_hours: 24 },
  configuration: { observer_height_m: 0, step_seconds: 300, ephemeris_provider: "spice", terrain_dataset_id: null }
};

describe("simulator API boundary", () => {
  it("validates the API capability payload against the generated contract", async () => {
    const capabilities = await getCapabilities(async () => new Response(JSON.stringify({
      coordinate_validation: true, utc_validation: true, spice_ephemeris: false, terrain_horizon: false, reason: "No verified data."
    }), { status: 200 }));
    expect(capabilities.terrain_horizon).toBe(false);
  });

  it("renders the typed 503 boundary as unavailable rather than a simulation result", async () => {
    const outcome = await submitSimulation(request, async () => new Response(JSON.stringify({
      detail: { code: "capability_unavailable", message: "Dependencies are unavailable.", request_coordinate: request.coordinate }
    }), { status: 503 }));
    expect(outcome.kind).toBe("unavailable");
  });

  it("does not accept malformed success payloads", async () => {
    await expect(getCapabilities(async () => new Response(JSON.stringify({ terrain_horizon: false }), { status: 200 }))).rejects.toThrow("generated simulator contract");
  });

  it("does not render malformed unavailable payloads as a scientific result", async () => {
    const outcome = await submitSimulation(request, async () => new Response("not-json", { status: 503 }));
    expect(outcome).toEqual({
      kind: "transport",
      message: "The unavailable-capability response did not match the public contract."
    });
  });

  it("preserves a safe API validation detail without treating it as a result", async () => {
    const outcome = await submitSimulation(request, async () => new Response(JSON.stringify({
      detail: [{ loc: ["body", "coordinate", "latitude_deg"], msg: "Input should be less than or equal to 90" }]
    }), { status: 422 }));
    expect(outcome).toEqual({
      kind: "validation",
      message: "coordinate → latitude_deg: Input should be less than or equal to 90"
    });
  });
});
