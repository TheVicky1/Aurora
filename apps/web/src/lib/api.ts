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

const apiBaseUrl = process.env.NEXT_PUBLIC_SIMULATOR_API_BASE_URL ?? "";

function endpoint(path: string): string {
  return `${apiBaseUrl.replace(/\/$/, "")}${path}`;
}

export class ApiTransportError extends Error {}

type ValidationIssue = { loc?: unknown; msg?: unknown };

async function parseJson(response: Response, label: string): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    throw new ApiTransportError(`${label} was not valid JSON.`);
  }
}

function validationMessage(payload: unknown): string | null {
  if (!payload || typeof payload !== "object" || !("detail" in payload)) {
    return null;
  }
  const detail = payload.detail;
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (!Array.isArray(detail)) {
    return null;
  }
  const messages = detail.flatMap((issue: ValidationIssue) => {
    if (!issue || typeof issue !== "object" || typeof issue.msg !== "string") {
      return [];
    }
    const location = Array.isArray(issue.loc)
      ? issue.loc.filter((part): part is string | number => typeof part === "string" || typeof part === "number")
        .filter((part) => part !== "body").join(" → ")
      : "";
    return [location ? `${location}: ${issue.msg}` : issue.msg];
  });
  return messages.length > 0 ? messages.join("; ") : null;
}

async function readValidationMessage(response: Response): Promise<string> {
  try {
    return validationMessage(await parseJson(response, "The validation response"))
      ?? "The API rejected the request. Review the submitted values.";
  } catch {
    return "The API rejected the request. Review the submitted values.";
  }
}

export async function getCapabilities(fetcher: typeof fetch = fetch): Promise<CapabilityResponse> {
  let response: Response;
  try {
    response = await fetcher(endpoint("/api/v1/capabilities"), { headers: { Accept: "application/json" } });
  } catch {
    throw new ApiTransportError("The simulator service could not be reached. Try again.");
  }
  if (!response.ok) {
    throw new ApiTransportError(`The simulator capability check returned HTTP ${response.status}.`);
  }
  return assertCapabilities<CapabilityResponse>(await parseJson(response, "The capability response"));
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
  let response: Response;
  try {
    response = await fetcher(endpoint("/api/v1/simulations"), {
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
          await parseJson(response, "The unavailable-capability response")
        )
      };
    } catch {
      return { kind: "transport", message: "The unavailable-capability response did not match the public contract." };
    }
  }
  if (response.status === 422) {
    return { kind: "validation", message: await readValidationMessage(response) };
  }
  return { kind: "transport", message: `The simulator returned unexpected HTTP ${response.status}.` };
}
