import { afterEach, expect, it, vi } from "vitest";
import fixture from "@/lib/explorer/fixtures/synthetic-g6-http.json";
import { GET, POST } from "./route";

afterEach(() => vi.unstubAllGlobals());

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
