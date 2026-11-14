import { readBoundedJson } from "@/lib/bounded-json";
import type {
  CapabilityResponse,
  CapabilityUnavailableResponse,
  SimulationRequest
} from "@/generated/simulator-contracts";
import {
  assertCapabilities,
  assertCapabilityUnavailable,
  assertSimulationRequest
} from "@/lib/contract";

export class ApiTransportError extends Error {}

const transport = { mode: "same-origin", redirect: "error", cache: "no-store" } as const;

export async function getCapabilities(fetcher: typeof fetch = fetch): Promise<CapabilityResponse> {
  const signal = AbortSignal.timeout(8000);
  let response: Response;
  try {
    response = await fetcher("/api/v1/capabilities", { ...transport, signal, headers: { Accept: "application/json" } });
  } catch {
    throw new ApiTransportError("The simulator service could not be reached. Try again.");
  }
  if (!response.ok) {
    void response.body?.cancel().catch(() => {});
    throw new ApiTransportError(`The simulator capability check returned HTTP ${response.status}.`);
  }
  try {
    return assertCapabilities<CapabilityResponse>(await readBoundedJson(response, 16 * 1024, signal));
  } catch {
    throw new ApiTransportError("The capability response did not match the generated simulator contract.");
  }
}

export type SubmissionOutcome =
  | { kind: "unavailable"; payload: CapabilityUnavailableResponse }
  | { kind: "validation"; message: string }
  | { kind: "transport"; message: string };

export async function submitSimulation(
  request: SimulationRequest,
  fetcher: typeof fetch = fetch
): Promise<SubmissionOutcome> {
  assertSimulationRequest<SimulationRequest>(request);
  const signal = AbortSignal.timeout(8000);
  let response: Response;
  try {
    response = await fetcher("/api/v1/simulations", {
      ...transport, signal,
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(request)
    });
  } catch {
    return { kind: "transport", message: "The simulator service could not be reached. Try again." };
  }
  if (response.status === 503) {
    try {
      return {
        kind: "unavailable",
        payload: assertCapabilityUnavailable<CapabilityUnavailableResponse>(
          await readBoundedJson(response, 16 * 1024, signal)
        )
      };
    } catch {
      return { kind: "transport", message: "The unavailable-capability response did not match the public contract." };
    }
  }
  void response.body?.cancel().catch(() => {});
  if (response.status === 422) {
    return { kind: "validation", message: "The API rejected the request. Review the submitted values." };
  }
  return { kind: "transport", message: `The simulator returned unexpected HTTP ${response.status}.` };
}
