import { NextRequest, NextResponse } from "next/server";
import { BENCHMARK_MISSION_SIMULATION } from "@/lib/explorer/data";

export async function GET(request: NextRequest) {
  const candidateId = new URL(request.url).searchParams.get("candidateId");
  if (!candidateId) return NextResponse.json({ error: "candidateId is required" }, { status: 400 });
  const result = Object.hasOwn(BENCHMARK_MISSION_SIMULATION, candidateId) ? BENCHMARK_MISSION_SIMULATION[candidateId] : undefined;
  if (!result) return NextResponse.json({ error: "No candidate-specific benchmark", capability_status: "UNAVAILABLE" }, { status: 404 });
  if (result.provenance.g6CandidateId !== candidateId) return NextResponse.json({ error: "Benchmark provenance mismatch" }, { status: 502 });
  return NextResponse.json({
    result,
    capability_status: "BENCHMARK_ONLY",
    backend_live_connected: false,
    data_source_mode: "REFERENCE_BENCHMARK_PRESET",
    disclaimer: "Static illustrative benchmark; current controls do not recompute this record."
  });
}

export function POST() {
  return NextResponse.json(
    { capability_status: "UNAVAILABLE", error: "CAPABILITY_UNAVAILABLE", message: "Public mission simulation is unavailable." },
    { status: 503, headers: { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" } }
  );
}
