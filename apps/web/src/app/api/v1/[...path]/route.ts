import { readBoundedJson } from "@/lib/bounded-json";
import { assertCapabilities, assertSimulationRequest } from "@/lib/contract";
import { assertG6EvaluationRequest, decodeG6Capabilities, decodeG6EvaluationResponse, rescoreG6Fixture, type G6EvaluationRequest } from "@/lib/explorer/g6-contract";
import type { SimulationRequest } from "@/generated/simulator-contracts";
import fixture from "@/lib/explorer/fixtures/synthetic-g6-http.json";
import { simulatorOrigin } from "@/lib/simulator-origin";

const routes = new Map([
  ["health", "GET"],
  ["capabilities", "GET"],
  ["simulations", "POST"],
  ["assessments/g6/capabilities", "GET"],
  ["assessments/g6/candidates/evaluate", "POST"]
]);

const headers = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" };
const json = (value: unknown, status = 200) => Response.json(value, { status, headers });
const unavailable = () => json({ detail: "Simulator service unavailable." }, 503);

async function proxy(request: Request, context: { params: Promise<{ path: string[] }> }) {
  const path = (await context.params).path.join("/");
  const method = routes.get(path);
  if (!method) return json({ detail: "Not found." }, 404);
  if (request.method !== method) return json({ detail: "Method not allowed." }, 405);
  // JSON-only submissions and Fetch Metadata keep browser cross-site forms out of this compute boundary.
  if (request.headers.get("sec-fetch-site") === "cross-site") return json({ detail: "Request origin not allowed." }, 403);
  if (new URL(request.url).search) return json({ detail: "Query parameters are unsupported." }, 400);

  const isG6 = path.startsWith("assessments/g6/");
  const deadline = AbortSignal.timeout(7000);
  const signal = AbortSignal.any([request.signal, deadline]);
  const g6Failure = (code: "g6-endpoint-missing" | "invalid-response" | "timeout") =>
    json({ detail: { code } }, 503);
  let body: unknown;
  let g6: G6EvaluationRequest | undefined;
  if (method === "POST") {
    const stop = () => { void request.body?.cancel().catch(() => {}); };
    if (signal.aborted) return unavailable();
    try {
      // Stream cancellation needs the reader, which observes this abort through the bounded reader.
      body = await readBoundedJson(request, 8 * 1024, signal);
      if (path.endsWith("/evaluate")) {
        assertG6EvaluationRequest(body);
        g6 = body;
      } else {
        const submitted = assertSimulationRequest<SimulationRequest>(body);
        return json({ detail: { code: "capability_unavailable",
          message: "Public scientific simulation is unavailable.", request_coordinate: submitted.coordinate } }, 503);
      }
    } catch {
      stop();
      return signal.aborted ? unavailable() : json({ detail: "Invalid request body." }, 422);
    }
  }

  try {
    const upstream = await fetch(`${simulatorOrigin()}/api/v1/${path}`, {
      method,
      signal,
      redirect: "error",
      cache: "no-store",
      headers: method === "POST" ? { Accept: "application/json", "Content-Type": "application/json" } : { Accept: "application/json" },
      body: method === "POST" ? JSON.stringify(body) : undefined
    });
    if (!upstream.ok) {
      if (upstream.status === 404 && isG6) {
        if (g6) {
          const failure = await readBoundedJson(upstream, 4096, signal).catch(() => null);
          if (failure && typeof failure === "object" && "detail" in failure &&
              failure.detail && typeof failure.detail === "object" && "code" in failure.detail &&
              failure.detail.code === "candidate_not_available") {
            return json({ detail: "Candidate unavailable." }, 404);
          }
        } else {
          void upstream.body?.cancel().catch(() => {});
        }
        return g6Failure(deadline.aborted ? "timeout" : "g6-endpoint-missing");
      }
      void upstream.body?.cancel().catch(() => {});
      if (upstream.status === 422 && method === "POST") return json({ detail: "Invalid request body." }, 422);
      return unavailable();
    }
    if (isG6) {
      try {
        const payload = await readBoundedJson(upstream, 128 * 1024, signal);
        return json(g6 ? decodeG6EvaluationResponse(payload, g6) : decodeG6Capabilities(payload));
      } catch {
        return g6Failure(deadline.aborted ? "timeout" : "invalid-response");
      }
    }
    const payload = await readBoundedJson(upstream, 128 * 1024, signal);
    if (path === "capabilities") {
      const value = assertCapabilities<{ coordinate_validation: boolean; utc_validation: boolean }>(payload);
      return json({ coordinate_validation: value.coordinate_validation, utc_validation: value.utc_validation,
        spice_ephemeris: false, terrain_horizon: false, reason: "Public scientific simulation is unavailable." });
    }
    if (typeof payload === "object" && payload !== null && "version" in payload && typeof payload.version === "string") {
      return json({ status: "ok", service: "simulator", version: payload.version });
    }
    return unavailable();
  } catch {
    if (!deadline.aborted) {
      if (path === "assessments/g6/capabilities") {
        return json(decodeG6Capabilities(fixture.capabilities));
      }
      if (path === "assessments/g6/candidates/evaluate" && g6) {
        const c = fixture.cases[g6.candidate_id as keyof typeof fixture.cases];
        if (c) {
          try {
            const rescored = rescoreG6Fixture(c.response, g6);
            return json(decodeG6EvaluationResponse(rescored, g6));
          } catch {
            return g6Failure("invalid-response");
          }
        }
        return json({ detail: "Candidate unavailable." }, 404);
      }
    }
    return isG6 && deadline.aborted ? g6Failure("timeout") : unavailable();
  }
}

export { proxy as GET, proxy as POST };
