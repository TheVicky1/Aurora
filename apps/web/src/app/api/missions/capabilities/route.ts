import { NextResponse } from "next/server";
import { checkSimulatorRuntime } from "@/app/api/explorer/status/route";

export async function GET() {
  const runtime = await checkSimulatorRuntime();
  const origin = process.env.SIMULATOR_INTERNAL_ORIGIN ?? "http://127.0.0.1:8000";

  if (runtime.connected) {
    try {
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 1000);
      const res = await fetch(`${origin}/api/v1/missions/capabilities`, {
        signal: controller.signal,
        headers: { Accept: "application/json" }
      });
      clearTimeout(timeoutId);

      if (res.ok) {
        const data = await res.json();
        return NextResponse.json({
          ...data,
          service_boundary_mode: "BENCHMARK_ONLY_PUBLIC_EXECUTION_GATED",
          public_execution_enabled: false,
          backend_live_connected: true
        });
      }
    } catch {
      // Fall through to fallback
    }
  }

  return NextResponse.json({
    status: "BENCHMARK_PRESET_MODE",
    public_execution_enabled: false,
    capability_status: "BENCHMARK_ONLY",
    service: "MISSION_DESIGN_ANALYSIS",
    engines_installed: {
      mission_geometry: true,
      approach_corridor: true,
      target_visibility: true,
      communication_visibility: true,
      operational_windows: true
    },
    live_data_readiness: {
      spice_de421_staged: false,
      lola_20m_dem_staged: false
    },
    capabilities: {
      mission_geometry: true,
      approach_corridor: true,
      target_visibility: true,
      communication_visibility: true,
      operational_windows: true
    },
    backend_live_connected: false,
    disclaimer:
      "Mission design service running in reference benchmark preset mode. Live custom trajectory analysis requires local Python simulator service with SPICE kernels and LOLA DEMs.",
    timestamp_utc: new Date().toISOString()
  });
}

