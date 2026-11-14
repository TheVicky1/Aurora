import type { TraverseRouteData } from "./types";

export function parsePreviewEpochUtc(input: string): string | null {
  const match = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,3}))?Z$/.exec(input);
  if (!match || match[0] !== input || match[1].startsWith("0000-")) return null;
  const canonical = `${match[1]}.${(match[2] ?? "").padEnd(3, "0")}Z`;
  const milliseconds = Date.parse(canonical);
  return Number.isFinite(milliseconds) && new Date(milliseconds).toISOString() === canonical ? canonical : null;
}

export function stepEpochUtc(epoch: string, hours: number): string | null {
  const canonical = parsePreviewEpochUtc(epoch);
  if (!canonical || !Number.isFinite(hours)) return null;
  const next = new Date(Date.parse(canonical) + hours * 3_600_000);
  return Number.isFinite(next.getTime()) ? parsePreviewEpochUtc(next.toISOString()) : null;
}

export function formatCoordinate(value: number, latitude: boolean): string {
  return `${Math.abs(value).toFixed(2)}°${latitude ? (value < 0 ? "S" : "N") : (value < 0 ? "W" : "E")}`;
}

export function routeForCandidate(routes: TraverseRouteData[], candidateId: string | null) {
  if (candidateId === null) return null;
  const owned = routes.filter(route => route.candidateId === candidateId &&
    route.provenance?.candidateId === candidateId);
  return owned.length === 1 ? owned[0] : null;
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
