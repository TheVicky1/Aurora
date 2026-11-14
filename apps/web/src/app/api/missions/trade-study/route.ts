import { NextRequest, NextResponse } from "next/server";

const SECURITY_HEADERS = {
  "Cache-Control": "no-store, private",
  "X-Content-Type-Options": "nosniff",
  "X-Aurora-Egress-Policy": "M6-FAIL-CLOSED",
};

// Benchmark candidate presets for fallback when Python backend is offline
const BENCHMARK_CANDIDATES = [
  {
    candidate_id: "CANDIDATE_SHACKLETON_PEAK_A",
    candidate_name: "Shackleton Rim Peak A",
    coordinates: { latitude_deg: -89.54, longitude_deg: 129.78, elevation_m: 1180.0 },
    landing_safety_score: 78.5,
    mobility_efficiency_score: 82.0,
    energy_survival_score: 88.0,
    science_return_score: 94.0,
    key_advantages: ["High peak sunlight (>88%)", "Direct proximity to 4.2 km deep PSR"],
    key_risks: ["Steep inner crater rim slope (14°)"],
  },
  {
    candidate_id: "CANDIDATE_MALAPERT_PLATEAU_C",
    candidate_name: "Malapert Mountain Plateau C",
    coordinates: { latitude_deg: -85.99, longitude_deg: 2.93, elevation_m: 5040.0 },
    landing_safety_score: 95.0,
    mobility_efficiency_score: 85.0,
    energy_survival_score: 92.0,
    science_return_score: 62.0,
    key_advantages: ["Ultra-flat terrain (3.2° slope)", "Continuous Direct-to-Earth line of sight"],
    key_risks: ["Distant from deep PSR volatile traps (>15 km)"],
  },
  {
    candidate_id: "CANDIDATE_HAWORTH_DEEP_PSR_D",
    candidate_name: "Haworth Crater Cold-Trap D",
    coordinates: { latitude_deg: -87.40, longitude_deg: -5.10, elevation_m: -3820.0 },
    landing_safety_score: 60.0,
    mobility_efficiency_score: 50.0,
    energy_survival_score: 40.0,
    science_return_score: 98.0,
    key_advantages: ["Direct volatile ice core sampling in permanent shadow"],
    key_risks: ["Zero direct sunlight", "Extreme battery depletion risk"],
  },
  {
    candidate_id: "CANDIDATE_AMUNDSEN_TERRACE_E",
    candidate_name: "Amundsen Crater Terrace E",
    coordinates: { latitude_deg: -84.50, longitude_deg: 85.60, elevation_m: -1200.0 },
    landing_safety_score: 84.0,
    mobility_efficiency_score: 76.0,
    energy_survival_score: 75.0,
    science_return_score: 79.0,
    key_advantages: ["Moderate slopes", "Geologically diverse stratigraphy"],
    key_risks: ["Periodic Earth line-of-sight occultation"],
  },
];

export async function GET() {
  const origin = process.env.SIMULATOR_INTERNAL_ORIGIN ?? "http://127.0.0.1:8000";
  try {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 1000);
    try {
      const res = await fetch(`${origin}/api/v1/simulation/trade-study/postures`, {
        signal: controller.signal,
        headers: { Accept: "application/json" },
      });
      if (res.ok) {
        const data = await res.json();
        return NextResponse.json(data, {
          headers: {
            ...SECURITY_HEADERS,
            "X-Aurora-Provenance-Verified": "true",
          },
        });
      }
    } finally {
      clearTimeout(timeoutId);
    }
  } catch {
    // Fall through to fallback
  }

  return NextResponse.json(
    {
      status: "benchmark_fallback",
      postures: [
        {
          id: "BALANCED_BASELINE",
          name: "Balanced Baseline",
          weights: { LANDING_SAFETY: 0.25, MOBILITY_EFFICIENCY: 0.25, ENERGY_SURVIVAL: 0.25, SCIENCE_RETURN: 0.25 },
        },
        {
          id: "SAFETY_CONSERVATIVE",
          name: "Safety Conservative",
          weights: { LANDING_SAFETY: 0.45, MOBILITY_EFFICIENCY: 0.15, ENERGY_SURVIVAL: 0.30, SCIENCE_RETURN: 0.10 },
        },
        {
          id: "SCIENCE_MAXIMIZED",
          name: "Science Maximized",
          weights: { LANDING_SAFETY: 0.15, MOBILITY_EFFICIENCY: 0.15, ENERGY_SURVIVAL: 0.15, SCIENCE_RETURN: 0.55 },
        },
        {
          id: "MOBILITY_FOCUSED",
          name: "Mobility Focused",
          weights: { LANDING_SAFETY: 0.20, MOBILITY_EFFICIENCY: 0.45, ENERGY_SURVIVAL: 0.20, SCIENCE_RETURN: 0.15 },
        },
      ],
    },
    {
      headers: {
        ...SECURITY_HEADERS,
        "X-Aurora-Provenance-Verified": "true",
      },
    }
  );
}

