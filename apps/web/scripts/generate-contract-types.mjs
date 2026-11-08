import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { compile } from "json-schema-to-typescript";

const applicationRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const repositoryRoot = resolve(applicationRoot, "..", "..");
const schemaPath = resolve(repositoryRoot, "packages/shared-contracts/simulator-api-v1.schema.json");
const outputPath = resolve(applicationRoot, "src/generated/simulator-contracts.ts");
const catalog = JSON.parse(await readFile(schemaPath, "utf8"));
const source = await compile(catalog, "SimulatorApiContractCatalog", {
  bannerComment: "/* Generated from simulator-api-v1.schema.json. Do not edit. */",
  strictIndexSignatures: true
});

await mkdir(dirname(outputPath), { recursive: true });
await writeFile(outputPath, `${source.trimEnd()}\n`, { encoding: "utf8", flush: true });
