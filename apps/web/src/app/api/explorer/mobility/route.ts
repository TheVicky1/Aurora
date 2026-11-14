import { NextResponse } from "next/server";
import { ROVER_PROFILES, TRAVERSE_ROUTES } from "@/lib/explorer/data";

export async function GET() {
  return NextResponse.json({
    rover_profiles: ROVER_PROFILES,
    traverse_routes: TRAVERSE_ROUTES,
    capability_status: "BENCHMARK_ONLY",
    backend_live_connected: false,
    physics_rules: {
      downhill_energy_regeneration: false,
      braking_model: "DISSIPATIVE_MECHANICAL_POWER_CLAMP_ZERO",
      power_clamp: "P_mech = max(0.0, P_mech)"
    },
    disclaimer:
      "Traverse routes and profiles represent illustrative, unvalidated benchmark presets. Real-time dynamic pathfinding requires connecting to Python G7 SurfaceMobilityService.",
    timestamp_utc: new Date().toISOString()
  });
}
