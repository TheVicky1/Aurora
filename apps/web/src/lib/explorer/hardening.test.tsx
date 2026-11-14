import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";
import { GET as getM4, POST as postM4 } from "@/app/api/missions/analyze/route";
import { GET as getM5 } from "@/app/api/missions/simulate/route";
import { BENCHMARK_MISSION_ANALYSIS, BENCHMARK_MISSION_SIMULATION, LANDING_CANDIDATES, DEFAULT_CONSTRAINTS, TRAVERSE_ROUTES } from "./data";
import { ExplorerProvider, useExplorer } from "./context";
import { decodeBenchmark, formatCoordinate, routeForCandidate, parsePreviewEpochUtc, stepEpochUtc } from "./safety";
import { useCandidateBenchmark } from "./useCandidateBenchmark";
import { validateMissionRequest } from "./mission-contract";

const id = "CANDIDATE_SHACKLETON_PEAK_A";
const other = "CANDIDATE_MALAPERT_PLATEAU_C";
const envelope = { result: BENCHMARK_MISSION_ANALYSIS[id], capability_status: "BENCHMARK_ONLY", backend_live_connected: false };
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("candidate-specific public benchmark boundary", () => {
  for (const [name, get, presets] of [["M4", getM4, BENCHMARK_MISSION_ANALYSIS], ["M5",getM5,BENCHMARK_MISSION_SIMULATION]] as const) {
    it(`${name} never returns another candidate's result`, async () => {
      expect((await get(new NextRequest(`http://localhost/api?candidateId=${other}`))).status).toBe(404);
      expect((await get(new NextRequest("http://localhost/api"))).status).toBe(400);
      expect((await get(new NextRequest("http://localhost/api?candidateId=toString"))).status).toBe(404);
      const response = await get(new NextRequest(`http://localhost/api?candidateId=${id}`));
      expect(response.status).toBe(200);
      expect((await response.json()).result).toEqual(presets[id]);
    });
  }
  it("rejects the former fabricated trajectory contract", async () => {
    const body = { target_candidate_id: id, target_coordinates: {}, trajectory: {} };
    expect(validateMissionRequest(body)).toBe(false);
    expect((await postM4(new NextRequest("http://localhost/api",{method:"POST",body:JSON.stringify(body)}))).status).toBe(422);
  });
  it("decodes only semantic matching approved benchmark content", () => {
    expect(decodeBenchmark(structuredClone(envelope), BENCHMARK_MISSION_ANALYSIS[id])).toEqual(envelope.result);
    const wrong = structuredClone(envelope); wrong.result.provenance.targetCandidateId = other;
    expect(() => decodeBenchmark(wrong,BENCHMARK_MISSION_ANALYSIS[id])).toThrow();
    expect(() => decodeBenchmark({...envelope,capability_status:"ACTIVE_EMPIRICAL"},BENCHMARK_MISSION_ANALYSIS[id])).toThrow();
  });
});

it.each(["2026-03-08T06:30:00Z", "2026-11-01T05:30:00Z"])("steps exact UTC elapsed time across DST at %s", epoch => {
  for (const hours of [-24,-6,6,24]) expect(Date.parse(stepEpochUtc(epoch,hours)!)-Date.parse(epoch)).toBe(hours*3600000);
});
it("formats hemispheres once and rejects missing route attribution", () => {
  expect(formatCoordinate(-89.54,true)).toBe("89.54°S");
  expect(formatCoordinate(-25,false)).toBe("25.00°W");
  expect(routeForCandidate(TRAVERSE_ROUTES,id)).toBeNull();
  const route = {...TRAVERSE_ROUTES[0], candidateId:id, provenance:{candidateId:id}};
  expect(routeForCandidate([route],id)).toBe(route);
  expect(routeForCandidate([route],other)).toBeNull();
  expect(routeForCandidate([route, { ...route, routeId: "another" }], id)).toBeNull();
  expect(routeForCandidate([{...route,provenance:{candidateId:other}}],id)).toBeNull();
});
it("shares evaluated candidate records and preserves constraints on category changes", () => {
  const {result} = renderHook(useExplorer,{wrapper:ExplorerProvider});
  act(() => result.current.updateConstraints({maxSlopeDeg:0.01}));
  act(() => result.current.setMissionType("robotic_prospecting" as never));
  expect(result.current.state.constraints.maxSlopeDeg).toBe(0.01);
  const selected = result.current.selectedCandidate!;
  expect(selected.suitabilityScore).toBeNull();
  expect(result.current.evaluatedCandidates.find(c=>c.id===selected.id)).toBe(selected);
  expect(result.current.comparisonCandidates.find(c=>c.id===selected.id)).toBe(selected);
  expect(result.current.evaluatedCandidates).toHaveLength(LANDING_CANDIDATES.length);
  act(() => result.current.updateConstraints(DEFAULT_CONSTRAINTS));
});

