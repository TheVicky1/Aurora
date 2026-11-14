import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { useG6Comparison } from "./useG6Comparison";
import { decodeG6Capabilities } from "./g6-contract";
import { DEFAULT_CONSTRAINTS } from "./data";
import fixture from "./fixtures/synthetic-g6-http.json";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it("clears changed inputs and ignores completions after A → B → A", async () => {
  const pending: { signal: AbortSignal; resolve: (response: Response) => void }[] = [];
  vi.stubGlobal("fetch", vi.fn((_url, init) => new Promise<Response>(resolve => {
    pending.push({ signal: init.signal, resolve });
  })));
  const a = fixture.cases["SYNTHETIC-G6-ALPHA"];
  const b = fixture.cases["SYNTHETIC-G6-STEEP"];
  const capabilities = decodeG6Capabilities(fixture.capabilities);
  const applied = { ...DEFAULT_CONSTRAINTS, maxSlopeDeg: 12, maxRoughnessM: 0.75,
    minIlluminationFraction: 0.6, maxContinuousDarknessHours: 24 };
  const { result, rerender } = renderHook(({ slope, enabled, dirty }) =>
    useG6Comparison([a.request.candidate_id, b.request.candidate_id], { ...applied, maxSlopeDeg: slope }, capabilities, 0, enabled, dirty),
  { initialProps: { slope: 12, enabled: true, dirty: true } });
  await act(async () => result.current.run());
  expect(pending).toHaveLength(0);
  rerender({ slope: 12, enabled: true, dirty: false });
  act(() => { void result.current.run(); void result.current.run(); });
  expect(pending).toHaveLength(2);
  rerender({ slope: 4, enabled: true, dirty: false });
  expect(pending.every(item => item.signal.aborted)).toBe(true);
  rerender({ slope: 12, enabled: true, dirty: false });
  act(() => { void result.current.run(); });
  await act(async () => {
    pending[2].resolve(Response.json(a.response));
    pending[3].resolve(Response.json(b.response));
  });
  await waitFor(() => expect(result.current.batch?.running).toBe(false));
  await act(async () => {
    pending[0].resolve(Response.json({}, { status: 503 }));
    pending[1].resolve(Response.json(a.response));
  });
  expect([...result.current.batch!.rows.values()].map(row => row.status)).toEqual(["computed", "computed"]);
  rerender({ slope: 12, enabled: false, dirty: false });
  expect(result.current.batch).toBeUndefined();
});
