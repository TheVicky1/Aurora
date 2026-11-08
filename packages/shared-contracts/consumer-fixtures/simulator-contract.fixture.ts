/**
 * A dependency-free TypeScript consumer fixture for D3-01.
 *
 * D3-03 will type-check this file once the frontend toolchain exists. It imports
 * the generated source of truth instead of declaring hand-maintained API types.
 */
import simulatorApiSchema from "../simulator-api-v1.schema.json" with { type: "json" };

const requiredContractModels = [
  "simulation_request",
  "simulation_result",
  "health_response",
  "capability_response",
  "capability_unavailable_response",
] as const;

for (const modelName of requiredContractModels) {
  if (!(modelName in simulatorApiSchema.properties)) {
    throw new Error(`Generated simulator schema is missing ${modelName}.`);
  }
}

if (simulatorApiSchema["x-contract-version"] !== 1) {
  throw new Error("Unsupported simulator API contract version.");
}

export const simulatorContractFixture = {
  schemaId: simulatorApiSchema.$id,
  contractVersion: simulatorApiSchema["x-contract-version"],
  requestProperty: "simulation_request",
  unavailableResponseProperty: "capability_unavailable_response",
} as const;
