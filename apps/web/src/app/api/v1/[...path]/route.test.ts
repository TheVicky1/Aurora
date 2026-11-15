import { afterEach, expect, it, vi } from "vitest";
import { GET, POST } from "./route";
import fixture from "@/lib/explorer/fixtures/synthetic-g6-http.json";

const alpha = fixture.cases["SYNTHETIC-G6-ALPHA"];
const context = (path: string) => ({ params: Promise.resolve({ path: path.split("/") }) });
const request = (method: string, path: string, value?: unknown, headers?: Record<string, string>) =>
  new Request(`http://localhost/api/v1/${path}`, {
    method, headers: { "Content-Type": "application/json", ...headers },
    body: value === undefined ? undefined : JSON.stringify(value)
  });

afterEach(() => vi.unstubAllGlobals());

it("withholds private route families, wrong methods, cross-site and oversized requests before dispatch", async () => {
  const fetcher = vi.fn();
  vi.stubGlobal("fetch", fetcher);
  for (const path of ["missions/analyze", "simulation/scenarios/simulate", "assessments/g7/plan"]) {
    expect((await POST(request("POST", path, {}), context(path))).status).toBe(404);
  }
  const path = "assessments/g6/candidates/evaluate";
  expect((await GET(request("GET", path), context(path))).status).toBe(405);
  expect((await POST(request("POST", path, alpha.request, { "Sec-Fetch-Site": "cross-site" }), context(path))).status).toBe(403);
  expect((await POST(request("POST", path, "x".repeat(9000)), context(path))).status).toBe(422);
  expect((await POST(request("POST", path, { ...alpha.request, unsupported: 1 }), context(path))).status).toBe(422);
  expect(fetcher).not.toHaveBeenCalled();
});

it("validates synthetic G6 and projects safe errors without forwarding credentials or upstream headers", async () => {
  const path = "assessments/g6/candidates/evaluate";
  const fetcher = vi.fn()
    .mockResolvedValueOnce(Response.json(alpha.response, { headers: { "Set-Cookie": "secret=1" } }))
    .mockResolvedValueOnce(Response.json({ debug: "private upstream information" }, { status: 422 }))
    .mockResolvedValueOnce(Response.json({ ...alpha.response, scientific_validity: "REAL_DATA" }));
  vi.stubGlobal("fetch", fetcher);
  const run = () => POST(request("POST", path, alpha.request, { Authorization: "Bearer test-only" }), context(path));
  const good = await run();
  expect(good.status).toBe(200);
  expect(good.headers.get("set-cookie")).toBeNull();
  expect(good.headers.get("cache-control")).toBe("no-store");
  expect(fetcher.mock.calls[0][1].headers).toEqual({ Accept: "application/json", "Content-Type": "application/json" });
  expect(await (await run()).json()).toEqual({ detail: "Invalid request body." });
  expect((await run()).status).toBe(503);
});

it.each([
  [404, { detail: "private route information" }, "g6-endpoint-missing"],
  [200, { version: "incompatible" }, "invalid-response"]
])("maps upstream %i to a safe G6 discovery failure", async (status, body, code) => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(body, { status })));
  const response = await GET(new Request("http://localhost/api/v1/assessments/g6/capabilities"), {
    params: Promise.resolve({ path: ["assessments", "g6", "capabilities"] })
  });
  expect(response.status).toBe(503);
  expect(await response.json()).toEqual({ detail: { code } });
});

it.each([
  [{ detail: "Not Found" }, 503, { detail: { code: "g6-endpoint-missing" } }],
  [{ detail: { code: "candidate_not_available" } }, 404, { detail: "Candidate unavailable." }]
])("distinguishes missing G6 evaluation from an unavailable candidate", async (body, status, expected) => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(body, { status: 404 })));
  const response = await POST(new Request("http://localhost/api/v1/assessments/g6/candidates/evaluate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(fixture.cases["SYNTHETIC-G6-ALPHA"].request)
  }), { params: Promise.resolve({ path: ["assessments", "g6", "candidates", "evaluate"] }) });
  expect(response.status).toBe(status);
  expect(await response.json()).toEqual(expected);
});

it("falls back to rescored synthetic fixture when upstream simulator is offline", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("ECONNREFUSED")));
  const malapertRequest = {
    candidate_id: "CANDIDATE_MALAPERT_PLATEAU_C",
    requirements: {
      max_slope_deg: 10.0,
      max_roughness_m: 0.35,
      min_illumination_fraction: 0.7,
      max_continuous_darkness_seconds: 129600,
      min_terrain_coverage_fraction: 0.9,
      min_illumination_coverage_fraction: 0.9
    }
  };
  const response = await POST(new Request("http://localhost/api/v1/assessments/g6/candidates/evaluate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(malapertRequest)
  }), { params: Promise.resolve({ path: ["assessments", "g6", "candidates", "evaluate"] }) });
  expect(response.status).toBe(200);
  const data = await response.json();
  expect(data.candidate_id).toBe("CANDIDATE_MALAPERT_PLATEAU_C");
  expect(data.assessment.outcome).toBe("SUITABLE");
  expect(typeof data.assessment.suitability_score).toBe("number");
  expect(data.assessment.hard_constraints_passed).toBe(true);
});
