import { afterEach, expect, it, vi } from "vitest";
import { compareScores, evaluateComparison, type ComparisonRow } from "./g6-comparison";
import { decodeG6EvaluationResponse } from "./g6-contract";
import fixture from "./fixtures/synthetic-g6-http.json";

const [alpha, steep, noData] = [
  fixture.cases["SYNTHETIC-G6-ALPHA"],
  fixture.cases["SYNTHETIC-G6-STEEP"],
  fixture.cases["SYNTHETIC-G6-NODATA"]
];
const shackleton = fixture.cases.CANDIDATE_SHACKLETON_PEAK_A;
function row(testCase: (typeof fixture.cases)[keyof typeof fixture.cases]): Extract<ComparisonRow, { status: "computed" }> {
  return { status: "computed", result: decodeG6EvaluationResponse(testCase.response, testCase.request) };
}
afterEach(() => vi.unstubAllGlobals());

it("orders only eligible scores under equivalent evidence and gives equal scores equal positions", () => {
  const a = row(alpha);
  const b = row(shackleton);
  b.result.assessment.suitability_score = a.result.assessment.suitability_score;
  const result = compareScores([a, row(steep), b, row(noData)]);
  expect(result.reason).toBe("comparable");
  expect(result.ranked.map(item => [item.id, item.rank])).toEqual([
    [shackleton.request.candidate_id, 1], [alpha.request.candidate_id, 1]
  ]);
});

it.each(["evaluation_timestamp_utc", "terrain_dataset_id", "mission_profile_fingerprint", "scoring_model_version"] as const)(
  "withholds ordering for incompatible %s", field => {
    const b = row(shackleton);
    b.result.assessment.provenance[field] = "different";
    expect(compareScores([row(alpha), b])).toEqual({ reason: "incompatible", ranked: [] });
  }
);

it("withholds ordering while a result is pending, cancelled or failed", () => {
  for (const incomplete of [{ status: "pending" }, { status: "cancelled" }, { status: "error", error: "network" }] as const) {
    expect(compareScores([row(alpha), row(shackleton), incomplete])).toEqual({ reason: "incomplete", ranked: [] });
  }
});

it("limits concurrency, preserves independent errors, and rejects switched identities", async () => {
  const dispatches: ((value: Response) => void)[] = [];
  const fetcher = vi.fn(() => new Promise<Response>(resolve => dispatches.push(resolve)));
  vi.stubGlobal("fetch", fetcher);
  const publish = vi.fn();
  const completed = evaluateComparison([alpha.request, steep.request, noData.request], new AbortController().signal, publish);
  expect(fetcher).toHaveBeenCalledTimes(2);
  dispatches[1](Response.json(alpha.response));
  await vi.waitFor(() => expect(fetcher).toHaveBeenCalledTimes(3));
  dispatches[0](Response.json(alpha.response));
  dispatches[2](Response.json({}, { status: 503 }));
  await completed;
  expect(publish).toHaveBeenCalledWith(steep.request.candidate_id, { status: "error", error: "invalid-response" });
  expect(publish).toHaveBeenCalledWith(noData.request.candidate_id, { status: "error", error: "service-unavailable" });
  expect(publish).toHaveBeenCalledWith(alpha.request.candidate_id, expect.objectContaining({ status: "computed" }));
});

it("aborts without starting queued work or publishing late results", async () => {
  const pending: ((value: Response) => void)[] = [];
  const fetcher = vi.fn(() => new Promise<Response>(resolve => pending.push(resolve)));
  vi.stubGlobal("fetch", fetcher);
  const controller = new AbortController();
  const publish = vi.fn();
  const completed = evaluateComparison([alpha.request, steep.request, noData.request], controller.signal, publish);
  controller.abort();
  for (const resolve of pending) resolve(Response.json(alpha.response));
  await completed;
  expect(fetcher).toHaveBeenCalledTimes(2);
  expect(publish).not.toHaveBeenCalled();
});
