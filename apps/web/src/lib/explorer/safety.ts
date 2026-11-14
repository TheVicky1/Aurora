import type { TraverseRouteData } from "./types";

export function stepEpochUtc(epoch: string, hours: number): string {
  const instant = Date.parse(epoch);
  if (!Number.isFinite(instant) || !Number.isFinite(hours)) throw new Error("Invalid UTC epoch step");
  return new Date(instant + hours * 3_600_000).toISOString();
}

export function formatCoordinate(value: number, latitude: boolean): string {
  return `${Math.abs(value).toFixed(2)}°${latitude ? (value < 0 ? "S" : "N") : (value < 0 ? "W" : "E")}`;
}

export function routeForCandidate(routes: TraverseRouteData[], candidateId: string | null) {
  return routes.find(route => candidateId !== null && route.candidateId === candidateId &&
    route.provenance?.candidateId === candidateId) ?? null;
}

// A benchmark response must match the approved preset semantically, including
// all values and provenance. It cannot be used to decode arbitrary live results.
export function semanticJson(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(semanticJson).join(",")}]`;
  if (value !== null && typeof value === "object") return `{${Object.entries(value).sort(([a],[b]) => a.localeCompare(b)).map(([key,v]) => `${JSON.stringify(key)}:${semanticJson(v)}`).join(",")}}`;
  return JSON.stringify(value);
}
export function decodeBenchmark<T>(payload: unknown, expected: T | undefined): T {
  if (!expected || !payload || typeof payload !== "object") throw new Error("Candidate benchmark unavailable");
  const envelope = payload as Record<string, unknown>;
  if (envelope.capability_status !== "BENCHMARK_ONLY" || envelope.backend_live_connected !== false ||
      semanticJson(envelope.result) !== semanticJson(expected)) throw new Error("Invalid benchmark or candidate provenance");
  return expected;
}
