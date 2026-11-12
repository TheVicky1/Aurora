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
    data_source_mode: "REFERENCE_BENCHMARK_PRESET",
    hard_constraint_rule: "Scores strictly withheld (null) when mandatory constraints fail",
    timestamp_utc: new Date().toISOString()
  });
}
