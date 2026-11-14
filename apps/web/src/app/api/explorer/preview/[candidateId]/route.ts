import { readBoundedJson } from "@/lib/bounded-json";
import { decodeExplorerPreview } from "@/lib/explorer/preview-contract";
import { simulatorOrigin } from "@/lib/simulator-origin";

const headers = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" };

export async function GET(request: Request, context: { params: Promise<{ candidateId: string }> }) {
  const { candidateId } = await context.params;
  if (!/^(CANDIDATE_[A-Z0-9_]{1,64}|SYNTHETIC-G6-[A-Z0-9-]{1,32})$/.test(candidateId) || new URL(request.url).search) {
    return Response.json({ error: "Invalid preview request." }, { status: 400, headers });
  }
  if (request.headers.get("sec-fetch-site") === "cross-site") {
    return Response.json({ error: "Request origin denied." }, { status: 403, headers });
  }
  const signal = AbortSignal.any([request.signal, AbortSignal.timeout(5000)]);
  try {
    const response = await fetch(`${simulatorOrigin()}/api/v1/explorer/previews/${candidateId}`, {
      headers: { Accept: "application/json" }, redirect: "error", cache: "no-store", signal
    });
    if (!response.ok) {
      if (response.status === 404) {
        const missing = await readBoundedJson(response, 4096, signal).catch(() => null);
        if (JSON.stringify(missing) === '{"detail":{"code":"fixture_not_found"}}') {
          return Response.json({ error: "Fixture preview not found.", code: "fixture_not_found" }, { status: 404, headers });
        }
        return Response.json({ error: "Simulator preview route unavailable.", code: "preview_route_missing" }, { status: 503, headers });
      }
      void response.body?.cancel().catch(() => {});
      throw new Error("Preview failed");
    }
    return Response.json(decodeExplorerPreview(await readBoundedJson(response, 64 * 1024, signal), candidateId), { headers });
  } catch {
    return Response.json({ error: "Preview service unavailable." }, { status: 503, headers });
  }
}
