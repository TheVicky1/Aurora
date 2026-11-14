import { readBoundedJson } from "@/lib/bounded-json";
import {
  assertG6EvaluationRequest,
  decodeG6Capabilities,
  decodeG6EvaluationResponse,
  type G6EvaluationRequest
} from "./g6-contract";

const root = "/api/v1/assessments/g6";
const maxResponseBytes = 128 * 1024;
const timeoutMs = 8000;

export type G6ErrorKind = "cancelled" | "timeout" | "network" | "candidate-unavailable" |
  "service-unavailable" | "g6-endpoint-missing" | "invalid-input" | "invalid-response" | "http-error";

export class G6RequestError extends Error {
  constructor(readonly kind: G6ErrorKind) {
    super(kind);
  }
}

async function requestJson(
  path: "/capabilities" | "/candidates/evaluate",
  signal: AbortSignal,
  body?: G6EvaluationRequest
): Promise<unknown> {
  const deadline = AbortSignal.timeout(timeoutMs);
  const requestSignal = AbortSignal.any([signal, deadline]);
  try {
    const response = await fetch(root + path, {
      method: body ? "POST" : "GET",
      headers: body ? { Accept: "application/json", "Content-Type": "application/json" } : { Accept: "application/json" },
      body: body ? JSON.stringify(body) : undefined,
      signal: requestSignal,
      mode: "same-origin",
      credentials: "same-origin",
      redirect: "error",
      cache: "no-store"
    });
    if (!response.ok) {
      if (response.status === 503) {
        const failure = await readBoundedJson(response, 4096, requestSignal).catch(() => null);
        if (failure && typeof failure === "object" && "detail" in failure &&
            failure.detail && typeof failure.detail === "object" && "code" in failure.detail) {
          const code = failure.detail.code;
          if (code === "g6-endpoint-missing" || code === "invalid-response" || code === "timeout") {
            throw new G6RequestError(code);
          }
        }
        throw new G6RequestError("service-unavailable");
      }
      void response.body?.cancel().catch(() => {});
      if (response.status === 404) {
        throw new G6RequestError(body ? "candidate-unavailable" : "service-unavailable");
      }
      if (response.status === 422 && body) throw new G6RequestError("invalid-input");
      throw new G6RequestError("http-error");
    }
    try {
      return await readBoundedJson(response, maxResponseBytes, requestSignal);
    } catch {
      throw new G6RequestError("invalid-response");
    }
  } catch (error) {
    if (signal.aborted) throw new G6RequestError("cancelled");
    if (deadline.aborted) throw new G6RequestError("timeout");
    throw error instanceof G6RequestError ? error : new G6RequestError("network");
  }
}

export async function getG6Capabilities(signal: AbortSignal) {
  const payload = await requestJson("/capabilities", signal);
  try {
    return decodeG6Capabilities(payload);
  } catch {
    throw new G6RequestError("invalid-response");
  }
}

export async function evaluateG6(request: G6EvaluationRequest, signal: AbortSignal) {
  try {
    assertG6EvaluationRequest(request);
  } catch {
    throw new G6RequestError("invalid-input");
  }
  const payload = await requestJson("/candidates/evaluate", signal, request);
  try {
    return decodeG6EvaluationResponse(payload, request);
  } catch {
    throw new G6RequestError("invalid-response");
  }
}
