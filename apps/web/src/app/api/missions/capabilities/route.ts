import { NextResponse } from "next/server";

export function GET() {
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
    m6_public_exposure_enforced: true,
    redistribution_governance: "M6_FAIL_CLOSED_DISSEMINATION",
    export_pipeline_active: true,
    cache_policy: "no-store, private",
    disclaimer:
      "Mission design service running in reference benchmark preset mode. Live custom trajectory analysis requires local Python simulator service with SPICE kernels and LOLA DEMs.",
    timestamp_utc: new Date().toISOString()
  }, {
    headers: {
      "Cache-Control": "no-store, private",
      "X-Content-Type-Options": "nosniff"
    }
  });
}
