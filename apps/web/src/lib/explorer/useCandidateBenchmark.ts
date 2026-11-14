"use client";
import { useEffect, useRef, useState } from "react";
import { readBoundedJson } from "@/lib/bounded-json";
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
      const deadline = AbortSignal.timeout(8000);
      const signal = AbortSignal.any([controller.signal, deadline]);
      try {
        const response = await fetch(`${endpoint}?candidateId=${encodeURIComponent(candidateId)}`, { signal, mode: "same-origin", redirect: "error", cache: "no-store" });
        if (!response.ok) {
          void response.body?.cancel().catch(() => {});
          publish(response.status === 404
            ? { key, status: "unavailable", result: null, error: "No benchmark for this candidate. Live execution requires approved inputs." }
            : { key, status: "error", result: null, error: `Benchmark request failed (${response.status})` });
          return;
        }
        const expected = Object.hasOwn(presets,candidateId) ? presets[candidateId] : undefined;
        const result = decodeBenchmark(await readBoundedJson(response, 128 * 1024, signal), expected);
        publish({ key, status: "benchmark", result, error: null });
      } catch {
        publish({ key, status: "error", result: null, error: deadline.aborted ? "Benchmark request timed out" : "Benchmark response could not be verified" });
      }
    })();
    return () => controller.abort();
  }, [key, endpoint, candidateId, enabled, presets]);
  return snapshot?.key === key ? snapshot : { key, status: "loading" as const, result: null, error: null };
}
