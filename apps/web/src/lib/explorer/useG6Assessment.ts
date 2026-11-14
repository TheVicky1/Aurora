import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { MissionConstraints } from "./types";
import { evaluateG6, getG6Capabilities, G6RequestError, type G6ErrorKind } from "./g6-client";
import { assertG6EvaluationRequest, type G6EvaluationRequest } from "./g6-contract";

export type G6Capabilities = Awaited<ReturnType<typeof getG6Capabilities>>;
type Discovery = { status: "loading" } | { status: "ready"; value: G6Capabilities } |
  { status: "error"; error: G6ErrorKind };
type Evaluation = { status: "idle" } | { status: "loading" | "cancelled" } |
  { status: "error"; error: G6ErrorKind } |
  { status: "computed"; result: Awaited<ReturnType<typeof evaluateG6>> };

function evaluationRequest(candidateId: string, applied: MissionConstraints): G6EvaluationRequest {
  return {
    candidate_id: candidateId,
    requirements: {
      max_slope_deg: applied.maxSlopeDeg,
      max_roughness_m: applied.maxRoughnessM,
      min_illumination_fraction: applied.minIlluminationFraction,
      max_continuous_darkness_seconds: applied.maxContinuousDarknessHours * 3600,
      min_terrain_coverage_fraction: 0.9,
      min_illumination_coverage_fraction: 0.9
    }
  };
}

function errorKind(error: unknown): G6ErrorKind {
  return error instanceof G6RequestError ? error.kind : "invalid-response";
}

export function useG6Assessment(candidateId: string | null, applied: MissionConstraints) {
  const [revision, setRevision] = useState(0);
  const [discovery, setDiscovery] = useState<Discovery>({ status: "loading" });
  const [snapshot, setSnapshot] = useState<{ key: string; value: Evaluation }>();
  const owner = useRef<AbortController | null>(null);

  const cancelRequest = useCallback(() => {
    const current = owner.current;
    owner.current = null;
    current?.abort();
  }, []);

  const refreshCapabilities = () => {
    cancelRequest();
    setSnapshot(undefined);
    setDiscovery({ status: "loading" });
    setRevision(current => current + 1);
  };

  useEffect(() => {
    const controller = new AbortController();
    getG6Capabilities(controller.signal).then(
      value => { if (!controller.signal.aborted) setDiscovery({ status: "ready", value }); },
      error => { if (!controller.signal.aborted) setDiscovery({ status: "error", error: errorKind(error) }); }
    );
    return () => controller.abort();
  }, [revision]);

  const capabilities = discovery.status === "ready" ? discovery.value : null;
  const eligible = candidateId !== null && capabilities?.supported_candidate_ids.includes(candidateId);
  const request = eligible ? evaluationRequest(candidateId, applied) : null;
  let validRequest = false;
  if (request) {
    try {
      assertG6EvaluationRequest(request);
      validRequest = true;
    } catch {
      // Invalid applied values are displayed before submitting.
    }
  }
  const key = request && validRequest ? JSON.stringify([revision, capabilities?.version, request]) : null;

  useLayoutEffect(() => cancelRequest, [key, cancelRequest]);

  // Clear stale results before paint, including when switching back to a previous key.
  const [previousKey, setPreviousKey] = useState(key);
  if (previousKey !== key) {
    setPreviousKey(key);
    setSnapshot(undefined);
  }

  const evaluation: Evaluation = key !== null && snapshot?.key === key ? snapshot.value : { status: "idle" };

  async function run() {
    if (!key || !request || owner.current) return;
    const controller = new AbortController();
    owner.current = controller;
    setSnapshot({ key, value: { status: "loading" } });
    try {
      const result = await evaluateG6(request, controller.signal);
      if (owner.current === controller) setSnapshot({ key, value: { status: "computed", result } });
    } catch (error) {
      if (owner.current === controller) setSnapshot({ key, value: { status: "error", error: errorKind(error) } });
    } finally {
      if (owner.current === controller) owner.current = null;
    }
  }

  function cancel() {
    if (!key || !owner.current) return;
    cancelRequest();
    setSnapshot({ key, value: { status: "cancelled" } });
  }

  return { discovery, capabilities, request, validRequest, evaluation, refreshCapabilities, run, cancel };
}
