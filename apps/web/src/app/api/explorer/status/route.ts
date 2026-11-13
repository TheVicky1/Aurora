import { NextResponse } from "next/server";

interface SimulatorRuntimeStatus {
  connected: boolean;
  spiceEphemeris: boolean;
  terrainHorizon: boolean;
  reason?: string;
}

export async function checkSimulatorRuntime(): Promise<SimulatorRuntimeStatus> {
  const origin = process.env.SIMULATOR_INTERNAL_ORIGIN ?? "http://127.0.0.1:8000";
  try {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 800);
    try {
      const res = await fetch(`${origin}/api/v1/capabilities`, {
        signal: controller.signal,
        headers: { Accept: "application/json" }
      });
      if (!res.ok) {
        return {
          connected: false,
          spiceEphemeris: false,
          terrainHorizon: false,
          reason: `Simulator responded with HTTP ${res.status}`
        };
      }
      const data = await res.json();
      return {
        connected: true,
        spiceEphemeris: Boolean(data?.spice_ephemeris),
        terrainHorizon: Boolean(data?.terrain_horizon),
        reason: data?.reason
      };
    } finally {
      clearTimeout(timeoutId);
    }
  } catch (err) {
    return {
      connected: false,
      spiceEphemeris: false,
      terrainHorizon: false,
      reason: err instanceof Error ? err.message : "Simulator service offline"
    };
  }
}

export async function GET() {
  const runtime = await checkSimulatorRuntime();
  const liveActive = runtime.connected && runtime.spiceEphemeris && runtime.terrainHorizon;

  const gates = liveActive
    ? {
        G3_terrain: {
          status: "ACTIVE",
          dataset: "LOLA_20M",
          resolutionM: 20,
          live_connected: true
        },
        G4_spice_geometry: {
          status: "ACTIVE",
          kernel_set: "DE421",
          frame: "MOON_PA_DE421",
          live_connected: true
        },
        G5_illumination: {
          status: "ACTIVE",
          model: "TERRAIN_HORIZON_SHADOWS",
          psr_tracked: true,
          live_connected: true
        },
        G6_landing_assessment: {
          status: "ACTIVE",
          two_stage_gate: true,
          hard_constraints_enforced: true,
          live_connected: true
        },
        G7_surface_mobility: {
          status: "ACTIVE",
          rover_physics: "DISSIPATIVE_BRAKING",
          pathfinding: "ASTAR_8DIR",
          live_connected: true
        },
        G8_mission_explorer: {
          status: "ACTIVE",
          views: ["3d_globe", "3d_terrain", "2d_map"],
          live_simulation_ready: true
        },
        M4_mission_design: {
          status: "ACTIVE",
          corridor_analysis: true,
          spacecraft_visibility: true,
          communication_los: true,
          operational_windows: true,
          live_connected: true
        },
        M5_mission_simulation: {
          status: "ACTIVE",
          scenario_simulation: true,
          multi_scenario_comparison: true,
          sensitivity_analysis: true,
          live_connected: true
        }
      }
    : {
        G3_terrain: {
          status: "BENCHMARK_ONLY",
          operational_source: "STATIC_DEM_PRESET",
          dataset: "LOLA_20M",
          resolutionM: 20,
          live_simulator_ready: false
        },
        G4_spice_geometry: {
          status: "BENCHMARK_ONLY",
          operational_source: "STATIC_EPHEMERIS_PRESET",
          kernel_set: "DE421",
          frame: "MOON_PA_DE421",
          live_spice_ready: false
        },
        G5_illumination: {
          status: "BENCHMARK_ONLY",
          operational_source: "STATIC_HORIZON_BENCHMARK",
          model: "TERRAIN_HORIZON_SHADOWS",
          psr_tracked: true,
          live_horizon_ready: false
        },
        G6_landing_assessment: {
          status: "BENCHMARK_ONLY",
          operational_source: "PRESET_BENCHMARK_RECORDS",
          two_stage_gate: true,
          hard_constraints_enforced: true,
          live_python_engine_ready: false
        },
        G7_surface_mobility: {
          status: "BENCHMARK_ONLY",
          operational_source: "PRESET_BENCHMARK_ROUTES",
          rover_physics: "DISSIPATIVE_BRAKING",
          pathfinding: "ASTAR_8DIR",
          live_python_engine_ready: false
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
    service_boundary_mode: liveActive ? "LIVE_SIMULATOR_MODE" : "BENCHMARK_PRESET_MODE",
    backend_simulator: {
      connected: runtime.connected,
      spice_ephemeris: runtime.spiceEphemeris,
      terrain_horizon: runtime.terrainHorizon,
      fail_closed_reason: runtime.reason ?? null
    },
    gates,
    crs: {
      name: "IAU_LUNAR_SOUTH_POLE_POLAR_STEREOGRAPHIC",
      projection: "Polar Stereographic (Variant A)",
      reference_ellipsoid: "Sphere (R=1737400.0 m)",
      central_meridian_deg: 0.0,
      standard_parallel_deg: -90.0,
      units: "meters"
    },
    data_source_mode: liveActive ? "LIVE_EMPIRICAL_SIMULATION" : "REFERENCE_BENCHMARK_PRESET",
    disclaimer: liveActive
      ? "Live SPICE kernels and LOLA DEM terrain simulation active."
      : "Explorer running in benchmark preset mode. Scientific services G3–G7 report BENCHMARK_ONLY. Live ad-hoc simulation requires staging full SPICE kernels and terrain DEMs in local simulator service.",
    timestamp_utc: new Date().toISOString()
  });
}
