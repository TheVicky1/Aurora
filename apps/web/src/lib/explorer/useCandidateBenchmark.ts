"use client";
import { useEffect, useRef, useState } from "react";
import { decodeBenchmark } from "./safety";

type Snapshot<T> = { key: string; status: "loading" | "benchmark" | "unavailable" | "error"; result: T | null; error: string | null };
export function useCandidateBenchmark<T>(endpoint: string, candidateId: string | null, identity: string, enabled: boolean, presets: Record<string,T>) {
  const key = JSON.stringify([endpoint, candidateId, identity, enabled]);
  const generation = useRef(0);
  const [snapshot, setSnapshot] = useState<Snapshot<T> | null>(null);
  useEffect(() => {
    const requestGeneration = ++generation.current;
    if (!enabled || !candidateId) return;
    const controller = new AbortController();
    const publish = (value: Snapshot<T>) => {
      if (!controller.signal.aborted && generation.current === requestGeneration) setSnapshot(value);
    };
    publish({ key, status: "loading", result: null, error: null });
    void (async () => {
      try {
        const response = await fetch(`${endpoint}?candidateId=${encodeURIComponent(candidateId)}`, { signal: controller.signal });
        if (response.status === 404) { publish({ key, status: "unavailable", result: null, error: "No benchmark for this candidate. Live execution requires approved inputs." }); return; }
        if (!response.ok) throw new Error(`Benchmark request failed (${response.status})`);
        const expected = Object.hasOwn(presets,candidateId) ? presets[candidateId] : undefined;
        const result = decodeBenchmark(await response.json(), expected);
        publish({ key, status: "benchmark", result, error: null });
      } catch (error) {
        publish({ key, status: "error", result: null, error: error instanceof Error ? error.message : "Benchmark request failed" });
      }
    })();
    return () => controller.abort();
  }, [key, endpoint, candidateId, enabled, presets]);
  return snapshot?.key === key ? snapshot : { key, status: "loading" as const, result: null, error: null };
}
