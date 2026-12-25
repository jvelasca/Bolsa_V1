import { join } from 'node:path';
import { spawn, spawnSync } from 'node:child_process';
import { existsSync, readdirSync, readFileSync, statSync, unlinkSync } from 'node:fs';
import os from 'node:os';
import { ensureLogDirs, logError, logInfo, pruneStampedLogs, ROOT, writeAgentLog } from './lib/logger.mjs';
import { ensurePortFree, freePort } from './lib/ports.mjs';
import { spawnPnpm } from './lib/pnpm.mjs';
import { resolvePython } from './lib/python.mjs';
import { waitForApi } from './lib/wait-api.mjs';
import { StartupTimeline, readLatestStartupReport } from './lib/startup-timeline.mjs';
import { loadEnvFile } from './lib/load-env.mjs';
import { apiExitFacts, apiExitReason, describeApiExit, lastLines } from './lib/api-exit.mjs';
import { waitForProcessHeartbeats, workersAlive } from './lib/process-heartbeat.mjs';

// Cargar `.env` raíz para toda la cadena (API Python, Vite, XTB…). Las
// variables ya exportadas en el entorno del shell tienen prioridad.
loadEnvFile();

function newestMtimeMs(dir) {
  let newest = 0;
  if (!existsSync(dir)) return newest;
  const stack = [dir];
  while (stack.length > 0) {
    const current = stack.pop();
    for (const entry of readdirSync(current, { withFileTypes: true })) {
      const full = join(current, entry.name);
      if (entry.isDirectory()) {
        stack.push(full);
        continue;
      }
      const mtime = statSync(full).mtimeMs;
      if (mtime > newest) newest = mtime;
    }
  }
  return newest;
}

/** Skip tsc when dist is newer than src (typical warm `pnpm dev`). */
function sharedPackageNeedsBuild() {
  const pkg = join(ROOT, 'packages', 'shared');
  const distEntry = join(pkg, 'dist', 'index.js');
  if (!existsSync(distEntry)) return true;
  return newestMtimeMs(join(pkg, 'src')) > newestMtimeMs(join(pkg, 'dist'));
}

const API_PORT = Number(process.env.API_PYTHON_PORT ?? 8000);
const WEB_PORT = Number(process.env.WEB_PORT ?? 5173);
const XTB_BRIDGE_PORT = Number(process.env.XTB_BRIDGE_PORT ?? 3002);
const XTB_BRIDGE_AUTOSTART = process.env.XTB_BRIDGE_AUTOSTART !== '0';
const SCAN_QUEUE_BACKEND = (process.env.SCAN_QUEUE_BACKEND ?? 'postgres').toLowerCase();

ensureLogDirs();
writeAgentLog('dev', {
  status: 'starting',
  pid: process.pid,
  stop_protocol: 1,
});

// F-SEG-2: rotación por retención — conservar solo las sesiones `dev` más
// recientes. Sin esta poda `logs/dev/dev-*.log` acumula ~155,8 MB (uno por cada
// `pnpm dev`). `DEV_LOG_KEEP` permite ajustar el número de sesiones a conservar.
pruneStampedLogs('dev', 'dev-', Number(process.env.DEV_LOG_KEEP ?? 10));

const timeline = new StartupTimeline();
timeline.mark('init');

function runDbPrepare() {
  timeline.mark('db_check_start');
  logInfo('dev', 'Comprobando PostgreSQL...');
  let result = spawnSync(process.execPath, [join(ROOT, 'scripts', 'db-ensure.mjs'), '--ping'], {
    cwd: ROOT,
    stdio: 'inherit',
  });

  if (result.status !== 0) {
    logInfo('dev', 'PostgreSQL no responde — setup completo (Docker puede tardar 1-2 min)...');
    result = spawnSync(process.execPath, [join(ROOT, 'scripts', 'db-ensure.mjs')], {
      cwd: ROOT,
      stdio: 'inherit',
    });
    if (result.status !== 0) {
      logError('dev', 'No se pudo preparar la base de datos');
      timeline.finish('failed', { phase: 'db_full_setup' });
      process.exit(result.status ?? 1);
    }
    timeline.mark('db_ready', { mode: 'full_setup' });
    return;
  }

  result = spawnSync(
    process.execPath,
    [join(ROOT, 'scripts', 'db-ensure.mjs'), '--ping', '--migrate'],
    { cwd: ROOT, stdio: 'inherit' },
  );
  if (result.status !== 0) {
    logError('dev', 'Fallo aplicando migraciones');
    timeline.finish('failed', { phase: 'db_migrate' });
    process.exit(result.status ?? 1);
  }
  timeline.mark('db_ready', { mode: 'ping_migrate' });
}

