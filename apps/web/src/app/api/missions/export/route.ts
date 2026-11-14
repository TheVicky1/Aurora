import { NextRequest, NextResponse } from "next/server";

const SECURITY_HEADERS = {
  "Cache-Control": "no-store, private",
  "X-Content-Type-Options": "nosniff",
  "X-Aurora-Egress-Policy": "M6-FAIL-CLOSED",
};

export async function POST(request: NextRequest) {
  let body: { scenario?: unknown; report?: unknown; format?: string };
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON" }, { status: 400, headers: SECURITY_HEADERS });
  }

  if (!body.scenario || !body.report) {
    return NextResponse.json(
      { error: "Both 'scenario' and 'report' payloads are required for mission dossier export" },
      { status: 422, headers: SECURITY_HEADERS }
    );
  }

  const format = body.format === "markdown" ? "markdown" : "json";
  const origin = process.env.SIMULATOR_INTERNAL_ORIGIN ?? "http://127.0.0.1:8000";

  try {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 10000);
    try {
      const backendUrl = `${origin}/api/v1/simulation/scenarios/export/${format}`;
      const res = await fetch(backendUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: format === "markdown" ? "text/markdown" : "application/json",
        },
        body: JSON.stringify({ scenario: body.scenario, report: body.report }),
        signal: controller.signal,
      });

      if (!res.ok) {
        const errorText = await res.text();
        return new NextResponse(errorText, {
          status: res.status,
          headers: {
            "Content-Type": "application/json",
            ...SECURITY_HEADERS,
          },
        });
      }

      if (format === "markdown") {
        const mdText = await res.text();
        const disposition = res.headers.get("Content-Disposition") ?? 'attachment; filename="aurora_mission_dossier.md"';
        return new NextResponse(mdText, {
          status: 200,
          headers: {
            "Content-Type": "text/markdown; charset=utf-8",
            "Content-Disposition": disposition,
            ...SECURITY_HEADERS,
            "X-Aurora-Provenance-Verified": "true",
          },
        });
      }

      const jsonData = await res.json();
      const disposition = res.headers.get("Content-Disposition") ?? 'attachment; filename="aurora_flight_package.json"';
      return NextResponse.json(jsonData, {
        status: 200,
        headers: {
          "Content-Disposition": disposition,
          ...SECURITY_HEADERS,
          "X-Aurora-Provenance-Verified": "true",
        },
      });
    } finally {
      clearTimeout(timeoutId);
    }
  } catch {
    // Simulator backend unreachable -> fail-closed public execution boundary
    return NextResponse.json(
      {
        capability_status: "UNAVAILABLE",
        error:
          "Mission export engine requires active local Python simulator with Gate M6 egress authorization. Public execution remains fail-closed.",
      },
      { status: 503, headers: SECURITY_HEADERS }
    );
  }
}

