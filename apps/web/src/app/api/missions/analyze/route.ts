import { NextRequest, NextResponse } from "next/server";
import { BENCHMARK_MISSION_ANALYSIS } from "@/lib/explorer/data";
import { validateMissionRequest } from "@/lib/explorer/mission-contract";

export async function GET(request: NextRequest) {
  const candidateId = new URL(request.url).searchParams.get("candidateId");
  if (!candidateId) return NextResponse.json({ error: "candidateId is required" }, { status: 400 });
  const result = Object.hasOwn(BENCHMARK_MISSION_ANALYSIS, candidateId) ? BENCHMARK_MISSION_ANALYSIS[candidateId] : undefined;
  if (!result) return NextResponse.json({ error: "No candidate-specific benchmark", capability_status: "UNAVAILABLE" }, { status: 404 });
  if (result.provenance.targetCandidateId !== candidateId) return NextResponse.json({ error: "Benchmark provenance mismatch" }, { status: 502 });
  return NextResponse.json({
    result,
    capability_status: "BENCHMARK_ONLY",
    backend_live_connected: false,
    data_source_mode: "REFERENCE_BENCHMARK_PRESET",
    disclaimer: "Static illustrative benchmark; current controls do not recompute this record."
  });
}

export async function POST(request: NextRequest) {
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON" }, { status: 400 });
  }

  if (!validateMissionRequest(body)) {
    return NextResponse.json(
      { error: "Invalid canonical M4 request", details: validateMissionRequest.errors },
      { status: 422 }
    );
  }

  const origin = process.env.SIMULATOR_INTERNAL_ORIGIN ?? "http://127.0.0.1:8000";
  try {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 10000);
    try {
      const res = await fetch(`${origin}/api/v1/missions/analyze`, {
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
      return NextResponse.json({
        result: data,
        capability_status: "ACTIVE_EMPIRICAL",
        backend_live_connected: true,
        data_source_mode: "LIVE_EMPIRICAL_SIMULATION"
      });
    } finally {
      clearTimeout(timeoutId);
    }
  } catch {
    // Fall through to fail-closed public execution gate
  }

  return NextResponse.json(
    {
      capability_status: "UNAVAILABLE",
      error:
        "Approved frame-consistent trajectory and verified UTC/ET conversion required. Public scientific execution remains gated by M6. No benchmark substitution performed."
    },
    { status: 503 }
  );
}
