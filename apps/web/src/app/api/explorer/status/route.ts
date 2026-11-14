import { NextResponse } from "next/server";
import { readBoundedJson } from "@/lib/bounded-json";
import { simulatorOrigin } from "@/lib/simulator-origin";

interface SimulatorRuntimeStatus {
  connected: boolean;
  spiceEphemeris: boolean;
  terrainHorizon: boolean;
  reason?: string;
}

export async function checkSimulatorRuntime(): Promise<SimulatorRuntimeStatus> {
  try {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 800);
    try {
      const res = await fetch(`${simulatorOrigin()}/api/v1/capabilities`, {
        signal: controller.signal, redirect: "error", cache: "no-store",
        headers: { Accept: "application/json" }
      });
      if (!res.ok) {
        void res.body?.cancel().catch(() => {});
        return {
          connected: false,
          spiceEphemeris: false,
          terrainHorizon: false,
          reason: `Simulator responded with HTTP ${res.status}`
        };
      }
      const data = await readBoundedJson(res, 16 * 1024, controller.signal);
      if (!data || typeof data !== "object" || !("spice_ephemeris" in data) ||
          !("terrain_horizon" in data) || typeof data.spice_ephemeris !== "boolean" ||
          typeof data.terrain_horizon !== "boolean") throw new Error("Invalid capabilities");
      return {
        connected: true,
        spiceEphemeris: data?.spice_ephemeris === true,
        terrainHorizon: data?.terrain_horizon === true,
        reason: "Simulator reported its runtime capabilities"
      };
    } finally {
      clearTimeout(timeoutId);
    }
  } catch {
    return {
      connected: false,
      spiceEphemeris: false,
      terrainHorizon: false,
      reason: "Simulator service offline"
    };
  }
}

export async function GET() {
  const runtime = await checkSimulatorRuntime();
  const gates = {
        G3_terrain: {
          status: "BENCHMARK_ONLY",
          operational_source: "STATIC_DEM_PRESET",
          live_simulator_ready: false
        },
        G4_spice_geometry: {
          status: "BENCHMARK_ONLY",
          operational_source: "STATIC_EPHEMERIS_PRESET",
          live_spice_ready: false
        },
        G8_mission_explorer: {
          status: "ACTIVE_BENCHMARK_EXPLORER",
          views: ["3d_globe", "3d_terrain", "2d_map"],
          live_simulation_ready: false
        },
        M4_mission_design: {
          status: "BENCHMARK_ONLY",
          operational_source: "PRESET_BENCHMARK_ANALYSIS",
          corridor_analysis: true,
          spacecraft_visibility: true,
          communication_los: true,
          operational_windows: true,
          live_python_engine_ready: false
        },
        M5_mission_simulation: {
          status: "BENCHMARK_ONLY",
          operational_source: "PRESET_BENCHMARK_SIMULATION",
          scenario_simulation: true,
          multi_scenario_comparison: true,
          sensitivity_analysis: true,
          live_python_engine_ready: false
        }
      };

  return NextResponse.json({
    status: "ONLINE",
    system: "Project Aurora // Integrated Lunar Mission Explorer",
    version: "G8.1.0",
    service_boundary_mode: "BENCHMARK_PRESET_MODE",
    backend_simulator: {
      connected: runtime.connected,
      spice_ephemeris: runtime.spiceEphemeris,
      terrain_horizon: runtime.terrainHorizon,
      fail_closed_reason: runtime.reason ?? null
    },
    gates: {
      ...gates,
      G5_illumination: {
        status: "BENCHMARK_ONLY",
        operational_source: "STATIC_HORIZON_BENCHMARK",
        live_horizon_ready: false
      },
      G7_surface_mobility: {
        status: "BENCHMARK_ONLY",
        operational_source: "PRESET_BENCHMARK_ROUTES",
        live_python_engine_ready: false
      },
      G6_landing_assessment: {
        status: "BENCHMARK_ONLY",
        operational_source: "PRESET_BENCHMARK_RECORDS",
        live_python_engine_ready: false,
        capabilities_path: "/api/v1/assessments/g6/capabilities"
      }
    },
    crs: {
      name: "IAU_LUNAR_SOUTH_POLE_POLAR_STEREOGRAPHIC",
      projection: "Polar Stereographic (Variant A)",
      reference_ellipsoid: "Sphere (R=1737400.0 m)",
      central_meridian_deg: 0.0,
      standard_parallel_deg: -90.0,
      units: "meters"
    },
    data_source_mode: "REFERENCE_BENCHMARK_PRESET",
    disclaimer: "Explorer uses benchmark presets and explicitly labeled synthetic G6 evidence. Public scientific execution is gated.",
    timestamp_utc: new Date().toISOString()
  });
}