runDbPrepare();

for (const [label, port] of [
  ['Web', WEB_PORT],
  ['API', API_PORT],
  ['XTB mock', XTB_BRIDGE_PORT],
]) {
  if (freePort(port)) {
    logInfo('dev', `Puerto ${port} (${label}) liberado — proceso anterior cerrado`);
  }
}

timeline.mark('ports_freed');

// Liberar YA los puertos clave (API/Web/XTB) antes de iniciar, con reintentos.
if (!ensureStackPortsFree()) {
  timeline.finish('failed', { phase: 'ports' });
  process.exit(1);
}

/**
 * Libera de forma robusta los puertos del stack justo ANTES de usarlos.
 * Con `strictPort:true`, un Vite huérfano de un arranque previo que aún no
 * había bindeado 5173 al inicio podía dejar el puerto ocupado y provocar un
 * aborto en seco (ERR_PNPM_RECURSIVE_RUN_FIRST_FAIL) en cada arranque.
 * @returns {boolean} true si todos los puertos quedaron libres
 */
function ensureStackPortsFree() {
  let ok = true;
  for (const [label, port] of [
    ['API', API_PORT],
    ['Web', WEB_PORT],
    ['XTB mock', XTB_BRIDGE_PORT],
  ]) {
    if (!ensurePortFree(port, { label: 'dev', attempts: 4 })) {
      logError('dev', `Puerto ${port} (${label}) sigue ocupado. Ejecuta: node scripts/dev-doctor.mjs --fix-ports`);
      ok = false;
    }
  }
  return ok;
}

const stamp = new Date().toISOString().replace(/[:.]/g, '-');
const logFile = join(ROOT, 'logs', 'dev', `dev-${stamp}.log`);

function lanWebUrls(port) {
  const urls = [];
  for (const ifaces of Object.values(os.networkInterfaces())) {
    for (const iface of ifaces ?? []) {
      if (iface.family === 'IPv4' && !iface.internal) {
        urls.push(`http://${iface.address}:${port}`);
      }
    }
  }
  return urls;
}

const networkUrls = lanWebUrls(WEB_PORT);
// Con el default loopback (auditoría 2026-11-08) las URLs LAN no son alcanzables: no se
// anuncian para no prometer acceso que el bind no da. `pnpm dev:lan` sí las publica.
const webHost = (process.env.WEB_HOST ?? '').trim() || '127.0.0.1';
const lanExposed = !['127.0.0.1', 'localhost', '::1'].includes(webHost);

logInfo('dev', `Iniciando stack — API :${API_PORT} + Web :${WEB_PORT} (bind ${webHost})`);
logInfo('dev', `Local: http://localhost:${WEB_PORT}`);
if (lanExposed && networkUrls.length > 0) {
  logInfo('dev', `LAN: ${networkUrls.join(', ')}`);
}
writeAgentLog('dev', {
  status: 'starting',
  stack: 'python+web',
  webPort: WEB_PORT,
  apiPort: API_PORT,
  logFile: `logs/dev/dev-${stamp}.log`,
});

timeline.mark('shared_build_start');
if (sharedPackageNeedsBuild()) {
  logInfo('dev', 'Compilando @bolsa/shared...');
  const sharedBuild = spawnSync('npm', ['run', 'build'], {
    cwd: join(ROOT, 'packages', 'shared'),
    stdio: 'inherit',
    shell: true,
  });
  if (sharedBuild.status !== 0) {
    logError('dev', 'Fallo compilacion @bolsa/shared');
    timeline.finish('failed', { phase: 'shared_build' });
    process.exit(sharedBuild.status ?? 1);
  }
  timeline.mark('shared_build_done', { rebuilt: true });
} else {
  logInfo('dev', '@bolsa/shared al día — skip build');
  timeline.mark('shared_build_done', { rebuilt: false });
}

const apiDir = join(ROOT, 'apps', 'api-python');
const python = resolvePython({ log: (msg) => logInfo('dev', msg) });
logInfo('dev', `Python: ${python}`);

const children = [];
let shuttingDown = false;

function tee(stream, label, logFn) {
  stream.on('data', (chunk) => {
    process[label === 'stdout' ? 'stdout' : 'stderr'].write(chunk);
    logFn(`[${label}] ${chunk.toString()}`);
  });
}

