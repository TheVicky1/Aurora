import { NextRequest } from "next/server";
import { describe, expect, it, vi } from "vitest";

import { GET as getCandidates } from "@/app/api/explorer/candidates/route";
import { GET as getMobility, POST as postMobility } from "@/app/api/explorer/mobility/route";
import { GET as getRegions } from "@/app/api/explorer/regions/route";
import { GET as getStatus } from "@/app/api/explorer/status/route";
import { GET as getMissionCapabilities } from "@/app/api/missions/capabilities/route";
import { GET as getMissionAnalyze, POST as postMissionAnalyze } from "@/app/api/missions/analyze/route";
import { GET as getMissionSimulate, POST as postMissionSimulate } from "@/app/api/missions/simulate/route";
import { POST as postMissionExport } from "@/app/api/missions/export/route";
import { GET as getMissionTradeStudy, POST as postMissionTradeStudy } from "@/app/api/missions/trade-study/route";

describe("Gate G8: Explorer API Endpoints", () => {
  it("GET /api/explorer/status derives runtime gate status and declares benchmark preset mode when live simulator unconfigured", async () => {
    const res = await getStatus();
    expect(res.status).toBe(200);
    const data = await res.json();
    expect(data.status).toBe("ONLINE");
    expect(data.version).toBe("G8.1.0");

    expect(data.service_boundary_mode).toBe("BENCHMARK_PRESET_MODE");
    expect(data.data_source_mode).toBe("REFERENCE_BENCHMARK_PRESET");
    expect(data.gates.G8_mission_explorer.live_simulation_ready).toBe(false);
    for (const [name, gate] of Object.entries(data.gates)) {
      if (name !== "G8_mission_explorer") expect(gate).toMatchObject({ status: "BENCHMARK_ONLY" });
    }

    expect(data.crs.name).toBe("IAU_LUNAR_SOUTH_POLE_POLAR_STEREOGRAPHIC");
  });

  it("does not derive G5, G6, or G7 readiness or disclose upstream details from general flags", async () => {
    const fetcher = vi.spyOn(globalThis, "fetch");
    try {
      fetcher.mockResolvedValueOnce(Response.json({ spice_ephemeris: true, terrain_horizon: true, reason: "private origin" }));
      const active = await (await getStatus()).json();
      expect(active.data_source_mode).toBe("REFERENCE_BENCHMARK_PRESET");
      expect(active.gates.M4_mission_design.status).toBe("BENCHMARK_ONLY");
      expect(active.gates.M5_mission_simulation.status).toBe("BENCHMARK_ONLY");
      expect(active.gates.G5_illumination).toMatchObject({ status: "BENCHMARK_ONLY", live_horizon_ready: false });
      expect(active.gates.G7_surface_mobility).toMatchObject({ status: "BENCHMARK_ONLY", live_python_engine_ready: false });
      expect(active.gates.G6_landing_assessment).toMatchObject({
        status: "BENCHMARK_ONLY",
        capabilities_path: "/api/v1/assessments/g6/capabilities"
      });
      expect(JSON.stringify(active)).not.toContain("private origin");
      fetcher.mockResolvedValueOnce(Response.json({ spice_ephemeris: "false", terrain_horizon: "false" }));
      expect((await (await getStatus()).json()).service_boundary_mode).toBe("BENCHMARK_PRESET_MODE");
      fetcher.mockRejectedValueOnce(new Error("private stack"));
      expect(await (await getStatus()).text()).not.toContain("private stack");
    } finally {
      fetcher.mockRestore();
    }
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

  it("serves only benchmark mobility and denies planning without contacting an online simulator", async () => {
    const fetcher = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      Response.json({ status: "ACTIVE", real_data_execution: true, private: "internal" })
    );
    try {
      const catalog = getMobility();
      expect(catalog.headers.get("cache-control")).toBe("no-store");
      const payload = await catalog.json();
      expect(payload.capability_status).toBe("BENCHMARK_ONLY");
      expect(payload.backend_live_connected).toBe(false);
      expect(payload).not.toHaveProperty("simulator_capabilities");

      const denial = postMobility();
      expect(denial.status).toBe(503);
      expect(denial.headers.get("cache-control")).toBe("no-store");
      expect(await denial.json()).toEqual({
        error: "CAPABILITY_UNAVAILABLE",
        message: "Public G7 route planning is unavailable."
      });
      expect(fetcher).not.toHaveBeenCalled();
    } finally {
      fetcher.mockRestore();
    }
  });

  describe("Gate M4: Mission Design & Approach Analysis Endpoints", () => {
    it("GET /api/missions/capabilities returns M4 capabilities", async () => {
      const res = await getMissionCapabilities();
      expect(res.status).toBe(200);
      const data = await res.json();
      expect(data.capabilities.mission_geometry).toBe(true);
      expect(data.capabilities.approach_corridor).toBe(true);
      expect(data.capabilities.target_visibility).toBe(true);
      expect(data.capabilities.communication_visibility).toBe(true);
      expect(data.capabilities.operational_windows).toBe(true);
    });

    it("GET /api/missions/analyze returns mission analysis result for candidate", async () => {
      const req = new NextRequest(
        "http://localhost:3000/api/missions/analyze?candidateId=CANDIDATE_SHACKLETON_PEAK_A"
      );
      const res = await getMissionAnalyze(req);
      expect(res.status).toBe(200);
      const data = await res.json();
      expect(data.result.missionId).toBe("MISSION_SHACKLETON_APPROACH_V1");
      expect(data.result.approachCorridor.corridorWidthM).toBe(1000.0);
      expect(data.result.targetVisibility.fractionClear).toBe(1.0);
      expect(data.result.communication[0].visibilityPercentage).toBe(100.0);
      expect(data.result.operationalWindows.candidateWindows.length).toBeGreaterThanOrEqual(1);
      expect(data.result.provenance.sha256Digest).toBeDefined();
    });

    it("POST /api/missions/analyze returns 422 for invalid request and 503 fail-closed when offline", async () => {
      const badReq = new NextRequest("http://localhost:3000/api/missions/analyze", {
        method: "POST",
        body: JSON.stringify({ invalid: true })
      });
      const badRes = await postMissionAnalyze(badReq);
      expect(badRes.status).toBe(422);

      const fetcher = vi.spyOn(globalThis, "fetch");
      try {
        fetcher.mockResolvedValueOnce(
          Response.json({
            mission_id: "TEST_M4_LIVE",
            target_candidate_id: "CANDIDATE_SHACKLETON_PEAK_A",
            is_feasible: true
          })
        );
        // Construct minimal valid request conforming to mission-design.schema.json
        const validPayload = {
          mission_id: "MISSION_TEST_M4",
          mission_name: "Test M4",
          target_candidate_id: "CANDIDATE_SHACKLETON_PEAK_A",
          target_latitude_deg: -89.54,
          target_longitude_deg: 0.0,
          target_elevation_m: 0.0,
          target_polar_stereo_x_m: 0.0,
          target_polar_stereo_y_m: 0.0,
          reference_epoch_utc: "2026-03-01T00:00:00Z",
          analysis_start_utc: "2026-03-01T00:00:00Z",
          analysis_end_utc: "2026-03-01T02:00:00Z",
          analysis_step_sec: 60.0,
          spacecraft_trajectory: {
            trajectory_id: "TRAJ_01",
            source_description: "Reference Approach Trajectory",
            frame: "MOON_ME",
            interpolation_method: "LINEAR",
            start_epoch_utc: "2026-03-01T00:00:00Z",
            end_epoch_utc: "2026-03-01T02:00:00Z",
            start_epoch_et: 825638400.0,
            end_epoch_et: 825645600.0,
            states: [
              {
                epoch_utc: "2026-03-01T00:00:00Z",
                epoch_et: 825638400.0,
                position_m: [-2000.0, 0.0, 500.0],
                velocity_mps: [15.0, 0.0, -1.0],
                frame: "MOON_ME"
              },
              {
                epoch_utc: "2026-03-01T02:00:00Z",
                epoch_et: 825645600.0,
                position_m: [0.0, 0.0, 0.0],
                velocity_mps: [0.0, 0.0, 0.0],
                frame: "MOON_ME"
              }
            ]
          },
          communication_endpoints: [],
          constraints: []
        };
        const liveReq = new NextRequest("http://localhost:3000/api/missions/analyze", {
          method: "POST",
          body: JSON.stringify(validPayload)
        });
        const liveRes = await postMissionAnalyze(liveReq);
        expect(liveRes.status).toBe(200);
        const liveData = await liveRes.json();
        expect(liveData.backend_live_connected).toBe(true);
        expect(liveData.capability_status).toBe("ACTIVE_EMPIRICAL");
      } finally {
        fetcher.mockRestore();
      }
    });
  });

  describe("Gate M5: Full-Mission Simulation & Scenario Evaluation Endpoints", () => {
    it("GET /api/missions/simulate returns benchmark simulation for candidate", async () => {
      const req = new NextRequest(
        "http://localhost:3000/api/missions/simulate?candidateId=CANDIDATE_SHACKLETON_PEAK_A"
      );
      const res = await getMissionSimulate(req);
      expect(res.status).toBe(200);
      const data = await res.json();
      expect(data.result.simulationId).toBe("SIM_SHACKLETON_BASELINE_001");
      expect(data.result.feasibilityStatus).toBe("FEASIBLE");
      expect(data.result.timeline.length).toBeGreaterThanOrEqual(1);
      expect(data.result.constraints.length).toBeGreaterThanOrEqual(1);
    });

    it("POST /api/missions/simulate forwards to simulator or returns 503 fail-closed when offline", async () => {
      const reqOffline = new NextRequest("http://localhost:3000/api/missions/simulate", {
        method: "POST",
        body: JSON.stringify({ scenario_id: "SCENARIO_TEST" })
      });
      const resOffline = await postMissionSimulate(reqOffline);
      expect(resOffline.status).toBe(503);

      const fetcher = vi.spyOn(globalThis, "fetch");
      try {
        fetcher.mockResolvedValueOnce(
          Response.json({
            simulation_id: "SIM_LIVE_123",
            feasibility_status: "FEASIBLE"
          })
        );
        const liveReq = new NextRequest("http://localhost:3000/api/missions/simulate", {
          method: "POST",
          body: JSON.stringify({ scenario_id: "SCENARIO_TEST" })
        });
        const liveRes = await postMissionSimulate(liveReq);
        expect(liveRes.status).toBe(200);
        const liveData = await liveRes.json();
        expect(liveData.backend_live_connected).toBe(true);
        expect(liveData.capability_status).toBe("ACTIVE_EMPIRICAL");
      } finally {
        fetcher.mockRestore();
      }
    });

    it("GET /api/missions/capabilities exposes M6 public exposure governance status and security headers", async () => {
      const res = getMissionCapabilities();
      expect(res.status).toBe(200);
      expect(res.headers.get("Cache-Control")).toBe("no-store, private");
      expect(res.headers.get("X-Content-Type-Options")).toBe("nosniff");
      const data = await res.json();
      expect(data.m6_public_exposure_enforced).toBe(true);
      expect(data.export_pipeline_active).toBe(true);
      expect(data.redistribution_governance).toBe("M6_FAIL_CLOSED_DISSEMINATION");
    });

    it("POST /api/missions/export fails validation on missing payload", async () => {
      const req = new NextRequest("http://localhost:3000/api/missions/export", {
        method: "POST",
        body: JSON.stringify({ scenario: {} }),
      });
      const res = await postMissionExport(req);
      expect(res.status).toBe(422);
      expect(res.headers.get("Cache-Control")).toBe("no-store, private");
    });

    it("POST /api/missions/export fails closed with 503 when simulator backend offline", async () => {
      const req = new NextRequest("http://localhost:3000/api/missions/export", {
        method: "POST",
        body: JSON.stringify({ scenario: { id: "1" }, report: { id: "2" } }),
      });
      const res = await postMissionExport(req);
      expect(res.status).toBe(503);
      expect(res.headers.get("Cache-Control")).toBe("no-store, private");
      const data = await res.json();
      expect(data.capability_status).toBe("UNAVAILABLE");
    });

    it("POST /api/missions/export forwards verified JSON and Markdown flight dossiers with security headers", async () => {
      const fetcher = vi.spyOn(globalThis, "fetch");
      try {
        // Test JSON export forwarding
        fetcher.mockResolvedValueOnce(
          new Response(JSON.stringify({ format_version: "AURORA-M6-FLIGHT-PACKET-V1.0", integrity: { sha256_digest: "hash123" } }), {
            status: 200,
            headers: {
              "Content-Type": "application/json",
              "Content-Disposition": 'attachment; filename="aurora_flight_package_TEST.json"',
            },
          })
        );

        const reqJson = new NextRequest("http://localhost:3000/api/missions/export", {
          method: "POST",
          body: JSON.stringify({ scenario: { id: "1" }, report: { id: "2" }, format: "json" }),
        });
        const resJson = await postMissionExport(reqJson);
        expect(resJson.status).toBe(200);
        expect(resJson.headers.get("Cache-Control")).toBe("no-store, private");
        expect(resJson.headers.get("X-Aurora-Provenance-Verified")).toBe("true");
        const jsonData = await resJson.json();
        expect(jsonData.format_version).toBe("AURORA-M6-FLIGHT-PACKET-V1.0");

        // Test Markdown export forwarding
        fetcher.mockResolvedValueOnce(
          new Response("# Mission Dossier\nSha-256: hash123", {
            status: 200,
            headers: {
              "Content-Type": "text/markdown",
              "Content-Disposition": 'attachment; filename="aurora_mission_dossier_TEST.md"',
            },
          })
        );

        const reqMd = new NextRequest("http://localhost:3000/api/missions/export", {
          method: "POST",
          body: JSON.stringify({ scenario: { id: "1" }, report: { id: "2" }, format: "markdown" }),
        });
        const resMd = await postMissionExport(reqMd);
        expect(resMd.status).toBe(200);
        expect(resMd.headers.get("Content-Type")).toContain("text/markdown");
        expect(resMd.headers.get("Cache-Control")).toBe("no-store, private");
        const mdText = await resMd.text();
        expect(mdText).toContain("# Mission Dossier");
      } finally {
        fetcher.mockRestore();
      }
    });

    it("POST /api/missions/export preserves fail-closed 403 on restricted redistribution datasets", async () => {
      const fetcher = vi.spyOn(globalThis, "fetch");
      try {
        fetcher.mockResolvedValueOnce(
          new Response(
            JSON.stringify({
              code: "redistribution_restricted",
              message: "Public egress denied: Restricted research tier.",
            }),
            {
              status: 403,
              headers: { "Content-Type": "application/json" },
            }
          )
        );

        const reqRestricted = new NextRequest("http://localhost:3000/api/missions/export", {
          method: "POST",
          body: JSON.stringify({ scenario: { id: "1" }, report: { id: "2" } }),
        });
        const resRestricted = await postMissionExport(reqRestricted);
        expect(resRestricted.status).toBe(403);
        expect(resRestricted.headers.get("Cache-Control")).toBe("no-store, private");
        const errorData = await resRestricted.json();
        expect(errorData.code).toBe("redistribution_restricted");
      } finally {
        fetcher.mockRestore();
      }
    });
  });

  describe("Gate M7: Multi-Candidate Pareto Trade Study Endpoints", () => {
    it("GET /api/missions/trade-study returns available stakeholder postures with security headers", async () => {
      const res = await getMissionTradeStudy();
      expect(res.status).toBe(200);
      expect(res.headers.get("Cache-Control")).toBe("no-store, private");
      expect(res.headers.get("X-Content-Type-Options")).toBe("nosniff");
      expect(res.headers.get("X-Aurora-Provenance-Verified")).toBe("true");
      const data = await res.json();
      expect(data.postures.length).toBeGreaterThanOrEqual(4);
      expect(data.postures.map((p: { id: string }) => p.id)).toContain("BALANCED_BASELINE");
      expect(data.postures.map((p: { id: string }) => p.id)).toContain("SAFETY_CONSERVATIVE");
    });

    it("POST /api/missions/trade-study returns benchmark trade study with Pareto ranking when simulator offline", async () => {
      const req = new NextRequest("http://localhost:3000/api/missions/trade-study", {
        method: "POST",
        body: JSON.stringify({
          posture: "BALANCED_BASELINE",
          baseline_candidate_id: "CANDIDATE_SHACKLETON_PEAK_A",
        }),
      });
      const res = await postMissionTradeStudy(req);
      expect(res.status).toBe(200);
      expect(res.headers.get("Cache-Control")).toBe("no-store, private");
      expect(res.headers.get("X-Aurora-Provenance-Verified")).toBe("true");
      const data = await res.json();
      expect(data.active_posture).toBe("BALANCED_BASELINE");
      expect(data.candidates.length).toBeGreaterThanOrEqual(4);
      expect(data.pareto_frontier_candidate_ids.length).toBeGreaterThanOrEqual(1);
      expect(data.recommended_candidate_id).toBeDefined();
    });

    it("POST /api/missions/trade-study forwards to live simulator when available and returns JSON", async () => {
      const fetcher = vi.spyOn(globalThis, "fetch");
      try {
        fetcher.mockResolvedValueOnce(
          new Response(
            JSON.stringify({
              trade_study_id: "TS-LIVE-M7-001",
              active_posture: "SAFETY_CONSERVATIVE",
              baseline_candidate_id: "CANDIDATE_MALAPERT_PLATEAU_C",
              recommended_candidate_id: "CANDIDATE_MALAPERT_PLATEAU_C",
              candidates: [],
              pareto_frontier_candidate_ids: ["CANDIDATE_MALAPERT_PLATEAU_C"],
              provenance_digest: "sha256-mock-digest",
            }),
            {
              status: 200,
              headers: { "Content-Type": "application/json" },
            }
          )
        );

        const req = new NextRequest("http://localhost:3000/api/missions/trade-study", {
          method: "POST",
          body: JSON.stringify({
            posture: "SAFETY_CONSERVATIVE",
            baseline_candidate_id: "CANDIDATE_MALAPERT_PLATEAU_C",
          }),
        });
        const res = await postMissionTradeStudy(req);
        expect(res.status).toBe(200);
        expect(res.headers.get("X-Aurora-Provenance-Verified")).toBe("true");
        const data = await res.json();
        expect(data.trade_study_id).toBe("TS-LIVE-M7-001");
        expect(data.recommended_candidate_id).toBe("CANDIDATE_MALAPERT_PLATEAU_C");
      } finally {
        fetcher.mockRestore();
      }
    });

    it("POST /api/missions/trade-study exports verified Markdown report when format=markdown", async () => {
      const fetcher = vi.spyOn(globalThis, "fetch");
      try {
        fetcher.mockResolvedValueOnce(
          new Response("# Project Aurora: Lunar Landing Site Trade Study Report\nDigest: sha256-test", {
            status: 200,
            headers: { "Content-Type": "text/markdown" },
          })
        );

        const req = new NextRequest("http://localhost:3000/api/missions/trade-study", {
          method: "POST",
          body: JSON.stringify({
            posture: "SCIENCE_MAXIMIZED",
            format: "markdown",
          }),
        });
        const res = await postMissionTradeStudy(req);
        expect(res.status).toBe(200);
        expect(res.headers.get("Content-Type")).toContain("text/markdown");
        const text = await res.text();
        expect(text).toContain("# Project Aurora: Lunar Landing Site Trade Study Report");
      } finally {
        fetcher.mockRestore();
      }
    });

    it("POST /api/missions/trade-study returns 400 for invalid JSON", async () => {
      const req = new NextRequest("http://localhost:3000/api/missions/trade-study", {
        method: "POST",
        body: "invalid-json{",
      });
      const res = await postMissionTradeStudy(req);
      expect(res.status).toBe(400);
    });
  });
});
