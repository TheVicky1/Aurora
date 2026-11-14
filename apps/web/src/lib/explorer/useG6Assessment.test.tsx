import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { useG6Assessment } from "./useG6Assessment";
import type { MissionConstraints } from "./types";
import { DEFAULT_CONSTRAINTS } from "./data";
import fixture from "./fixtures/synthetic-g6-http.json";

const alpha = fixture.cases["SYNTHETIC-G6-ALPHA"];
const noData = fixture.cases["SYNTHETIC-G6-NODATA"];
const applied = { ...DEFAULT_CONSTRAINTS, maxSlopeDeg: 12, maxRoughnessM: 0.75,
  minIlluminationFraction: 0.6, maxContinuousDarknessHours: 24 };

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

function setup() {
  const requests: { signal: AbortSignal; resolve: (response: Response) => void; reject: (error: Error) => void }[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, options: RequestInit) => {
    if (url.endsWith("/capabilities")) return Promise.resolve(Response.json(fixture.capabilities));
    return new Promise<Response>((resolve, reject) => requests.push({ signal: options.signal!, resolve, reject }));
  }));
  const hook = renderHook<ReturnType<typeof useG6Assessment>, { id: string; slope: number; changes?: Partial<MissionConstraints> }>(({ id, slope, changes }) => useG6Assessment(id, { ...applied, maxSlopeDeg: slope, ...changes }),
    { initialProps: { id: alpha.request.candidate_id, slope: 12, changes: {} as Partial<MissionConstraints> } });
  return { ...hook, requests };
}

it("isolates A → B → A, drops late results and suppresses duplicate requests", async () => {
  const { result, rerender, requests } = setup();
  await waitFor(() => expect(result.current.discovery.status).toBe("ready"));
  expect(requests).toHaveLength(0);
  act(() => { void result.current.run(); void result.current.run(); });
  expect(requests).toHaveLength(1);
  rerender({ id: noData.request.candidate_id, slope: 12 });
  expect(requests[0].signal.aborted).toBe(true);
  expect(result.current.evaluation.status).toBe("idle");
  act(() => { void result.current.run(); });
  rerender({ id: alpha.request.candidate_id, slope: 12 });
  expect(requests[1].signal.aborted).toBe(true);
  act(() => { void result.current.run(); });
  await act(async () => requests[2].resolve(Response.json(alpha.response)));
  await waitFor(() => expect(result.current.evaluation.status).toBe("computed"));
  await act(async () => {
    requests[0].reject(new Error("out of date"));
    requests[1].resolve(Response.json(noData.response));
  });
  expect(result.current.evaluation).toMatchObject({ status: "computed", result: { candidate_id: alpha.request.candidate_id } });
});

it("invalidates applied threshold changes, allows cancellation and aborts on unmount", async () => {
  const { result, rerender, requests, unmount } = setup();
  await waitFor(() => expect(result.current.discovery.status).toBe("ready"));
  act(() => { void result.current.run(); });
  rerender({ id: alpha.request.candidate_id, slope: 4 });
  expect(requests[0].signal.aborted).toBe(true);
  act(() => { void result.current.run(); });
  act(() => result.current.cancel());
  expect(requests[1].signal.aborted).toBe(true);
  expect(result.current.evaluation.status).toBe("cancelled");
  act(() => { void result.current.run(); });
  unmount();
  expect(requests[2].signal.aborted).toBe(true);
});

it("invalidates a completed assessment when switching away and back", async () => {
  const { result, rerender, requests } = setup();
  await waitFor(() => expect(result.current.discovery.status).toBe("ready"));
  act(() => { void result.current.run(); });
  await act(async () => requests[0].resolve(Response.json(alpha.response)));
  await waitFor(() => expect(result.current.evaluation.status).toBe("computed"));
  rerender({ id: noData.request.candidate_id, slope: 12 });
  rerender({ id: alpha.request.candidate_id, slope: 12 });
  expect(result.current.evaluation.status).toBe("idle");
});


it.each<Partial<MissionConstraints>>([
  { maxSlopeDeg: 4 }, { maxRoughnessM: 0.1 }, { minIlluminationFraction: 0.9 },
  { maxContinuousDarknessHours: 0.5 }, { minTerrainCoverageFraction: 1 },
  { minIlluminationCoverageFraction: 1 }
])("invalidates an in-flight assessment when applied settings change: %j", async changes => {
  const { result, rerender, requests } = setup();
  await waitFor(() => expect(result.current.discovery.status).toBe("ready"));
  act(() => { void result.current.run(); });
  rerender({ id: alpha.request.candidate_id, slope: 12, changes });
  expect(requests[0].signal.aborted).toBe(true);
  await act(async () => requests[0].resolve(Response.json(alpha.response)));
  expect(result.current.evaluation.status).toBe("idle");
});
