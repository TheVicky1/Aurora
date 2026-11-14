import Ajv from "ajv";
import addFormats from "ajv-formats";
import catalog from "../../../../../packages/shared-contracts/mission-design.schema.json";
import type { MissionDesignContractCatalog } from "@/generated/mission-design-contracts";

export type MissionRequest = MissionDesignContractCatalog["request"];
export type MissionResponse = MissionDesignContractCatalog["response"];
const ajv = new Ajv({ allErrors: true, strict: false });
addFormats(ajv);
export const validateMissionRequest = ajv.compile<MissionRequest>({ ...catalog.properties.request, $defs: catalog.$defs });
export const validateMissionResponse = ajv.compile<MissionResponse>({ ...catalog.properties.response, $defs: catalog.$defs });
