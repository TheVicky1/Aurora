import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { compile } from "json-schema-to-typescript";

const applicationRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const repositoryRoot = resolve(applicationRoot, "..", "..");
const contracts = [
  ["simulator-api-v1.schema.json", "simulator-contracts.ts", "SimulatorApiContractCatalog"],
  ["assessment-v1.schema.json", "assessment-contracts.ts", "AssessmentContractCatalog"]
];
for (const [schemaName, outputName, title] of contracts) {
  const schemaPath = resolve(repositoryRoot, "packages/shared-contracts", schemaName);
  const outputPath = resolve(applicationRoot, "src/generated", outputName);
  const catalog = JSON.parse(await readFile(schemaPath, "utf8"));
  const source = await compile(catalog, title, {
    bannerComment: `/* Generated from ${schemaName}. Do not edit. */`,
    strictIndexSignatures: true
  });
  await mkdir(dirname(outputPath), { recursive: true });
  await writeFile(outputPath, `${source.trimEnd()}\n`, { encoding: "utf8", flush: true });
}
