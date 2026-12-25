/**
 * Cargador de los vectores compartidos Python/TS (`tests/fixtures/data-quality/vectors.json`).
 * Sólo para pruebas: se parsea de nuevo en cada llamada para evitar mutaciones entre tests.
 */

import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import type { DataQualityContractV1 } from "@bolsa/shared";

export type DataQualityVectors = {
  asOf: string;
  validContracts: Array<{ name: string; contract: DataQualityContractV1 }>;
  missingContracts: Array<{
    name: string;
    input: {
      source: string;
      reason?: string;
      valueState?: string;
      freshness?: string;
    };
    contract: DataQualityContractV1;
  }>;
  tamperedContracts: Array<{
    name: string;
    contract: Record<string, unknown>;
    expectedError: string;
  }>;
  freshnessCases: Array<{
    name: string;
    observedAt: unknown;
    now: unknown;
    maxAgeSeconds?: number | null;
    dimension?: string | null;
    expectedState: string;
    expectedReason: string | null;
  }>;
  pipeline: {
    journalEntry: Record<string, unknown>;
    decisionDto: {
      decisionId?: string | null;
      dataQuality: DataQualityContractV1;
      [key: string]: unknown;
    };
    contract: DataQualityContractV1;
  };
};

const HERE = path.dirname(fileURLToPath(import.meta.url));
const VECTORS_PATH = path.resolve(
  HERE,
  "../../../../tests/fixtures/data-quality/vectors.json",
);

export function loadDataQualityVectors(): DataQualityVectors {
  return JSON.parse(readFileSync(VECTORS_PATH, "utf8")) as DataQualityVectors;
}

export function vectorContract(name: string): DataQualityContractV1 {
  const vectors = loadDataQualityVectors();
  const found = vectors.validContracts.find((item) => item.name === name);
  if (!found) {
    throw new Error(`vector contract no encontrado: ${name}`);
  }
  return found.contract;
}
