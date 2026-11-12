import { NextResponse } from "next/server";

export async function GET() {
  return NextResponse.json({
    status: "ONLINE",
    system: "Project Aurora // Integrated Lunar Mission Explorer",
    version: "G8.1.0",
    gates: {
      G3_terrain: { status: "ACTIVE", dataset: "LOLA_20M", resolutionM: 20 },
      G4_spice_geometry: { status: "ACTIVE", kernel_set: "DE421", frame: "MOON_PA_DE421" },
      G5_illumination: { status: "ACTIVE", model: "TERRAIN_HORIZON_SHADOWS", psr_tracked: true },
      G6_landing_assessment: { status: "ACTIVE", two_stage_gate: true, hard_constraints_enforced: true },
      G7_surface_mobility: { status: "ACTIVE", rover_physics: "DISSIPATIVE_BRAKING", pathfinding: "ASTAR_8DIR" },
      G8_mission_explorer: { status: "ACTIVE", views: ["3d_globe", "3d_terrain", "2d_map"] }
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
    disclaimer:
      "Telemetry is derived from empirical LOLA South Pole DEMs and SPICE DE421 ephemeris benchmarks. Ad-hoc online simulation requires staging full SPICE kernels in local simulator service.",
    timestamp_utc: new Date().toISOString()
  });
}