/**
 * Termina un proceso bajando TODO su árbol de procesos.
 * - Windows: `taskkill /PID <pid> /T /F` (mata hijos). `kill('SIGTERM')` no
 *   propaga a descendientes cuando se usa `shell:true` (pnpm.cmd).
 * - Unix: SIGTERM, espera breve y SIGKILL si sigue vivo.
 * - Windows: taskkill /T /F (cierre forzado del árbol).
 */
function terminateProcessTree(child) {
  if (!child || child.exitCode !== null) return;
  const pid = child.pid;
  if (!pid) return;
  try {
    if (process.platform === 'win32') {
      spawnSync('taskkill', ['/PID', String(pid), '/T', '/F'], { stdio: 'ignore' });
      return;
    }
    try {
      child.kill('SIGTERM');
    } catch {
      // ignore
    }
    const deadline = Date.now() + 4000;
    while (Date.now() < deadline && child.exitCode === null) {
      Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 100);
    }
    if (child.exitCode === null) {
      try {
        child.kill('SIGKILL');
      } catch {
        // ignore
      }
    }
  } catch {
    try {
      child.kill('SIGKILL');
    } catch {
      // ignore
    }
  }
}

const { appendFileSync } = await import('node:fs');
const log = (line) => appendFileSync(logFile, line);

const xtbChildEarly = XTB_BRIDGE_AUTOSTART
  ? spawn(process.execPath, [join(ROOT, 'scripts', 'xtb-bridge-mock.mjs')], {
      cwd: ROOT,
      stdio: ['inherit', 'pipe', 'pipe'],
      env: { ...process.env, XTB_BRIDGE_PORT: String(XTB_BRIDGE_PORT) },
      shell: false,
    })
  : null;
if (xtbChildEarly) {
  children.push(xtbChildEarly);
  logInfo('dev', `Bridge XTB mock -> http://localhost:${XTB_BRIDGE_PORT}`);
  tee(xtbChildEarly.stdout, 'stdout', log);
  tee(xtbChildEarly.stderr, 'stderr', log);
}

// La API arranca primero y se espera a su health; Vite NO se levanta hasta que
// la API responde. Así evitamos la cascada de ECONNREFUSED (/sync) que antes
// tumbaba el stack en cada arranque.
logInfo('dev', 'Arrancando API Python...');
timeline.mark('api_spawn');
const apiSpawnedAt = Date.now();
// Una salida de la API sólo es fatal cuando ya estaba lista; antes de eso manda
// la ruta de fallo de arranque (`apiReady.ok === false`) que ya cierra el stack.
let apiSupervised = false;
const apiChild = spawn(python, [join(apiDir, 'run_dev.py')], {
  cwd: apiDir,
  stdio: ['inherit', 'pipe', 'pipe'],
  env: {
    ...process.env,
    PYTHONPATH: join(apiDir, 'src'),
    API_PYTHON_PORT: String(API_PORT),
    // El API de DESARROLLO no se expone a la LAN: la web habla con él por el proxy de
    // Vite. `settings.api_host` nace en 0.0.0.0 (necesario en contenedor); aquí se fija
    // loopback salvo que el operador lo pida explícitamente con API_HOST.
    API_HOST: (process.env.API_HOST ?? '').trim() || '127.0.0.1',
  },
  shell: false,
});
children.push(apiChild);
tee(apiChild.stdout, 'stdout', log);
tee(apiChild.stderr, 'stderr', log);

// La causa real de una caída suele ser la última línea de uvicorn: se guarda
// aparte (sin sustituir `tee`) para adjuntarla al motivo `api-exit:*`.
let apiTail = '';
const rememberApiTail = (chunk) => {
  apiTail = (apiTail + chunk.toString()).slice(-4000);
};
apiChild.stdout.on('data', rememberApiTail);
apiChild.stderr.on('data', rememberApiTail);

// Un fallo de spawn (python ausente, EACCES) emitía 'error' sin listener y
// tumbaba al padre sin dejar rastro. Se declara antes de esperar al health.
apiChild.on('error', (error) => {
  shutdown(1, 'api-exit:spawn-error', {
    ...apiExitFacts({ pid: apiChild.pid, uptimeMs: Date.now() - apiSpawnedAt }),
    spawnError: error?.code ?? String(error?.message ?? error),
  });
});

const apiReady = await waitForApi({
  port: API_PORT,
  maxWaitMs: 120_000,
  log: (msg) => logInfo('dev', msg),
});

