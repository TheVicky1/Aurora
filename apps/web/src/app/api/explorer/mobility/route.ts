import { NextRequest, NextResponse } from "next/server";
import { ROVER_PROFILES, TRAVERSE_ROUTES } from "@/lib/explorer/data";

interface SimulatorMobilityCapabilities {
  status: string;
  service: string;
  version: string;
  supported_rover_profile_ids: string[];
  supported_algorithms: string[];
  physics_model: {
    gravitational_acceleration_m_s2: number;
    dissipative_mechanical_braking: boolean;
    regenerative_braking: boolean;
    power_formula: string;
    continuous_hotel_load: boolean;
    diagonal_corner_cutting_prevention: boolean;
    slope_speed_modulation: boolean;
  };
  rover_profiles?: Record<string, unknown>;
  supported_candidate_ids?: string[];
  real_data_execution?: boolean;
  warnings?: string[];
}

async function checkSimulatorMobility(): Promise<{
  connected: boolean;
  capabilities?: SimulatorMobilityCapabilities;
}> {
  const origin = process.env.SIMULATOR_INTERNAL_ORIGIN ?? "http://127.0.0.1:8000";
  try {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 800);
    try {
      const res = await fetch(`${origin}/api/v1/mobility/capabilities`, {
        signal: controller.signal,
        headers: { Accept: "application/json" }
      });
      if (!res.ok) {
        return { connected: false };
      }
      const data = (await res.json()) as SimulatorMobilityCapabilities;
      return { connected: true, capabilities: data };
    } finally {
      clearTimeout(timeoutId);
    }
  } catch {
    return { connected: false };
  }
}

export async function GET() {
  const { connected, capabilities } = await checkSimulatorMobility();

  if (connected && capabilities) {
    return NextResponse.json({
      rover_profiles: ROVER_PROFILES,
      traverse_routes: TRAVERSE_ROUTES,
      capability_status: "ACTIVE",
      backend_live_connected: true,
      simulator_capabilities: capabilities,
      physics_rules: {
        downhill_energy_regeneration: capabilities.physics_model.regenerative_braking,
        braking_model: capabilities.physics_model.dissipative_mechanical_braking
          ? "DISSIPATIVE_MECHANICAL_POWER_CLAMP_ZERO"
          : "UNCONSTRAINED",
        power_clamp: capabilities.physics_model.power_formula
      },
      disclaimer:
        "Surface mobility engine connected to Python G7 SurfaceMobilityService with mechanistic power and A* pathfinding.",
      timestamp_utc: new Date().toISOString()
    });
  }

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

export async function POST(request: NextRequest) {
  const origin = process.env.SIMULATOR_INTERNAL_ORIGIN ?? "http://127.0.0.1:8000";
  try {
    const body = await request.json();
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 10000);
    try {
      const res = await fetch(`${origin}/api/v1/mobility/plan`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json"
        },
        body: JSON.stringify(body),
        signal: controller.signal
      });

      if (!res.ok) {
        const errorText = await res.text();
        return new NextResponse(errorText, {
          status: res.status,
          headers: { "Content-Type": "application/json" }
        });
      }

      const data = await res.json();
      return NextResponse.json(data);
    } finally {
      clearTimeout(timeoutId);
    }
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : "Simulator offline";
    return NextResponse.json(
      {
        error: "SIMULATOR_UNAVAILABLE",
        message: `Failed to communicate with mobility simulator: ${message}`
      },
      { status: 503 }
    );
  }
}
