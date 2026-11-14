import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { MissionConstraints } from "./types";
import { evaluateG6, getG6Capabilities, G6RequestError, type G6ErrorKind } from "./g6-client";
import { assertG6EvaluationRequest, type G6EvaluationRequest } from "./g6-contract";
import { buildG6EvaluationRequest } from "./mission-requirements";

export type G6Capabilities = Awaited<ReturnType<typeof getG6Capabilities>>;
type Discovery = { status: "loading" } | { status: "ready"; value: G6Capabilities } |
  { status: "error"; error: G6ErrorKind };
type Evaluation = { status: "idle" } | { status: "loading" | "cancelled" } |
  { status: "error"; error: G6ErrorKind } |
  { status: "computed"; submitted: G6EvaluationRequest; result: Awaited<ReturnType<typeof evaluateG6>> };

function errorKind(error: unknown): G6ErrorKind {
  return error instanceof G6RequestError ? error.kind : "invalid-response";
}

export function useG6Assessment(candidateId: string | null, applied: MissionConstraints, hasDraftEdits = false) {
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
  const request = eligible ? buildG6EvaluationRequest(candidateId, applied) : null;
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
    if (!key || !request || hasDraftEdits || owner.current) return;
    const controller = new AbortController();
    owner.current = controller;
    setSnapshot({ key, value: { status: "loading" } });
    try {
      const result = await evaluateG6(request, controller.signal);
      if (owner.current === controller) setSnapshot({ key, value: { status: "computed", submitted: request, result } });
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

  return { discovery, capabilities, revision, request, validRequest, evaluation, refreshCapabilities, run, cancel };
}
