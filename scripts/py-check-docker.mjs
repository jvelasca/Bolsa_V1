#!/usr/bin/env node
/**
 * Ejecuta un comando Python del workspace dentro de un contenedor Linux.
 *
 * Motivo: en Windows local, Control de aplicaciones bloquea DLLs nativas de
 * `grimp._rustgrimp` (import-linter) y `llvmlite` (vectorbt/numba). Este
 * wrapper reproduce la verificación en Linux sin tocar el `.venv` de Windows,
 * sin modificar `uv.lock` (`uv sync --frozen`) y reutilizando una caché de uv.
 *
 * Uso:
 *   node scripts/py-check-docker.mjs lint-imports --config packages/py/.importlinter
 *   node scripts/py-check-docker.mjs pytest packages/py/analytics/tests/test_vectorbt_optuna.py -q
 */
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);

if (args.length === 0) {
  console.error('Uso: node scripts/py-check-docker.mjs <comando> [args...]');
  process.exit(2);
}

const image = process.env.PY_CHECK_DOCKER_IMAGE ?? 'ghcr.io/astral-sh/uv:python3.12-bookworm';
const cacheVolume = process.env.PY_CHECK_DOCKER_CACHE_VOLUME ?? 'bolsa-v1-uv-cache';

function shellQuote(value) {
  return `'${String(value).replace(/'/g, `'\\''`)}'`;
}

const command = [
  'uv sync --frozen --all-packages --quiet',
  `uv run --frozen --no-sync ${args.map(shellQuote).join(' ')}`,
].join(' && ');

const dockerArgs = [
  'run',
  '--rm',
  '--mount',
  `type=bind,source=${repoRoot.replace(/\\/g, '/')},target=/workspace`,
  '-w',
  '/workspace',
  '-e',
  'UV_PROJECT_ENVIRONMENT=/tmp/venv',
  '-e',
  'UV_LINK_MODE=copy',
  '-v',
  `${cacheVolume}:/root/.cache/uv`,
  image,
  'sh',
  '-lc',
  command,
];

const result = spawnSync('docker', dockerArgs, { stdio: 'inherit' });

if (result.error) {
  console.error(`py-check-docker: no se pudo ejecutar docker: ${result.error.message}`);
  process.exit(1);
}

process.exit(result.status ?? 1);
