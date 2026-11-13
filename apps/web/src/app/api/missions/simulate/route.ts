import { NextRequest, NextResponse } from "next/server";
import { BENCHMARK_MISSION_SIMULATION } from "@/lib/explorer/data";
import { checkSimulatorRuntime } from "@/app/api/explorer/status/route";

export async function GET(request: NextRequest) {
  const { searchParams } = new URL(request.url);
  const candidateId = searchParams.get("candidateId") ?? "CANDIDATE_SHACKLETON_PEAK_A";

  const benchmarkResult =
    BENCHMARK_MISSION_SIMULATION[candidateId] ??
    BENCHMARK_MISSION_SIMULATION["CANDIDATE_SHACKLETON_PEAK_A"];

  if (!benchmarkResult) {
    return NextResponse.json(
      { error: `No mission simulation found for candidate ${candidateId}` },
      { status: 404 }
    );
  }

  return NextResponse.json({
    result: benchmarkResult,
    capability_status: "BENCHMARK_ONLY",
    backend_live_connected: false,
    data_source_mode: "REFERENCE_BENCHMARK_PRESET",
    disclaimer:
      "Mission simulation results represent static benchmark presets. Live dynamic simulation requires connecting to Python MissionSimulationService.",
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
      { error: "Invalid JSON request body in mission simulation request" },
      { status: 400 }
    );
  }

  if (runtime.connected) {
    try {
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 10000); // 10s timeout
      const res = await fetch(`${origin}/api/v1/simulation/scenarios/simulate`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(body),
        signal: controller.signal
      });
      clearTimeout(timeoutId);

      if (res.ok) {
        const data = await res.json();
        return NextResponse.json({
          result: data,
          capability_status: "ACTIVE_ANALYTICAL",
          backend_live_connected: true,
          data_source_mode: "LIVE_SIMULATOR_BACKEND",
          timestamp_utc: new Date().toISOString()
        });
      } else {
        const errDetail = await res.text();
        return NextResponse.json(
          {
            error: `Simulator simulation error (${res.status}): ${errDetail}`,
            capability_status: "FAIL_CLOSED"
          },
          { status: res.status }
        );
      }
    } catch (fetchErr) {
      // Fail-closed fallback to transparent benchmark preset
      console.warn("Backend simulator simulation fetch failed:", fetchErr);
    }
  }

  // Fail-closed / unconfigured mode: return reference preset
  const candidateId = (body as { landing_site?: { candidate_id?: string } })?.landing_site?.candidate_id ?? "CANDIDATE_SHACKLETON_PEAK_A";
  const benchmarkResult =
    BENCHMARK_MISSION_SIMULATION[candidateId] ??
    BENCHMARK_MISSION_SIMULATION["CANDIDATE_SHACKLETON_PEAK_A"];

  return NextResponse.json({
    result: benchmarkResult,
    capability_status: "BENCHMARK_ONLY",
    backend_live_connected: false,
    data_source_mode: "REFERENCE_BENCHMARK_PRESET",
    disclaimer:
      "Python simulation engine offline or unreachable. Results represent static reference benchmark presets.",
    timestamp_utc: new Date().toISOString()
  });
}
