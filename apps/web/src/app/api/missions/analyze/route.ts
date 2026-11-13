import { NextRequest, NextResponse } from "next/server";
import { BENCHMARK_MISSION_ANALYSIS } from "@/lib/explorer/data";
import { checkSimulatorRuntime } from "@/app/api/explorer/status/route";

export async function GET(request: NextRequest) {
  const { searchParams } = new URL(request.url);
  const candidateId = searchParams.get("candidateId") ?? "CANDIDATE_SHACKLETON_PEAK_A";

  const benchmarkResult =
    BENCHMARK_MISSION_ANALYSIS[candidateId] ??
    BENCHMARK_MISSION_ANALYSIS["CANDIDATE_SHACKLETON_PEAK_A"];

  if (!benchmarkResult) {
    return NextResponse.json(
      { error: `No mission design analysis found for candidate ${candidateId}` },
      { status: 404 }
    );
  }

  return NextResponse.json({
    result: benchmarkResult,
    capability_status: "BENCHMARK_ONLY",
    backend_live_connected: false,
    data_source_mode: "REFERENCE_BENCHMARK_PRESET",
    disclaimer:
      "Mission design results represent static benchmark presets. Live dynamic analysis requires connecting to Python MissionDesignService.",
    timestamp_utc: new Date().toISOString()
  });
}

export async function POST(request: NextRequest) {
  const runtime = await checkSimulatorRuntime();
  const origin = process.env.SIMULATOR_INTERNAL_ORIGIN ?? "http://127.0.0.1:8000";

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json(
      { error: "Invalid JSON request body in mission analysis request" },
      { status: 400 }
    );
  }

  if (runtime.connected) {
    try {
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 10000); // 10s wait for simulation
      const res = await fetch(`${origin}/api/v1/missions/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(body),
        signal: controller.signal
      });
      clearTimeout(timeoutId);

      if (res.ok) {
        const data = await res.json();
        const ephemModel = data.provenance?.ephemeris_model_used ?? "UNKNOWN";
        const terrainSource = data.provenance?.terrain_source_used ?? "NONE_UNPROVIDED";
        const coverage = data.approach_corridor?.spatial_coverage_fraction ?? 0;

        const isEmpiricalTerrain = terrainSource.includes("LOLA") && coverage > 0;
        const isSpiceEphemeris = ephemModel === "SPICE_DE421";

        let capabilityStatus = "ACTIVE_ANALYTICAL";
        let dataSourceMode = "LIVE_ANALYTICAL_SIMULATION";

        if (isEmpiricalTerrain && isSpiceEphemeris) {
          capabilityStatus = "ACTIVE_EMPIRICAL";
          dataSourceMode = "LIVE_EMPIRICAL_SIMULATION";
        } else if (isEmpiricalTerrain || isSpiceEphemeris) {
          capabilityStatus = "ACTIVE_HYBRID";
          dataSourceMode = "LIVE_HYBRID_SIMULATION";
        } else {
          capabilityStatus = "ACTIVE_ANALYTICAL";
          dataSourceMode = "LIVE_ANALYTICAL_SIMULATION";
        }

        return NextResponse.json({
          result: data,
          capability_status: capabilityStatus,
          backend_live_connected: true,
          data_source_mode: dataSourceMode,
          ephemeris_model_used: ephemModel,
          terrain_source_used: terrainSource,
          timestamp_utc: new Date().toISOString()
        });
      }

      const errText = await res.text();
      return NextResponse.json(
        {
          error: "Simulator mission analysis returned error",
          simulator_status: res.status,
          details: errText
        },
        { status: res.status }
      );
    } catch (err) {
      return NextResponse.json(
        {
          error: "Failed to communicate with live simulator service",
          details: err instanceof Error ? err.message : String(err)
        },
        { status: 502 }
      );
    }
  }

  // Simulator offline: check if requested target matches a benchmark
  const targetId = (body as { target_candidate_id?: string })?.target_candidate_id;
  const benchmarkResult = targetId ? BENCHMARK_MISSION_ANALYSIS[targetId] : undefined;

  if (benchmarkResult) {
    return NextResponse.json({
      result: benchmarkResult,
      capability_status: "BENCHMARK_ONLY",
      backend_live_connected: false,
      data_source_mode: "BENCHMARK_ONLY",
      disclaimer:
        "Live simulator is offline. Returning reference benchmark mission analysis for candidate.",
      timestamp_utc: new Date().toISOString()
    });
  }

  return NextResponse.json(
    {
      error: "Simulator service is unavailable and requested candidate has no preset benchmark",
      capability_status: "UNAVAILABLE",
      backend_live_connected: false,
      data_source_mode: "UNAVAILABLE",
      fail_closed_reason: runtime.reason ?? "Simulator unreachable"
    },
    { status: 503 }
  );
}