if (!apiReady.ok) {
  logError('dev', 'La API no arrancó a tiempo. Revisa logs arriba.');
  for (const child of children) terminateProcessTree(child);
  timeline.finish('failed', { phase: 'api_health', waitMs: apiReady.elapsedMs });
  process.exit(1);
}
timeline.mark('api_ready', { waitMs: apiReady.elapsedMs });
apiSupervised = true;

let webReadyMarked = false;

logInfo('dev', 'API lista — arrancando Web (Vite)...');
timeline.mark('web_spawn');
// Un Vite huérfano de un arranque previo puede bindear 5173 con retardo:
// re-liberar justo aquí para que `strictPort` no provoque un aborto en seco.
if (!ensurePortFree(WEB_PORT)) {
  logInfo('dev', `Re-chequeo puerto ${WEB_PORT} (Web) liberado`);
}
function startWebChild() {
  // Cada hijo debe volver a alcanzar el estado "ready" por sí mismo; no hereda
  // el de un arranque previo. Si uno muere antes de listo se trata como boot
  // fallido (ver guardia anti-bucle en el handler de exit).
  webReadyMarked = false;
  const child = spawnPnpm(['--filter', '@bolsa/web', 'dev'], {
    stdio: ['inherit', 'pipe', 'pipe'],
    env: { ...process.env, BOLSA_LOG_DIR: join(ROOT, 'logs'), WEB_PORT: String(WEB_PORT) },
  });
  child.stdout.on('data', (chunk) => {
    process.stdout.write(chunk);
    const text = chunk.toString();
    if (!webReadyMarked && (text.includes('ready in') || text.includes(`localhost:${WEB_PORT}`))) {
      webReadyMarked = true;
      // Al alcanzar ready de verdad, reseteamos el contador anti-bucle: un arranque
      // que aguanta listo "perdona" las caídas anteriores.
      consecutiveQuickRestarts = 0;
      logInfo('dev', `Web lista -> http://localhost:${WEB_PORT}`);
      timeline.mark('web_ready');
      tryMarkStackReady();
    }
    log(`[stdout] ${text}`);
  });
  child.stderr.on('data', (chunk) => {
    process.stderr.write(chunk);
    log(`[stderr] ${chunk.toString()}`);
  });
  child.on('exit', (code) => {
    // Si Vite muere sin haber estado listo, seguro que algo falló en el boot.
    if (!webReadyMarked) {
      shutdown(code ?? 1);
      return;
    }
    // Ya estaba listo: exit de Vite en dev = intencional (Ctrl+C) o crash silencioso.
    // No derribamos el stack; la API sigue viva y se reinicia Vite para no perder sesión.
    if (shuttingDown) return;
    if (restartWebTimer) return;
    // Guardia anti-bucle: si Vite crashea en ráfaga (muere poco después de estar
    // listo), no lo reiniciemos indefinidamente (eso regenera los GETs de la SPA y
    // parece un loop). Tras MAX_WEB_QUICK_RESTARTS reinicios consecutivos rápidos
    // derribamos el stack con un error claro en vez de girar en vacío.
    consecutiveQuickRestarts += 1;
    if (consecutiveQuickRestarts > MAX_WEB_QUICK_RESTARTS) {
      logError(
        'dev',
        `Vite crasheó ${consecutiveQuickRestarts - 1} veces seguidas tras estar listo — abortando `
          + 'para no quedar en bucle de reinicio. Revisa logs; si persiste, ejecuta node scripts/dev-doctor.mjs --fix-ports.',
      );
      shutdown(code ?? 1);
      return;
    }
    logInfo(
      'dev',
      `Web (Vite) salió (exit=${code}) — se mantiene la API y se reinicia Vite… ` +
        `(intento ${consecutiveQuickRestarts}/${MAX_WEB_QUICK_RESTARTS})`,
    );
    ensurePortFree(WEB_PORT);
    restartWebTimer = setTimeout(() => {
      restartWebTimer = null;
      if (shuttingDown) return;
      webChild = startWebChild();
      children.push(webChild);
    }, 1000);
  });
  return child;
}

let webChild;
let restartWebTimer = null;
// Nº de reinicios consecutivos en los que Vite, tras estar listo, vuelve a morir
// antes de aguantar un periodo estable. Se resetea al alcanzar "ready" de verdad.
let consecutiveQuickRestarts = 0;
const MAX_WEB_QUICK_RESTARTS = 3;
webChild = startWebChild();
children.push(webChild);

