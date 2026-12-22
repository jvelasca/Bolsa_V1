import { ensureProjectDatabase, printDockerInstallHelp, checkPort, findDockerExe, isPostgresReady } from './lib/docker.mjs';
import { readAlembicRevision, runDbMigrateDeploy, runDbSeed } from './lib/db.mjs';
import { logError, logInfo, writeAgentLog } from './lib/logger.mjs';
import { loadEnvFile } from './lib/load-env.mjs';
import { assertLocalDatabaseTarget, databaseIdentity } from './lib/database-target.mjs';
import {
  expectedAlembicHead,
  shouldSkipMigrateDeploy,
  writeMigrateStamp,
} from './lib/migrate-cache.mjs';

loadEnvFile();

const pingOnly = process.argv.includes('--ping');
const withMigrate = process.argv.includes('--migrate');
const forceMigrate = process.argv.includes('--force-migrate');

async function ensurePing() {
  const docker = findDockerExe();
  if (docker && isPostgresReady(docker)) {
    return { ok: true, message: 'PostgreSQL listo (pg_isready)' };
  }
  // Sin CLI docker: TCP como señal débil.
  const postgresUp = await checkPort('127.0.0.1', 5432);
  if (postgresUp && !docker) {
    return { ok: true, message: 'PostgreSQL responde en localhost:5432' };
  }
  return {
    ok: false,
    step: 'postgres',
    error: 'POSTGRES_DOWN',
    message:
      'PostgreSQL no está listo en localhost:5432. Abre Docker Desktop y ejecuta: node scripts/db-ensure.mjs',
  };
}

function applyMigrations({ label }) {
  const target = assertLocalDatabaseTarget();
  if (!target.ok) {
    throw new Error(target.reason);
  }
  const live = readAlembicRevision();
  const expected = expectedAlembicHead();
  const identity = databaseIdentity();
  const { skip, fp } = shouldSkipMigrateDeploy({
    databaseIdentity: identity,
    liveRevision: live,
    expectedHead: expected,
  });
  if (skip && !forceMigrate) {
    logInfo(
      'db-ensure',
      `Migraciones al día — skip Alembic upgrade (${label}; db=${identity}; rev=${live})`,
    );
    return;
  }
  logInfo('db-ensure', `Aplicando migraciones Alembic sobre ${identity}...`);
  logInfo(
    'db-ensure',
    'Aviso: alembic upgrade no es inocuo. La revisión 083 borra duplicados de dia_d_study_feedback_journal; el downgrade no los restaura.',
  );
  runDbMigrateDeploy();
  writeMigrateStamp(fp, { db: identity, revision: readAlembicRevision() || expected });
}

const result = pingOnly ? await ensurePing() : await ensureProjectDatabase();

writeAgentLog('db-ensure', {
  status: result.ok ? 'ready' : 'failed',
  step: result.step ?? 'complete',
  dockerStarted: result.dockerStarted ?? false,
  postgresStarted: result.postgresStarted ?? false,
  message: result.message,
  error: result.error,
});

if (!result.ok) {
  logError('db-ensure', result.message ?? 'Fallo al preparar Docker/PostgreSQL', result);
  if (!pingOnly) printDockerInstallHelp();
  process.exit(1);
}

if (result.dockerStarted) {
  logInfo('db-ensure', 'Docker Desktop se abrió automáticamente');
}
if (result.postgresStarted) {
  logInfo('db-ensure', 'Contenedor bolsa-postgres iniciado');
}

if (!pingOnly) {
  try {
    applyMigrations({ label: 'full' });
    logInfo('db-ensure', 'Cargando catálogo IBEX...');
    runDbSeed();
  } catch (error) {
    logError('db-ensure', error instanceof Error ? error.message : 'Error en BD');
    process.exit(1);
  }
  logInfo('db-ensure', 'Docker, PostgreSQL y catálogo IBEX listos');
} else if (withMigrate) {
  try {
    applyMigrations({ label: 'ping+migrate' });
  } catch (error) {
    logError('db-ensure', error instanceof Error ? error.message : 'Error en BD');
    process.exit(1);
  }
  logInfo('db-ensure', 'PostgreSQL listo (ping + migrate)');
} else {
  logInfo('db-ensure', 'PostgreSQL OK (ping)');
}