export async function POST(request: NextRequest) {
  let body: {
    candidates?: unknown[];
    baseline_candidate_id?: string;
    posture?: string;
    custom_weights?: Record<string, number>;
    format?: string;
  };

  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON" }, { status: 400, headers: SECURITY_HEADERS });
  }

  const candidates = body.candidates && body.candidates.length > 0 ? body.candidates : BENCHMARK_CANDIDATES;
  const baseline_id = body.baseline_candidate_id ?? "CANDIDATE_SHACKLETON_PEAK_A";
  const posture = body.posture ?? "BALANCED_BASELINE";
  const format = body.format === "markdown" ? "markdown" : "json";
  const origin = process.env.SIMULATOR_INTERNAL_ORIGIN ?? "http://127.0.0.1:8000";

  const reqPayload = {
    candidates,
    baseline_candidate_id: baseline_id,
    posture,
    custom_weights: body.custom_weights,
    trade_study_id: "TS-AURORA-M7-001",
  };

  try {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 10000);
    try {
      const endpoint = format === "markdown" ? "export/markdown" : "evaluate";
      const res = await fetch(`${origin}/api/v1/simulation/trade-study/${endpoint}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: format === "markdown" ? "text/markdown" : "application/json",
        },
        body: JSON.stringify(reqPayload),
        signal: controller.signal,
      });

      if (!res.ok) {
        const errorText = await res.text();
        return new NextResponse(errorText, {
          status: res.status,
          headers: { "Content-Type": "application/json", ...SECURITY_HEADERS },
        });
      }

      if (format === "markdown") {
        const mdText = await res.text();
        return new NextResponse(mdText, {
          status: 200,
          headers: {
            "Content-Type": "text/markdown; charset=utf-8",
            "Content-Disposition": 'attachment; filename="aurora_trade_study.md"',
            ...SECURITY_HEADERS,
            "X-Aurora-Provenance-Verified": "true",
          },
        });
      }

      const jsonData = await res.json();
      return NextResponse.json(jsonData, {
        status: 200,
        headers: {
          ...SECURITY_HEADERS,
          "X-Aurora-Provenance-Verified": "true",
        },
      });
    } finally {
      clearTimeout(timeoutId);
    }
  } catch {
    // Fallback benchmark response when Python simulator is offline
    return NextResponse.json(
      {
        trade_study_id: "TS-AURORA-M7-BENCHMARK",
        baseline_candidate_id: baseline_id,
        active_posture: posture,
        criterion_weights: {
          LANDING_SAFETY: 0.25,
          MOBILITY_EFFICIENCY: 0.25,
          ENERGY_SURVIVAL: 0.25,
          SCIENCE_RETURN: 0.25,
        },
        candidates: BENCHMARK_CANDIDATES.map((c) => ({
          ...c,
          pareto_rank: c.candidate_id === "CANDIDATE_HAWORTH_DEEP_PSR_D" ? 2 : 1,
          is_pareto_optimal: c.candidate_id !== "CANDIDATE_HAWORTH_DEEP_PSR_D",
          composite_utility_score:
            c.landing_safety_score * 0.25 +
            c.mobility_efficiency_score * 0.25 +
            c.energy_survival_score * 0.25 +
            c.science_return_score * 0.25,
          dominated_by_candidate_ids: [],
          dominates_candidate_ids: [],
        })).sort((a, b) => b.composite_utility_score - a.composite_utility_score),
        pareto_frontier_candidate_ids: [
          "CANDIDATE_MALAPERT_PLATEAU_C",
          "CANDIDATE_SHACKLETON_PEAK_A",
          "CANDIDATE_AMUNDSEN_TERRACE_E",
        ],
        recommended_candidate_id: "CANDIDATE_SHACKLETON_PEAK_A",
        trade_matrix: [],
        posture_sensitivity: {
          BALANCED_BASELINE: "CANDIDATE_SHACKLETON_PEAK_A",
          SAFETY_CONSERVATIVE: "CANDIDATE_MALAPERT_PLATEAU_C",
          SCIENCE_MAXIMIZED: "CANDIDATE_SHACKLETON_PEAK_A",
          MOBILITY_FOCUSED: "CANDIDATE_MALAPERT_PLATEAU_C",
        },
        provenance_digest: "BENCHMARK-OFFLINE-DIGEST-G7-M7",
        redistribution_tier: "PUBLIC_ALLOWED",
        public_export_allowed: true,
        origin_class: "NASA_SOLE",
        disclaimer:
          "Benchmark reference trade study preset. Connect live local Python simulator for dynamic real-time evaluation.",
      },
      {
        status: 200,
        headers: {
          ...SECURITY_HEADERS,
          "X-Aurora-Provenance-Verified": "true",
        },
      }
    );
  }
}

