import { NextRequest, NextResponse } from "next/server";
import { LANDING_CANDIDATES } from "@/lib/explorer/data";

export async function GET(request: NextRequest) {
  const { searchParams } = new URL(request.url);
  const regionId = searchParams.get("regionId");

  let candidates = LANDING_CANDIDATES;
  if (regionId) {
    candidates = candidates.filter((c) => c.regionId === regionId);
  }

  return NextResponse.json({
    candidates,
    count: candidates.length,
    capability_status: "BENCHMARK_ONLY",
    backend_live_connected: false,
    data_source_mode: "REFERENCE_BENCHMARK_PRESET",
    hard_constraint_rule: "Scores strictly withheld (null) when mandatory constraints fail",
    disclaimer:
      "Records represent static benchmark presets. Real-time dynamic site qualification requires connecting to Python G6 SuitabilityScoringEngine.",
    timestamp_utc: new Date().toISOString()
  });
}
