import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";

import { GET as getCandidates } from "@/app/api/explorer/candidates/route";
import { GET as getMobility } from "@/app/api/explorer/mobility/route";
import { GET as getRegions } from "@/app/api/explorer/regions/route";
import { GET as getStatus } from "@/app/api/explorer/status/route";

describe("Gate G8: Explorer API Endpoints", () => {
  it("GET /api/explorer/status derives runtime gate status and declares benchmark preset mode when live simulator unconfigured", async () => {
    const res = await getStatus();
    expect(res.status).toBe(200);
    const data = await res.json();
    expect(data.status).toBe("ONLINE");
    expect(data.version).toBe("G8.1.0");

    // In unconfigured or offline simulator environment, scientific services G3–G7 must NOT claim active status
    if (data.service_boundary_mode === "BENCHMARK_PRESET_MODE") {
      expect(data.gates.G3_terrain.status).toBe("BENCHMARK_ONLY");
      expect(data.gates.G4_spice_geometry.status).toBe("BENCHMARK_ONLY");
      expect(data.gates.G5_illumination.status).toBe("BENCHMARK_ONLY");
      expect(data.gates.G6_landing_assessment.status).toBe("BENCHMARK_ONLY");
      expect(data.gates.G7_surface_mobility.status).toBe("BENCHMARK_ONLY");
      expect(data.gates.G8_mission_explorer.status).toBe("ACTIVE_BENCHMARK_EXPLORER");
    } else {
      expect(data.gates.G8_mission_explorer.status).toBe("ACTIVE");
    }

    expect(data.crs.name).toBe("IAU_LUNAR_SOUTH_POLE_POLAR_STEREOGRAPHIC");
  });

  it("GET /api/explorer/regions returns lunar regions list", async () => {
    const res = await getRegions();
    expect(res.status).toBe(200);
    const data = await res.json();
    expect(data.regions.length).toBeGreaterThanOrEqual(4);
    expect(data.count).toBe(data.regions.length);
  });

  it("GET /api/explorer/candidates returns candidates and declares capability status", async () => {
    const reqAll = new NextRequest("http://localhost:3000/api/explorer/candidates");
    const resAll = await getCandidates(reqAll);
    const dataAll = await resAll.json();
    expect(dataAll.count).toBeGreaterThanOrEqual(4);
    expect(dataAll.capability_status).toBe("BENCHMARK_ONLY");
    expect(dataAll.backend_live_connected).toBe(false);

    const reqFiltered = new NextRequest(
      "http://localhost:3000/api/explorer/candidates?regionId=REGION_SHACKLETON_RIM"
    );
    const resFiltered = await getCandidates(reqFiltered);
    const dataFiltered = await resFiltered.json();
    expect(dataFiltered.candidates.length).toBe(1);
    expect(dataFiltered.candidates[0].id).toBe("CANDIDATE_SHACKLETON_PEAK_A");
  });

  it("GET /api/explorer/mobility returns rover profiles, traverse routes, and declares capability status", async () => {
    const res = await getMobility();
    expect(res.status).toBe(200);
    const data = await res.json();
    expect(data.rover_profiles.length).toBeGreaterThanOrEqual(3);
    expect(data.traverse_routes.length).toBeGreaterThanOrEqual(1);
    expect(data.capability_status).toBe("BENCHMARK_ONLY");
    expect(data.backend_live_connected).toBe(false);
    expect(data.physics_rules.downhill_energy_regeneration).toBe(false);
  });
});