const schedulerChild = spawn(
  python,
  ['-m', 'bolsa_api.workers.scheduler_worker'],
  {
    cwd: apiDir,
    stdio: ['inherit', 'pipe', 'pipe'],
    env: { ...process.env, PYTHONPATH: join(apiDir, 'src') },
    shell: false,
  },
);
children.push(schedulerChild);
logInfo('dev', 'Scheduler worker (crons only; R12-SCHED) en proceso dedicado (D3)');
tee(schedulerChild.stdout, 'stdout', log);
tee(schedulerChild.stderr, 'stderr', log);

// R12-SCHED / R-8C.2: una autoridad de colas por proceso.
// arq → arq_worker; postgres/redis/etc → queue_poll_worker (scan + optimize).
const arqChild =
  SCAN_QUEUE_BACKEND === 'arq'
    ? spawn(python, ['-m', 'bolsa_api.workers.arq_worker'], {
        cwd: apiDir,
        stdio: ['inherit', 'pipe', 'pipe'],
        env: { ...process.env, PYTHONPATH: join(apiDir, 'src') },
        shell: false,
      })
    : null;
if (arqChild) {
  children.push(arqChild);
  logInfo('dev', 'Worker Arq (SCAN_QUEUE_BACKEND=arq)');
  tee(arqChild.stdout, 'stdout', log);
  tee(arqChild.stderr, 'stderr', log);
}

const queuePollChild =
  SCAN_QUEUE_BACKEND !== 'arq'
    ? spawn(python, ['-m', 'bolsa_api.workers.queue_poll_worker'], {
        cwd: apiDir,
        stdio: ['inherit', 'pipe', 'pipe'],
        env: { ...process.env, PYTHONPATH: join(apiDir, 'src') },
        shell: false,
      })
    : null;
if (queuePollChild) {
  children.push(queuePollChild);
  logInfo(
    'dev',
    `Queue poll worker (scan/optimize; SCAN_QUEUE_BACKEND=${SCAN_QUEUE_BACKEND})`,
  );
  tee(queuePollChild.stdout, 'stdout', log);
  tee(queuePollChild.stderr, 'stderr', log);
}

let stackReadyMarked = false;
const queueChild = arqChild ?? queuePollChild;

function tryMarkStackReady() {
  if (stackReadyMarked || !webReadyMarked) return;
  const workers = workersAlive();
  if (!workers.ok) return;
  stackReadyMarked = true;
  timeline.finish('ready');
  writeAgentLog('startup', readLatestStartupReport() ?? { status: 'ready' });
  writeAgentLog('dev', {
    status: 'ready',
    pid: process.pid,
    stop_protocol: 1,
    webPort: WEB_PORT,
    apiPort: API_PORT,
    schedulerAlive: workers.schedulerAlive,
    queueAlive: workers.queueAlive,
  });
}

const workersReady = await waitForProcessHeartbeats({
  maxWaitMs: 60_000,
  log: (msg) => logInfo('dev', msg),
});
if (!workersReady.ok) {
  logError(
    'dev',
    `Los workers no declararon latido a tiempo (scheduler=${workersReady.schedulerAlive} cola=${workersReady.queueAlive}).`,
  );
  timeline.finish('failed', { phase: 'workers_heartbeat' });
  for (const child of children) terminateProcessTree(child);
  process.exit(1);
}
tryMarkStackReady();

const workersWatch = setInterval(() => {
  if (shuttingDown) return;
  if (!stackReadyMarked) {
    tryMarkStackReady();
    return;
  }
  const workers = workersAlive();
  if (!workers.ok) {
    shutdown(1, 'workers-heartbeat-stale', {
      message: `Latido de workers perdido (scheduler=${workers.schedulerAlive} cola=${workers.queueAlive}).`,
    });
  }
}, 5000);
workersWatch.unref?.();

function shutdown(code = 0, reason = null, meta = {}) {
  if (shuttingDown) return;
  shuttingDown = true;
  const { message, ...facts } = meta;
  const line = message ?? `Deteniendo stack (exit=${code}${reason ? `; motivo=${reason}` : ''})…`;
  const payload = { exitCode: code, ...(reason ? { reason } : {}), ...facts };
  // Una caída de la API es un error; el cierre pedido (Ctrl+C / consola) no.
  if (reason?.startsWith('api-exit:')) logError('dev', line, payload);
  else logInfo('dev', line, payload);
  clearInterval(workersWatch);
  for (const child of children) terminateProcessTree(child);
  writeAgentLog('dev', { status: 'stopped', ...payload });
  process.exit(code);
}