it("aborts and ignores an out-of-order response after candidate/config changes", async () => {
  const pending: Array<{resolve:(v:Response)=>void;signal:AbortSignal}> = [];
  vi.stubGlobal("fetch",vi.fn((_url,options) => new Promise<Response>(resolve=>pending.push({resolve,signal:options.signal}))));
  const {result,rerender,unmount} = renderHook(({candidate,identity}) => useCandidateBenchmark("/api/missions/analyze",candidate,identity,true,BENCHMARK_MISSION_ANALYSIS),{initialProps:{candidate:id,identity:"A"}});
  rerender({candidate:other,identity:"B"});
  expect(pending[0].signal.aborted).toBe(true);
  await act(async () => pending[1].resolve(new Response("{}",{status:404})));
  expect(result.current.status).toBe("unavailable");
  await act(async () => pending[0].resolve(Response.json(envelope)));
  expect(result.current.result).toBeNull();
  expect(result.current.status).toBe("unavailable");
  unmount(); expect(pending[1].signal.aborted).toBe(true);
});
it("does not substitute a preset after a failed request", async () => {
  vi.stubGlobal("fetch",vi.fn().mockResolvedValue(new Response("failure",{status:502})));
  const {result} = renderHook(()=>useCandidateBenchmark("/api/missions/analyze",id,"A",true,BENCHMARK_MISSION_ANALYSIS));
  await act(async()=>{});
  expect(result.current.status).toBe("error"); expect(result.current.result).toBeNull();
  expect(fetch).toHaveBeenCalledTimes(1);
});

// Generated using the existing Python M4 fixture and an explicitly synthetic
// clock. These samples establish serialization compatibility, not real science.
import requestFixture from "./fixtures/synthetic-m4-request.json";
import responseFixture from "./fixtures/synthetic-m4-response.json";
import { validateMissionResponse } from "./mission-contract";
it("accepts the Python canonical request and response, rejects incompatible fields/units", async () => {
  expect(validateMissionRequest(requestFixture), JSON.stringify(validateMissionRequest.errors)).toBe(true);
  expect(validateMissionResponse(responseFixture), JSON.stringify(validateMissionResponse.errors)).toBe(true);
  const request = structuredClone(requestFixture);
  request.spacecraft_trajectory.frame = "POLAR_STEREOGRAPHIC";
  expect(validateMissionRequest(request)).toBe(false);
  expect(validateMissionRequest({...requestFixture, constraints:[{constraint_id:"BAD",constraint_type:"MAX_APPROACH_SLOPE_DEG",threshold_value:15,unit:"deg",is_mandatory:true}]})).toBe(false);
  expect(validateMissionRequest({...requestFixture,analysis_start_utc:"not-a-time"})).toBe(false);
  expect(validateMissionResponse({...responseFixture,provenance:{}})).toBe(false);
  const response = await postM4(new NextRequest("http://localhost/api",{method:"POST",body:JSON.stringify(requestFixture)}));
  expect(response.status).toBe(503);
  expect((await response.json()).capability_status).toBe("UNAVAILABLE");
});


it.each([
  "2026-02-29T00:00:00Z", "2026-03-08T02:30:00", "2026-11-01T01:30:00-04:00",
  "2026-01-01T24:00:00Z", "2026-01-01T00:00:60Z", "2026-01-01T00:00:00.1234Z",
  "0000-01-01T00:00:00Z", "2026-01-01T00:00:00Z\n"
])("rejects noncanonical or invalid preview time %j", value => {
  expect(parsePreviewEpochUtc(value)).toBeNull();
  expect(stepEpochUtc(value, 6)).toBeNull();
});

it("preserves leap days, milliseconds, calendar rollover and preview bounds", () => {
  expect(parsePreviewEpochUtc("2028-02-29T00:00:00.1Z")).toBe("2028-02-29T00:00:00.100Z");
  expect(stepEpochUtc("2026-12-31T18:00:00Z", 6)).toBe("2027-01-01T00:00:00.000Z");
  expect(stepEpochUtc("0001-01-01T00:00:00Z", -6)).toBeNull();
  expect(stepEpochUtc("9999-12-31T18:00:00Z", 6)).toBeNull();
});
