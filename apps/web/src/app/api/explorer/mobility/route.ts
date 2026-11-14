import { NextResponse } from "next/server";
import { ROVER_PROFILES, TRAVERSE_ROUTES } from "@/lib/explorer/data";

const headers = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" };

export function GET() {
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
      "Traverse routes and profiles represent illustrative, unvalidated benchmark presets. Public G7 route planning is unavailable.",
    timestamp_utc: new Date().toISOString()
  }, { headers });
}
export function POST() {
  return NextResponse.json(
    { error: "CAPABILITY_UNAVAILABLE", message: "Public G7 route planning is unavailable." },
    { status: 503, headers }
  );
}
