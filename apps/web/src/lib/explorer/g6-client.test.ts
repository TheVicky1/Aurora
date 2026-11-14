import { afterEach, expect, it, vi } from "vitest";
import fixture from "./fixtures/synthetic-g6-http.json";
import { evaluateG6, getG6Capabilities } from "./g6-client";

const alpha = fixture.cases["SYNTHETIC-G6-ALPHA"];
const signal = () => new AbortController().signal;
afterEach(() => vi.unstubAllGlobals());

it("uses fixed same-origin paths and explicit JSON requirements", async () => {
  const fetcher = vi.fn()
    .mockResolvedValueOnce(Response.json(fixture.capabilities))
    .mockResolvedValueOnce(Response.json(alpha.response));
  vi.stubGlobal("fetch", fetcher);
  await getG6Capabilities(signal());
  await expect(evaluateG6(alpha.request, signal())).resolves.toMatchObject({ candidate_id: alpha.request.candidate_id });
  expect(fetcher).toHaveBeenNthCalledWith(1, "/api/v1/assessments/g6/capabilities", expect.objectContaining({ method: "GET" }));
  expect(fetcher).toHaveBeenNthCalledWith(2, "/api/v1/assessments/g6/candidates/evaluate", expect.objectContaining({
    method: "POST", body: JSON.stringify(alpha.request), mode: "same-origin", redirect: "error", cache: "no-store"
  }));
});

it.each([[404, "candidate-unavailable"], [422, "invalid-input"], [503, "service-unavailable"], [500, "http-error"]] as const)(
  "maps HTTP %s to a safe typed failure", async (status, kind) => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ detail: "untrusted upstream path" }, { status })));
    await expect(evaluateG6(alpha.request, signal())).rejects.toMatchObject({ kind, message: kind });
  }
);

it("rejects invalid requests before transport and malformed or oversized responses", async () => {
  const fetcher = vi.fn();
  vi.stubGlobal("fetch", fetcher);
  await expect(evaluateG6({ ...alpha.request, candidate_id: " " }, signal())).rejects.toMatchObject({ kind: "invalid-input" });
  expect(fetcher).not.toHaveBeenCalled();
  for (const body of ["{", " ".repeat(129 * 1024)]) {
    fetcher.mockResolvedValueOnce(new Response(body, { headers: { "Content-Type": "application/json" } }));
    await expect(evaluateG6(alpha.request, signal())).rejects.toMatchObject({ kind: "invalid-response" });
  }
  fetcher.mockResolvedValueOnce(Response.json({ ...alpha.response, candidate_id: "another" }));
  await expect(evaluateG6(alpha.request, signal())).rejects.toMatchObject({ kind: "invalid-response" });
});

it("distinguishes network failures from cancellation", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("private URL")));
  await expect(getG6Capabilities(signal())).rejects.toMatchObject({ kind: "network", message: "network" });
  const controller = new AbortController();
  controller.abort();
  await expect(getG6Capabilities(controller.signal)).rejects.toMatchObject({ kind: "cancelled" });
});

it("maps a deadline to timeout", async () => {
  const timeout = vi.spyOn(AbortSignal, "timeout").mockReturnValue(AbortSignal.abort());
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("timed out")));
  try {
    await expect(getG6Capabilities(signal())).rejects.toMatchObject({ kind: "timeout" });
  } finally {
    timeout.mockRestore();
  }
});


it.each(["g6-endpoint-missing", "invalid-response", "timeout"] as const)(
  "preserves the allowlisted G6 readiness failure %s", async code => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ detail: { code } }, { status: 503 })));
    await expect(getG6Capabilities(signal())).rejects.toMatchObject({ kind: code });
  }
);
