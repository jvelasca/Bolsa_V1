/**
 * Smoke operativo temporal (no versionado): API+web en puertos alternativos (8011/5181)
 * sobre base PostgreSQL scratch, sin workers AUTO/PAPER. Recorre rutas clave, abre las
 * 17 secciones de Ayuda y comprueba invariantes de /api/health. Limpia procesos y base.
 */
import { spawn, spawnSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { loadEnvFile } from '../../scripts/lib/load-env.mjs';

loadEnvFile();

const API_PORT = 8011;
const WEB_PORT = 5181;
const INFRA_SRC = join(process.cwd(), 'packages', 'py', 'infrastructure', 'src');
const SEP = process.platform === 'win32' ? ';' : ':';
const OUT_DIR = join(process.cwd(), 'logs', 'tests');
mkdirSync(OUT_DIR, { recursive: true });

const results = {
  startedAt: new Date().toISOString(),
  apiPort: API_PORT,
  webPort: WEB_PORT,
  routes: [],
  helpSections: [],
  consoleErrors: [],
  health: null,
  ok: false,
};

function replaceDb(rawUrl, dbName) {
  if (!/^[a-zA-Z0-9_]+$/.test(dbName)) throw new Error('Nombre de base inválido');
  const q = rawUrl.indexOf('?');
  const base = q === -1 ? rawUrl : rawUrl.slice(0, q);
  const query = q === -1 ? '' : rawUrl.slice(q);
  return `${base.slice(0, base.lastIndexOf('/') + 1)}${dbName}${query}`;
}
function stripPrismaOnlyQuery(rawUrl) {
  const q = rawUrl.indexOf('?');
  if (q === -1) return rawUrl;
  const base = rawUrl.slice(0, q);
  const params = new URLSearchParams(rawUrl.slice(q + 1));
  params.delete('schema');
  const rest = params.toString();
  return rest ? `${base}?${rest}` : base;
}
function dbNameFromUrl(rawUrl) {
  const q = rawUrl.indexOf('?');
  const base = q === -1 ? rawUrl : rawUrl.slice(0, q);
  return base.slice(base.lastIndexOf('/') + 1);
}

const sourceUrl = (process.env.DATABASE_URL ?? '').trim();
if (!sourceUrl) throw new Error('DATABASE_URL no configurado');
const runId = `${Date.now().toString(36)}_${randomBytes(3).toString('hex')}`;
const scratchName = `bolsa_v1_smoke_${runId}`;
const adminUrl = stripPrismaOnlyQuery(replaceDb(sourceUrl, 'postgres'));
const scratchUrl = stripPrismaOnlyQuery(replaceDb(sourceUrl, scratchName));
results.scratchDatabase = scratchName;

function pythonEnv(extra = {}) {
  return {
    ...process.env,
    PYTHONPATH: [INFRA_SRC, process.env.PYTHONPATH].filter(Boolean).join(SEP),
    ...extra,
  };
}
function runPython(code, env = {}) {
  return spawnSync('python', ['-c', code], {
    cwd: process.cwd(),
    env: pythonEnv(env),
    encoding: 'utf8',
    windowsHide: true,
  });
}
function createDatabase() {
  const code = [
    'import os, psycopg',
    'url = os.environ["ADMIN_URL"]; name = os.environ["DB_NAME"]',
    'ident = \'"\' + name.replace(\'"\', \'""\') + \'"\'',
    'with psycopg.connect(url, autocommit=True, connect_timeout=10) as conn:',
    '    conn.execute(f"CREATE DATABASE {ident}")',
  ].join('\n');
  const r = runPython(code, { ADMIN_URL: adminUrl, DB_NAME: scratchName });
  if (r.status !== 0) throw new Error(`CREATE DATABASE falló: ${r.stderr}`);
}
function dropDatabase() {
  const code = [
    'import os, psycopg',
    'url = os.environ["ADMIN_URL"]; name = os.environ["DB_NAME"]',
    'ident = \'"\' + name.replace(\'"\', \'""\') + \'"\'',
    'with psycopg.connect(url, autocommit=True, connect_timeout=10) as conn:',
    '    conn.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()", (name,))',
    '    conn.execute(f"DROP DATABASE IF EXISTS {ident}")',
  ].join('\n');
  const r = runPython(code, { ADMIN_URL: adminUrl, DB_NAME: scratchName });
  if (r.status !== 0) console.error(`DROP DATABASE falló: ${r.stderr}`);
}
function migrateDatabase() {
  const r = runPython(
    'from bolsa_infrastructure.database.migrations import ensure_migrated; ensure_migrated()',
    { DATABASE_URL: scratchUrl, BOLSA_TEST_DB_ISOLATED: '1' },
  );
  if (r.status !== 0) throw new Error(`Alembic upgrade falló: ${r.stderr}`);
}
function seedDatabase() {
  const r = spawnSync(
    'pnpm',
    ['--filter', '@bolsa/database', 'db:seed'],
    {
      cwd: process.cwd(),
      env: { ...process.env, DATABASE_URL: scratchUrl },
      encoding: 'utf8',
      shell: process.platform === 'win32',
      windowsHide: true,
    },
  );
  if (r.status !== 0) throw new Error(`Seed falló: ${r.stderr || r.stdout}`);
}

function killTree(pid) {
  if (!pid) return;
  if (process.platform === 'win32') {
    spawnSync('taskkill', ['/PID', String(pid), '/T', '/F'], { windowsHide: true });
  } else {
    try { process.kill(pid, 'SIGTERM'); } catch {}
  }
}
async function waitForHttp(url, timeoutMs, label) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(url, { signal: AbortSignal.timeout(3000) });
      if (res.status < 500) return res;
    } catch {}
    await new Promise((r) => setTimeout(r, 1000));
  }
  throw new Error(`Timeout esperando ${label} en ${url}`);
}