schedulerChild.on('close', (code, signal) => {
  if (shuttingDown) return;
  shutdown(code ?? 1, 'scheduler-exit', {
    message: `El scheduler_worker salió (code=${code} signal=${signal}).`,
  });
});
if (queueChild) {
  queueChild.on('close', (code, signal) => {
    if (shuttingDown) return;
    shutdown(code ?? 1, 'queue-exit', {
      message: `El worker de cola salió (code=${code} signal=${signal}).`,
    });
  });
}

// `close` (y no `exit`) para que el último stderr de uvicorn llegue a consola y
// a `logs/dev/dev-*.log` ANTES de matar el árbol: `shutdown()` sale con
// `process.exit` y truncaría el diagnóstico justo en la causa del fallo.
apiChild.on('close', (code, signal) => {
  if (!apiSupervised || shuttingDown) return;
  const facts = apiExitFacts({
    code,
    signal,
    pid: apiChild.pid,
    uptimeMs: Date.now() - apiSpawnedAt,
    role: 'api',
    lastLines: lastLines(apiTail),
  });
  const reason = apiExitReason({ code, signal });
  // `code === 0` y la muerte por señal también salen del handler: el stack no
  // puede quedarse vivo con la API muerta, y el motivo debe ser inequívoco.
  shutdown(code ?? 1, reason, { ...facts, message: describeApiExit({ reason, facts }) });
});
// El manejo de exit/reinicio de Vite vive dentro de `startWebChild()` (evita duplicar
// lógica sobre un `webChild` que puede reasignarse en cada reinicio).

const STOP_REQUEST_FILE = join(ROOT, 'logs', 'agent', 'launcher-stop.request');
const OWNED_FILE = join(ROOT, 'logs', 'agent', 'launcher-owned.json');

function normalizeRootText(value) {
  return String(value || '')
    .replace(/\\/g, '/')
    .replace(/\/+$/, '')
    .toLowerCase();
}

function readJsonFile(path) {
  try {
    return JSON.parse(readFileSync(path, 'utf8'));
  } catch {
    return null;
  }
}

function expectedStopSessionId() {
  const fromEnv = String(process.env.BOLSA_LAUNCHER_SESSION_ID || '').trim();
  if (fromEnv) return fromEnv;
  const owned = readJsonFile(OWNED_FILE);
  if (owned && Number(owned.pid) === process.pid) {
    return String(owned.session_id || '').trim();
  }
  return '';
}

function stopRequestMatchesThisSession(data) {
  if (!data || typeof data !== 'object') return false;
  if (Number(data.pid) !== process.pid) return false;
  if (normalizeRootText(data.repo_root) !== normalizeRootText(ROOT)) return false;
  const expectedSession = expectedStopSessionId();
  const requestedSession = String(data.session_id || '').trim();
  if (!expectedSession || !requestedSession || requestedSession !== expectedSession) {
    return false;
  }
  return true;
}

const stopWatch = setInterval(() => {
  if (!existsSync(STOP_REQUEST_FILE)) return;
  const data = readJsonFile(STOP_REQUEST_FILE);
  if (!stopRequestMatchesThisSession(data)) return;
  try {
    unlinkSync(STOP_REQUEST_FILE);
  } catch {
    // El lanzador también limpia el fichero al terminar.
  }
  shutdown(0, 'launcher-stop');
}, 400);
stopWatch.unref?.();

process.on('SIGINT', () => shutdown(0));
process.on('SIGTERM', () => shutdown(0));
// Windows sólo entrega SIGHUP al cerrar la consola y SIGBREAK en una interrupción; el
// cierre de la ventana entrega CTRL_CLOSE_EVENT -> SIGHUP con unos segundos de margen.
// Se registra el motivo ANTES de salir para que una caída deje de ser invisible: sin
// listener, Node termina por acción por defecto y el log se corta sin `stopped`.
// `taskkill /F` no se puede capturar: ese caso se declara, no se disfraza de cierre limpio.
process.on('SIGHUP', () => shutdown(0, 'console-close:SIGHUP'));
process.on('SIGBREAK', () => shutdown(0, 'console-close:SIGBREAK'));
// Guardia frente a huérfanos si el padre muere por crash/kill abrupto.
process.on('exit', () => {
  for (const child of children) terminateProcessTree(child);
});
