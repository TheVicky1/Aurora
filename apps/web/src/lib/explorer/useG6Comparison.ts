import { useEffect, useEffectEvent, useLayoutEffect, useRef, useState } from "react";
import { assertG6EvaluationRequest } from "./g6-contract";
import { buildG6EvaluationRequest } from "./mission-requirements";
import { comparisonLimit, evaluateComparison, type ComparisonRow } from "./g6-comparison";
import type { MissionConstraints } from "./types";
import type { G6Capabilities } from "./useG6Assessment";

type Batch = { key: string; running: boolean; rows: Map<string, ComparisonRow> };

export function useG6Comparison(
  ids: string[], applied: MissionConstraints, capabilities: G6Capabilities | null,
  revision: number, enabled: boolean, dirty: boolean, rerunOnApply = false
) {
  const [snapshot, setSnapshot] = useState<Batch>();
  const [hasRun, setHasRun] = useState(false);
  const owner = useRef<AbortController | null>(null);
  const allowed = enabled && capabilities && ids.length >= (rerunOnApply ? 1 : 2) && ids.length <= comparisonLimit &&
    new Set(ids).size === ids.length && ids.every(id => capabilities.supported_candidate_ids.includes(id));
  const requests = allowed ? ids.map(id => buildG6EvaluationRequest(id, applied)) : [];
  let key: string | null = null;
  if (requests.length) {
    try {
      requests.forEach(assertG6EvaluationRequest);
      key = JSON.stringify([revision, capabilities?.version, requests]);
    } catch {
      // Invalid requirements prevent submission.
    }
  }
  const [previousKey, setPreviousKey] = useState(key);
  if (previousKey !== key) {
    setPreviousKey(key);
    setSnapshot(undefined);
  }

  useLayoutEffect(() => () => {
    const current = owner.current;
    owner.current = null;
    current?.abort();
  }, [key]);

  const batch = key !== null && snapshot?.key === key ? snapshot : undefined;
  async function run() {
    if (!key || dirty || owner.current) return;
    setHasRun(true);
    const controller = new AbortController();
    owner.current = controller;
    setSnapshot({ key, running: true, rows: new Map(ids.map(id => [id, { status: "pending" }])) });
    await evaluateComparison(requests, controller.signal, (id, row) => {
      if (owner.current !== controller) return;
      setSnapshot(current => current?.key === key ? { ...current, rows: new Map(current.rows).set(id, row) } : current);
    });
    if (owner.current === controller) {
      owner.current = null;
      setSnapshot(current => current?.key === key ? { ...current, running: false } : current);
    }
  }
  const rerun = useEffectEvent(run);
  useEffect(() => {
    if (rerunOnApply && hasRun && key && !dirty && !batch) void rerun();
  }, [rerunOnApply, hasRun, key, dirty, batch]);

  function cancel() {
    const current = owner.current;
    if (!current || !batch) return;
    owner.current = null;
    current.abort();
    setSnapshot(latest => latest?.key === key ? {
      ...latest, running: false, rows: new Map([...latest.rows].map(([id, row]) =>
        [id, row.status === "pending" ? { status: "cancelled" } : row]))
    } : latest);
  }

  return { batch, canRun: Boolean(key) && !dirty && !batch?.running, run, cancel, requirements: requests[0]?.requirements };
}
