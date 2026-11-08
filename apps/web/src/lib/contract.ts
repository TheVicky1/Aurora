import Ajv2020, { type ValidateFunction } from "ajv/dist/2020";
import addFormats from "ajv-formats";
import rawContract from "../../../../packages/shared-contracts/simulator-api-v1.schema.json";

export const CONTRACT_VERSION = 1;

type ContractCatalog = {
  $id: string;
  $defs: Record<string, unknown>;
  "x-contract-version": number;
};

const catalog = rawContract as ContractCatalog;

if (catalog["x-contract-version"] !== CONTRACT_VERSION) {
  throw new Error(`Unsupported simulator contract version: ${catalog["x-contract-version"]}`);
}

const ajv = new Ajv2020({ allErrors: true, strict: true });
addFormats(ajv);
ajv.addKeyword({ keyword: "x-contract-version", schemaType: "number", valid: true });
ajv.addSchema(catalog, catalog.$id);

function validatorFor(definition: string): ValidateFunction {
  const validator = ajv.getSchema(`${catalog.$id}#/$defs/${definition}`);
  if (!validator) {
    throw new Error(`Generated simulator contract is missing ${definition}.`);
  }
  return validator;
}

const validateSimulationRequest = validatorFor("SimulationRequest-Input");
const validateCapabilities = validatorFor("CapabilityResponse");
const validateUnavailable = validatorFor("CapabilityUnavailableResponse");

export function assertContract<T>(validator: ValidateFunction, payload: unknown, label: string): T {
  if (!validator(payload)) {
    throw new Error(`${label} did not match the generated simulator contract: ${ajv.errorsText(validator.errors)}`);
  }
  return payload as T;
}

export function assertSimulationRequest<T>(payload: unknown): T {
  return assertContract<T>(validateSimulationRequest, payload, "Simulation request");
}

export function assertCapabilities<T>(payload: unknown): T {
  return assertContract<T>(validateCapabilities, payload, "Capabilities response");
}

export function assertCapabilityUnavailable<T>(payload: unknown): T {
  return assertContract<T>(validateUnavailable, payload, "Capability-unavailable response");
}