let apiProc = null;
let webProc = null;
let browser = null;

async function main() {
  createDatabase();
  migrateDatabase();
  seedDatabase();

  const apiLogPath = join(OUT_DIR, 'smoke-api.log');
  const webLogPath = join(OUT_DIR, 'smoke-web.log');
  const apiOut = existsSync(apiLogPath) ? 'a' : 'w';
  const webOut = existsSync(webLogPath) ? 'a' : 'w';
  const apiLog = (await import('node:fs')).openSync(apiLogPath, apiOut);
  const webLog = (await import('node:fs')).openSync(webLogPath, webOut);

  apiProc = spawn('python', ['run_dev.py'], {
    cwd: join(process.cwd(), 'apps', 'api-python'),
    env: {
      ...process.env,
      DATABASE_URL: scratchUrl,
      API_PYTHON_PORT: String(API_PORT),
      API_HOST: '127.0.0.1',
      PYTHONPATH: join(process.cwd(), 'apps', 'api-python', 'src'),
      XTB_BRIDGE_AUTOSTART: '0',
      DIA_D_SIM_RUN_WORKER_ENABLED: 'false',
      PAPER_D_EXECUTE: '0',
      AUTO_RUNTIME_WORKER_ENABLED: 'false',
      PROVIDER_HEALTH_PROBE_ON_STARTUP: 'false',
      BOLSA_API_RELOAD: '0',
    },
    stdio: ['ignore', apiLog, apiLog],
    windowsHide: true,
  });

  webProc = spawn(
    process.platform === 'win32' ? 'cmd.exe' : 'pnpm',
    process.platform === 'win32'
      ? ['/c', 'pnpm --filter @bolsa/web dev']
      : ['--filter', '@bolsa/web', 'dev'],
    {
      cwd: process.cwd(),
      env: {
        ...process.env,
        WEB_PORT: String(WEB_PORT),
        WEB_HOST: '127.0.0.1',
        API_PYTHON_PORT: String(API_PORT),
      },
      stdio: ['ignore', webLog, webLog],
      windowsHide: true,
    },
  );

  const apiBase = `http://127.0.0.1:${API_PORT}`;
  const webBase = `http://127.0.0.1:${WEB_PORT}`;
  await waitForHttp(`${apiBase}/api/health/live`, 120_000, 'API live');
  const healthRes = await waitForHttp(`${apiBase}/api/health`, 120_000, 'API health');
  results.health = await healthRes.json();
  await waitForHttp(webBase, 120_000, 'web Vite');

  const { chromium } = await import(
    pathToFileURL(join(process.cwd(), 'apps', 'web', 'node_modules', '@playwright', 'test', 'index.mjs')).href
  );
  browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();
  page.on('console', (msg) => {
    if (msg.type() === 'error') {
      results.consoleErrors.push({ route: page.url(), text: msg.text() });
    }
  });
  page.on('pageerror', (err) => {
    results.consoleErrors.push({ route: page.url(), text: `pageerror: ${err.message}` });
  });

  const routes = [
    '/mesa',
    '/trading',
    '/auto',
    '/auto/simular-valor',
    '/auto-monitor',
    '/confirm',
    '/decision-journal',
  ];
  for (const route of routes) {
    const response = await page.goto(`${webBase}${route}`, {
      waitUntil: 'domcontentloaded',
      timeout: 60_000,
    });
    await page.waitForLoadState('networkidle', { timeout: 15_000 }).catch(() => {});
    await page.waitForTimeout(500);
    const bodyText = (await page.locator('body').innerText()).replace(/\s+/g, ' ').trim();
    results.routes.push({
      route,
      finalUrl: page.url(),
      status: response?.status() ?? null,
      title: await page.title(),
      bodyLength: bodyText.length,
      snippet: bodyText.slice(0, 160),
    });
  }

  // Abrir las 17 secciones de Ayuda.
  const registryText = readFileSync(
    join(process.cwd(), 'apps', 'web', 'src', 'features', 'help', 'help-registry.ts'),
    'utf8',
  );
  const labels = [...registryText.matchAll(/^\s{4}label: "([^"]+)",$/gm)].map((m) => m[1]);
  if (labels.length !== 17) throw new Error(`Esperaba 17 secciones y leí ${labels.length}`);

  await page.goto(`${webBase}/mesa`, { waitUntil: 'domcontentloaded' });
  await page.waitForLoadState('networkidle', { timeout: 15_000 }).catch(() => {});
  await page.getByRole('button', { name: 'Ayuda' }).click();
  await page.getByRole('menu').waitFor({ state: 'visible', timeout: 10_000 });
  const menuItems = await page.getByRole('menuitem').allInnerTexts();
  results.helpMenuItems = menuItems;
  await page.getByRole('menuitem', { name: labels[0], exact: true }).click();
  await page.getByRole('dialog').waitFor({ state: 'visible', timeout: 10_000 });

  for (const label of labels) {
    await page.getByRole('dialog').getByRole('button', { name: label, exact: true }).click();
    const heading = await page.getByRole('dialog').locator('h2').innerText();
    results.helpSections.push({ label, heading, matches: heading === label });
  }
  const closeButtons = page.getByRole('dialog').getByRole('button', { name: 'Cerrar' });
  await closeButtons.last().click();

  const invariants = {
    databaseOk: results.health?.database?.status === 'ok',
    autoWorkerDisabled: results.health?.auto_runtime?.worker_enabled === false,
    simWorkerFlagFalse: results.health?.components?.dia_d_sim_worker?.details?.workerEnabled === false,
    activationAllowedFalse: results.health?.components?.dia_d_sim_worker?.details?.activationAllowed === false,
  };
  results.invariants = invariants;

  const allRoutesRendered = results.routes.every((r) => r.bodyLength > 50 && r.status === 200);
  const allHelp = results.helpSections.length === 17 && results.helpSections.every((s) => s.matches);
  results.ok =
    allRoutesRendered &&
    allHelp &&
    results.consoleErrors.length === 0 &&
    Object.values(invariants).every(Boolean);

  writeFileSync(
    join(OUT_DIR, 'smoke-ui-results.json'),
    JSON.stringify(results, null, 2),
    'utf8',
  );
  console.log(JSON.stringify({ ok: results.ok, routes: results.routes.length, help: results.helpSections.length, consoleErrors: results.consoleErrors.length, invariants }, null, 2));
  if (!results.ok) process.exitCode = 1;
}

try {
  await main();
} catch (error) {
  console.error(`SMOKE ERROR: ${error?.stack || error}`);
  writeFileSync(
    join(OUT_DIR, 'smoke-ui-results.json'),
    JSON.stringify({ ...results, ok: false, error: String(error?.message || error) }, null, 2),
    'utf8',
  );
  process.exitCode = 1;
} finally {
  if (browser) await browser.close().catch(() => {});
  killTree(apiProc?.pid);
  killTree(webProc?.pid);
  dropDatabase();
}
