import { readFile, writeFile } from 'node:fs/promises';
import { compile } from 'json-schema-to-typescript';
const catalog = JSON.parse(await readFile(new URL('../../../packages/shared-contracts/mission-design.schema.json', import.meta.url), 'utf8'));
const source = await compile(catalog, 'MissionDesignContractCatalog', { bannerComment: '/* Generated from canonical Python M4 models. Do not edit. */', strictIndexSignatures: true });
await writeFile(new URL('../src/generated/mission-design-contracts.ts', import.meta.url), source);
