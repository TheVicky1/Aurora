import { NextResponse } from "next/server";
import { ROVER_PROFILES, TRAVERSE_ROUTES } from "@/lib/explorer/data";

export async function GET() {
  return NextResponse.json({
    rover_profiles: ROVER_PROFILES,
    traverse_routes: TRAVERSE_ROUTES,
    physics_rules: {
      downhill_energy_regeneration: false,
      braking_model: "DISSIPATIVE_MECHANICAL_POWER_CLAMP_ZERO",
      power_clamp: "P_mech = max(0.0, P_mech)"
    },
    timestamp_utc: new Date().toISOString()
  });
}
