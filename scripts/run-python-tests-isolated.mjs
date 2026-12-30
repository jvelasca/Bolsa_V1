/**
 * Runner de la batería Python sobre una base PostgreSQL efímera y exclusiva (F-01).
 *
 * Por qué existe: los tests de migraciones destructivas (042/043/045) hacen
 * downgrade/upgrade y la suite purga residuos; ejecutarlos contra ``bolsa_v1`` mientras
 * el stack local (API, scheduler, workers) escribe en ella provoca deadlocks y carreras.
 *
 * Qué hace:
 *  1. Crea ``bolsa_v1_test_<runid>`` en el servidor PostgreSQL configurado en
 *     ``DATABASE_URL`` (nunca escribe credenciales en logs).
 *  2. Lleva la base efímera a Alembic head.
 *  3. Lanza pytest con ``DATABASE_URL`` apuntando a la base efímera y
 *     ``BOLSA_TEST_DB_ISOLATED=1``.
 *  4. En ``finally`` (también ante error o señal) expulsa conexiones y borra la base.
 *
 * Invariantes:
 *  - nunca usa la base de desarrollo como base de tests;
 *  - la base efímera desaparece al terminar;
 *  - no toca evidencias, tags ni configuración de activación.
 */
import { spawn, spawnSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { join } from 'node:path';
import { loadEnvFile } from './lib/load-env.mjs';
import { logError, logInfo } from './lib/logger.mjs';
import { runPnpm } from './lib/pnpm.mjs';

loadEnvFile();

const INFRA_SRC = join(process.cwd(), 'packages', 'py', 'infrastructure', 'src');
const SEP = process.platform === 'win32' ? ';' : ':';
const DEFAULT_TARGETS = [
  'packages/py/domain/tests',
  'packages/py/market/tests',
  'packages/py/application/tests',
  'packages/py/analytics/tests',
  'apps/api-python/tests',
];

function fail(message) {
  logError('test:py', message);
  process.exit(1);
}

function replaceDatabaseName(rawUrl, dbName) {
  if (!/^[a-zA-Z0-9_]+$/.test(dbName)) {
    throw new Error(`Nombre de base inválido: ${dbName}`);
  }
  const qIndex = rawUrl.indexOf('?');
  const base = qIndex === -1 ? rawUrl : rawUrl.slice(0, qIndex);
  const query = qIndex === -1 ? '' : rawUrl.slice(qIndex);
  const slash = base.lastIndexOf('/');
  if (slash === -1) {
    throw new Error('DATABASE_URL no tiene segmento de base de datos');
  }
  return `${base.slice(0, slash + 1)}${dbName}${query}`;
}

/**
 * ``psycopg`` no entiende el parámetro Prisma ``?schema=public``; se retira de las URLs
 * que se pasan al runner (los tests ya normalizan la URL con ``split('?')``).
 */
function stripPrismaOnlyQuery(rawUrl) {
  const qIndex = rawUrl.indexOf('?');
  if (qIndex === -1) return rawUrl;
  const base = rawUrl.slice(0, qIndex);
  const params = new URLSearchParams(rawUrl.slice(qIndex + 1));
  params.delete('schema');
  const rest = params.toString();
  return rest ? `${base}?${rest}` : base;
}

function databaseNameFromUrl(rawUrl) {
  const qIndex = rawUrl.indexOf('?');
  const base = qIndex === -1 ? rawUrl : rawUrl.slice(0, qIndex);
  return base.slice(base.lastIndexOf('/') + 1);
}

const sourceUrl = (process.env.DATABASE_URL ?? '').trim();
if (!sourceUrl) {
  fail('DATABASE_URL no configurado en el entorno ni en .env; no puedo crear la base efímera.');
}
const sourceDb = databaseNameFromUrl(sourceUrl);
if (sourceDb === 'bolsa_v1') {
  logInfo(
    'test:py',
    'DATABASE_URL apunta a bolsa_v1 (desarrollo): se usará solo para CREATE/DROP de una base efímera; los tests no conectarán a bolsa_v1.',
  );
} else {
  logInfo('test:py', `Origen administrativo: base ${sourceDb} (se creará una base efímera independiente).`);
}

const runId = `${Date.now().toString(36)}_${randomBytes(3).toString('hex')}`;
const testDbName = `bolsa_v1_test_${runId}`;
const adminUrl = stripPrismaOnlyQuery(replaceDatabaseName(sourceUrl, 'postgres'));
const testUrl = stripPrismaOnlyQuery(replaceDatabaseName(sourceUrl, testDbName));
// Mismo intérprete que el `test:py` original (`python` del PATH) salvo override explícito:
// la venv del repo puede tener DLLs bloqueadas por Smart App Control (p. ej. numba).
const python = process.env.PYTHON || 'python';

function pythonEnv(extra = {}) {
  return {
    ...process.env,
    PYTHONPATH: [INFRA_SRC, process.env.PYTHONPATH].filter(Boolean).join(SEP),
    ...extra,
  };
}

function runPythonInline(code, env) {
  return spawnSync(python, ['-c', code], {
    cwd: process.cwd(),
    env: pythonEnv(env),
    encoding: 'utf8',
    windowsHide: true,
  });
}

function createEphemeralDatabase() {
  const code = [
    'import os, psycopg',
    'url = os.environ["BOLSA_TEST_ADMIN_URL"]',
    'name = os.environ["BOLSA_TEST_DB_NAME"]',
    'ident = \'"\' + name.replace(\'"\', \'""\') + \'"\'',
    'with psycopg.connect(url, autocommit=True, connect_timeout=10) as conn:',
    '    conn.execute(f"CREATE DATABASE {ident}")',
  ].join('\n');
  const result = runPythonInline(code, {
    BOLSA_TEST_ADMIN_URL: adminUrl,
    BOLSA_TEST_DB_NAME: testDbName,
  });
  if (result.status !== 0) {
    throw new Error(`No se pudo crear la base efímera ${testDbName}: ${(result.stderr || '').trim()}`);
  }
}

function dropEphemeralDatabase() {
  const code = [
    'import os, psycopg',
    'url = os.environ["BOLSA_TEST_ADMIN_URL"]',
    'name = os.environ["BOLSA_TEST_DB_NAME"]',
    'ident = \'"\' + name.replace(\'"\', \'""\') + \'"\'',
    'with psycopg.connect(url, autocommit=True, connect_timeout=10) as conn:',
    '    conn.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()", (name,))',
    '    conn.execute(f"DROP DATABASE IF EXISTS {ident}")',
  ].join('\n');
  const result = runPythonInline(code, {
    BOLSA_TEST_ADMIN_URL: adminUrl,
    BOLSA_TEST_DB_NAME: testDbName,
  });
  if (result.status !== 0) {
    logError(
      'test:py',
      `No se pudo borrar la base efímera ${testDbName}: ${(result.stderr || '').trim()}`,
    );
    return false;
  }
  return true;
}

function countConnections(dbName) {
  const code = [
    'import os, psycopg',
    'url = os.environ["BOLSA_TEST_ADMIN_URL"]',
    'with psycopg.connect(url, autocommit=True, connect_timeout=10) as conn:',
    '    row = conn.execute("SELECT count(*) FROM pg_stat_activity WHERE datname = %s", (os.environ["BOLSA_TEST_DB_NAME"],)).fetchone()',
    'print(int(row[0]) if row else 0)',
  ].join('\n');
  const result = runPythonInline(code, {
    BOLSA_TEST_ADMIN_URL: adminUrl,
    BOLSA_TEST_DB_NAME: dbName,
  });
  if (result.status !== 0) return null;
  const parsed = Number.parseInt(String(result.stdout || '').trim(), 10);
  return Number.isFinite(parsed) ? parsed : null;
}

function sampleConnections() {
  const code = [
    'import os, psycopg',
    'url = os.environ["BOLSA_TEST_ADMIN_URL"]',
    'target = os.environ["BOLSA_TEST_DB_NAME"]',
    'with psycopg.connect(url, autocommit=True, connect_timeout=10) as conn:',
    '    row = conn.execute("SELECT count(*) FILTER (WHERE datname = %s), count(*) FILTER (WHERE datname = %s) FROM pg_stat_activity", (target, "bolsa_v1")).fetchone()',
    'print(f"{int(row[0])},{int(row[1])}")',
  ].join('\n');
  const result = runPythonInline(code, {
    BOLSA_TEST_ADMIN_URL: adminUrl,
    BOLSA_TEST_DB_NAME: testDbName,
  });
  if (result.status !== 0) return null;
  const [targetRaw, devRaw] = String(result.stdout || '').trim().split(',');
  const target = Number.parseInt(targetRaw, 10);
  const dev = Number.parseInt(devRaw, 10);
  if (!Number.isFinite(target) || !Number.isFinite(dev)) return null;
  return { target, dev };
}

function migrateEphemeralDatabase() {
  const code =
    'from bolsa_infrastructure.database.migrations import ensure_migrated; ensure_migrated()';
  const result = spawnSync(python, ['-c', code], {
    cwd: process.cwd(),
    env: pythonEnv({
      DATABASE_URL: testUrl,
      BOLSA_TEST_DB_ISOLATED: '1',
    }),
    stdio: 'inherit',
    windowsHide: true,
  });
  if (result.status !== 0) {
    throw new Error(`Alembic upgrade head falló sobre la base efímera (código ${result.status ?? 1})`);
  }
}

/**
 * Siembra catálogo IBEX y cuenta/portfolio base en la base efímera. Sin esto, los tests
 * de integración que leen `/api/instruments` o la lista IBEX fallan por catálogo vacío.
 */
function seedEphemeralDatabase() {
  const result = runPnpm(['--filter', '@bolsa/database', 'db:seed'], {
    env: { DATABASE_URL: testUrl },
  });
  if (result.status !== 0) {
    throw new Error(`Seed falló sobre la base efímera (código ${result.status ?? 1})`);
  }
}

/**
 * Completa el catálogo sembrado con los datos que el stack local acumula en su base
 * (fundamentales con ``marketCap``/``advUsd`` y sector). Los tests de integración que
 * abren cartera los necesitan para no vetar por ``MinMarketCap_unmeasured``; es un
 * fixture de test, no altera el seed de producto ni la base de desarrollo.
 */
function seedTestCatalogFixtures() {
  const code = [
    'import json, os, psycopg',
    'from datetime import datetime, timezone',
    'url = os.environ["BOLSA_TEST_DB_URL"]',
    'fetched_at = datetime.now(timezone.utc).isoformat()',
    'fundamentals = {"marketCap": 8.0e11, "advUsd": 5.0e8, "sector": "Industrials", "fetchedAt": fetched_at}',
    'payload = json.dumps(fundamentals)',
    'with psycopg.connect(url, autocommit=True) as conn:',
    '    conn.execute(',
    '        "UPDATE instruments SET sector = COALESCE(NULLIF(sector, \'\'), \'Industrials\'), "',
    '        "profile_snapshot = COALESCE(profile_snapshot, \'{}\'::jsonb) || jsonb_build_object(\'fundamentals\', %s::jsonb)",',
    '        (payload,),',
    '    )',
  ].join('\n');
  const result = runPythonInline(code, { BOLSA_TEST_DB_URL: testUrl });
  if (result.status !== 0) {
    throw new Error(
      `No se pudieron sembrar fundamentales de test: ${(result.stderr || '').trim()}`,
    );
  }
  logInfo('test:py', 'Catálogo de test completado (fundamentales/sector deterministas).');
}

function spawnPytest(targets) {
  return new Promise((resolve) => {
    const child = spawn(python, ['-m', 'pytest', ...targets, '-q'], {
      cwd: process.cwd(),
      env: pythonEnv({
        DATABASE_URL: testUrl,
        BOLSA_TEST_DB_ISOLATED: '1',
      }),
      stdio: 'inherit',
      windowsHide: true,
    });
    const forward = (signal) => {
      try {
        child.kill(signal);
      } catch {
        /* el hijo ya terminó */
      }
    };
    process.once('SIGINT', () => forward('SIGINT'));
    process.once('SIGTERM', () => forward('SIGTERM'));
    child.on('error', (error) => {
      logError('test:py', `No se pudo lanzar pytest: ${error.message}`);
      resolve(1);
    });
    child.on('exit', (code, signal) => {
      if (signal) resolve(1);
      else resolve(code ?? 1);
    });
  });
}

const extraTargets = process.argv.slice(2);
const targets = extraTargets.length > 0 ? extraTargets : DEFAULT_TARGETS;
let exitCode = 1;
let created = false;

try {
  createEphemeralDatabase();
  created = true;
  logInfo('test:py', `Base efímera creada: ${testDbName}`);
  migrateEphemeralDatabase();
  seedEphemeralDatabase();
  seedTestCatalogFixtures();
  logInfo('test:py', 'Alembic head + seed aplicados en la base efímera; lanzando pytest.');
  const baselineTargetConnections = countConnections(testDbName);
  let maxTargetDuringRun = 0;
  let maxDevDuringRun = 0;
  const watcher = setInterval(() => {
    const sample = sampleConnections();
    if (!sample) return;
    maxTargetDuringRun = Math.max(maxTargetDuringRun, sample.target);
    maxDevDuringRun = Math.max(maxDevDuringRun, sample.dev);
  }, 15000);
  try {
    exitCode = await spawnPytest(targets);
  } finally {
    clearInterval(watcher);
  }
  const finalTargetConnections = countConnections(testDbName);
  logInfo(
    'test:py',
    `Conexiones pg_stat_activity: base efímera antes/después=${baselineTargetConnections ?? '?'}/${finalTargetConnections ?? '?'}, máximo durante ejecución=${maxTargetDuringRun}; bolsa_v1 máximo observado=${maxDevDuringRun}`,
  );
} catch (error) {
  logError('test:py', error instanceof Error ? error.message : String(error));
  exitCode = 1;
} finally {
  if (created) {
    const dropped = dropEphemeralDatabase();
    if (dropped) {
      logInfo('test:py', `Base efímera eliminada: ${testDbName}`);
    } else {
      exitCode = 1;
    }
  }
}

process.exit(exitCode);
