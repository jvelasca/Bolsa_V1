/**
 * Evidencia P0/smoke — adaptación del script temporal del Incremento 4 (reconstruido desde
 * la transcripción) para persistir la salida íntegra en la campaña `auto-p0-cierre-2026-12-29`.
 *
 * API+web en puertos alternativos (8011/5181) sobre base PostgreSQL scratch, sin workers
 * AUTO/PAPER. Recorre rutas clave, abre las 17 secciones de Ayuda y comprueba invariantes
 * de /api/health. Limpia procesos y base.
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
const CAMPAIGN_ID = 'auto-p0-cierre-2026-12-29';
const CAMPAIGN_DIR = join(process.cwd(), 'validation_campaigns', CAMPAIGN_ID);
const OUT_DIR = join(CAMPAIGN_DIR, 'artifacts', 'smoke');
mkdirSync(OUT_DIR, { recursive: true });
mkdirSync(join(OUT_DIR, 'routes'), { recursive: true });
mkdirSync(join(OUT_DIR, 'screenshots'), { recursive: true });

const startedAtMs = Date.now();
const results = {
  campaignId: CAMPAIGN_ID,
  command: 'node validation_campaigns/auto-p0-cierre-2026-12-29/smoke-ui-evidence.mjs',
  startedAt: new Date(startedAtMs).toISOString(),
  finishedAt: null,
  durationSeconds: null,
  node: process.version,
  platform: process.platform,
  apiPort: API_PORT,
  webPort: WEB_PORT,
  envOverrides: {
    API_PYTHON_PORT: String(API_PORT),
    API_HOST: '127.0.0.1',
    WEB_PORT: String(WEB_PORT),
    WEB_HOST: '127.0.0.1',
    XTB_BRIDGE_AUTOSTART: '0',
    DIA_D_SIM_RUN_WORKER_ENABLED: 'false',
    PAPER_D_EXECUTE: '0',
    AUTO_RUNTIME_WORKER_ENABLED: 'false',
    PROVIDER_HEALTH_PROBE_ON_STARTUP: 'false',
    BOLSA_API_RELOAD: '0',
    VITE_API_URL: '',
  },
  routes: [],
  helpSections: [],
  consoleErrors: [],
  health: null,
  healthHttpStatus: null,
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
function seedActiveProfile() {
  const code = [
    'import os, psycopg',
    'url = os.environ["SCRATCH_URL"]; pid = os.environ["PROFILE_ID"]',
    'with psycopg.connect(url, autocommit=True) as conn:',
    '    row = conn.execute("SELECT id, user_id FROM investment_accounts ORDER BY created_at LIMIT 1").fetchone()',
    '    if row is None: raise RuntimeError("sin cuenta sembrada")',
    '    account_id, user_id = row',
    '    conn.execute(',
    '        "INSERT INTO investor_profiles (id, name, version, user_id, horizon, objectives, risk_tolerance, experience, suggested_policy_template_id, selected_policy_template_id, updated_by, created_at, updated_at) "',
    '        "VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s, now(), now()) ON CONFLICT (id) DO NOTHING",',
    '        (pid, "Perfil smoke", "1.0.0", user_id, "long", "[]", "moderate", "intermediate", "moderate", "moderate", "user"),',
    '    )',
    '    conn.execute("UPDATE investment_accounts SET active_profile_id = %s WHERE id = %s", (pid, account_id))',
    '    # Evita la carrera de inicialización concurrente de GET /api/sync/settings en base vacía.',
    '    conn.execute(',
    '        "INSERT INTO sync_settings (id, auto_sync_enabled, scan_interval_minutes, min_delay_seconds, post_market_only, max_retries, retry_backoff_minutes, scope, provider_check_enabled, provider_check_interval_seconds, updated_at) "',
    '        "VALUES (%s, true, 30, 3, false, 5, 45, %s, true, 60, now()) ON CONFLICT (id) DO NOTHING",',
    '        ("default", "lists"),',
    '    )',
  ].join('\n');
  const r = runPython(code, {
    SCRATCH_URL: scratchUrl,
    PROFILE_ID: `PROF-SMOKE-${runId}`,
  });
  if (r.status !== 0) throw new Error(`Perfil activo smoke falló: ${r.stderr}`);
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

function sampleBolsaV1Connections() {
  const code = [
    'import json, os, psycopg',
    'url = os.environ["ADMIN_URL"]',
    'with psycopg.connect(url, autocommit=True, connect_timeout=10) as conn:',
    '    row = conn.execute("SELECT count(*) FROM pg_stat_activity WHERE datname = %s", ("bolsa_v1",)).fetchone()',
    '    print(json.dumps({"bolsa_v1_connections": int(row[0])}))',
  ].join('\n');
  const r = runPython(code, { ADMIN_URL: adminUrl });
  return r.status === 0 ? JSON.parse(r.stdout.trim()) : { error: r.stderr || 'sample failed' };
}

async function main() {
  results.isolation = {
    scratchDatabase: scratchName,
    databaseFamily: 'bolsa_v1_smoke_*',
    bolsaV1ConnectionsAtStart: sampleBolsaV1Connections(),
    bolsaV1ConnectionsAtEnd: null,
  };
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
        // Vacío en DEV → el cliente usa el proxy `/api` de Vite hacia API_PYTHON_PORT.
        VITE_API_URL: '',
      },
      stdio: ['ignore', webLog, webLog],
      windowsHide: true,
    },
  );

  const apiBase = `http://127.0.0.1:${API_PORT}`;
  const webBase = `http://127.0.0.1:${WEB_PORT}`;
  await waitForHttp(`${apiBase}/api/health/live`, 120_000, 'API live');
  const healthRes = await waitForHttp(`${apiBase}/api/health`, 120_000, 'API health');
  results.healthHttpStatus = healthRes.status;
  results.health = await healthRes.json();
  results.apiBase = apiBase;
  results.webBase = webBase;
  // La API crea la cuenta por defecto al arrancar; el perfil activo se siembra después.
  seedActiveProfile();
  await waitForHttp(webBase, 120_000, 'web Vite');

  const { chromium } = await import(
    pathToFileURL(join(process.cwd(), 'apps', 'web', 'node_modules', '@playwright', 'test', 'index.mjs')).href
  );
  browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();
  page.on('console', (msg) => {
    if (msg.type() !== 'error') return;
    const text = msg.text();
    if (text.includes('Failed to load resource')) return; // se evalúa por failedResponses
    results.consoleErrors.push({ route: page.url(), text });
  });
  page.on('pageerror', (err) => {
    results.consoleErrors.push({ route: page.url(), text: `pageerror: ${err.message}` });
  });
  results.failedResponses = [];
  page.on('response', (res) => {
    if (res.status() >= 400) {
      results.failedResponses.push({ url: res.url(), status: res.status() });
    }
  });
  page.on('requestfailed', (req) => {
    results.failedResponses.push({ url: req.url(), error: req.failure()?.errorText });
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
    await page.waitForLoadState('networkidle', { timeout: 4_000 }).catch(() => {});
    await page
      .waitForFunction(
        () => {
          const text = document.body?.innerText ?? '';
          return text.length > 100 && !text.includes('Cargando');
        },
        { timeout: 30_000 },
      )
      .catch(() => {});
    await page.waitForTimeout(500);
    const bodyText = (await page.locator('body').innerText()).replace(/\s+/g, ' ').trim();
    const slug = route.replace(/^\//, '').replace(/\//g, '__') || 'root';
    writeFileSync(join(OUT_DIR, 'routes', `${slug}.txt`), bodyText, 'utf8');
    await page
      .screenshot({ path: join(OUT_DIR, 'screenshots', `${slug}.png`) })
      .catch(() => {});
    results.routes.push({
      route,
      finalUrl: page.url(),
      status: response?.status() ?? null,
      title: await page.title(),
      bodyLength: bodyText.length,
      snippet: bodyText.slice(0, 160),
      bodyTextFile: `routes/${slug}.txt`,
      screenshot: `screenshots/${slug}.png`,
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
  await page.waitForLoadState('networkidle', { timeout: 4_000 }).catch(() => {});
  await page.getByRole('button', { name: 'Ayuda' }).click();
  await page.getByRole('menu').waitFor({ state: 'visible', timeout: 10_000 });
  const menuItems = await page.getByRole('menuitem').allInnerTexts();
  results.helpMenuItems = menuItems;
  await page.getByRole('menuitem', { name: labels[0], exact: true }).click();
  const helpDialog = page.getByRole('dialog').first();
  await helpDialog.waitFor({ state: 'visible', timeout: 10_000 });

  for (const label of labels) {
    await helpDialog.getByRole('button', { name: label, exact: true }).click();
    await page.waitForTimeout(150);
    const heading = await helpDialog.locator('h2').first().innerText();
    const dialogText = (await helpDialog.innerText()).replace(/\s+/g, ' ').trim();
    results.helpSections.push({
      label,
      heading,
      matches: heading === label,
      textLength: dialogText.length,
      textSnippet: dialogText.slice(0, 200),
    });
  }
  const closeButtons = helpDialog.getByRole('button', { name: 'Cerrar' });
  await closeButtons.last().click();

  const invariants = {
    databaseOk: results.health?.database?.status === 'ok',
    autoWorkerDisabled: results.health?.auto_runtime?.worker_enabled === false,
    simWorkerFlagFalse: results.health?.components?.dia_d_sim_worker?.details?.workerEnabled === false,
    activationAllowedFalse: results.health?.components?.dia_d_sim_worker?.details?.activationAllowed === false,
  };
  results.invariants = invariants;

  // 401 de /api/lifecycle/integrity sin sesión JWT es comportamiento documentado
  // (`lifecycle-panel-query.ts`); cualquier otro 4xx/5xx es un fallo real.
  results.unexpectedFailedResponses = results.failedResponses.filter(
    (r) =>
      !(
        typeof r.url === 'string' &&
        r.url.includes('/api/lifecycle/integrity') &&
        r.status === 401
      ),
  );
  const allRoutesRendered = results.routes.every((r) => r.bodyLength > 100 && r.status === 200);
  const allHelp = results.helpSections.length === 17 && results.helpSections.every((s) => s.matches);
  results.ok =
    allRoutesRendered &&
    allHelp &&
    results.consoleErrors.length === 0 &&
    results.unexpectedFailedResponses.length === 0 &&
    Object.values(invariants).every(Boolean);

  results.isolation.bolsaV1ConnectionsAtEnd = sampleBolsaV1Connections();
  results.finishedAt = new Date().toISOString();
  results.durationSeconds = Math.round((Date.now() - startedAtMs) / 100) / 10;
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
  results.finishedAt = new Date().toISOString();
  results.durationSeconds = Math.round((Date.now() - startedAtMs) / 100) / 10;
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
