#!/usr/bin/env node
/**
 * Runner de la ventana PAPER forward (>=4 dias) sobre el arbol congelado
 * `v2.88.29-beta`. Encadena, por dia, el pipeline del runbook §3.1:
 *
 *   preflight (v2_76 --preflight-only)
 *     -> forward (v2_76)
 *       -> journal (v2_77)
 *         -> ventana (v2_80)
 *           -> auditoria (v2_83)
 *
 * Ops-only: NO toca motor, gobernador, `TOP_N`, umbrales, allocation, pesos A/B
 * ni migraciones. Un dia con veto de regimen (`BEAR_TREND`, LONG vetadas) se
 * DECLARA como `NO_MEDIDO_REGIMEN` (no es un fallo y no se fuerza el regimen).
 *
 * Uso (desde la raiz del repo):
 *   node scripts/window-forward-runner.mjs preflight
 *   node scripts/window-forward-runner.mjs run-day [--force] [--skip-api-check]
 *   node scripts/window-forward-runner.mjs status
 *   node scripts/window-forward-runner.mjs sync-bars
 *   node scripts/window-forward-runner.mjs task:install [--at 18:30] [--bars-at 17:40]
 *   node scripts/window-forward-runner.mjs task:remove
 *   node scripts/window-forward-runner.mjs --dry-run run-day
 *
 * Docs: docs/engineering/runbook-ventana-forward-v2.78-2026-09-27.md
 *       docs/engineering/arranque-ventana-paper-operativa-2026-09-27.md
 */
import { spawn, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import {
  appendFileSync,
  copyFileSync,
  existsSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { hostname } from "node:os";
import { dirname, join } from "node:path";
import { loadEnvFile } from "./lib/load-env.mjs";
import {
  DEFAULT_MIN_COVERAGE as DEFAULT_BARS_MIN_COVERAGE,
  DEFAULT_POLL_SECONDS as DEFAULT_BARS_POLL_SECONDS,
  DEFAULT_WAIT_SECONDS as DEFAULT_BARS_WAIT_SECONDS,
  ESTUDIO_LIST_ID,
  coverageDecision,
  readCoverageFromDb,
} from "./lib/daily-bars-coverage.mjs";
import { ROOT, logError, logInfo, logWarn } from "./lib/logger.mjs";
import {
  AUDIT_JSON,
  FORWARD_GLOB,
  LEDGER_PATH,
  RUNS_DIR,
  WINDOW_HTML,
  WINDOW_JSON,
  WINDOW_MIN_CYCLES,
  WINDOW_MIN_DAYS,
  WINDOW_MIN_EPISODES,
  classifyExit,
  classifyPreflight,
  cmdWrapperContent,
  dayIso,
  dayStamp,
  forwardPath,
  freezeCheck,
  isMarketDay,
  isPreflightPayload,
  isTerminalStatus,
  lockDecision,
  NON_MARKET_DAY_STATUS,
  parseGate,
  parseJsonLoose,
  parsePreflight,
  parseRevParse,
  resolveDayStatus,
  runDir,
  runLockDir,
  shouldRetrySync,
  START_WHEN_AVAILABLE_MARKER,
  summarizeLedger,
  SYNC_BARS_MAX_ATTEMPTS,
  SYNC_BARS_RETRY_DELAY_MS,
  taskXml,
  unlockDecision,
  verifyWindowProvenance,
  windowConfig,
} from "./lib/window-forward.mjs";

const SCRIPT_FORWARD =
  "apps/api-python/scripts/v2_76_forward_market_material.py";
const SCRIPT_JOURNAL = "apps/api-python/scripts/v2_77_market_operability.py";
const SCRIPT_WINDOW = "apps/api-python/scripts/v2_80_market_window.py";
const SCRIPT_AUDIT = "apps/api-python/scripts/v2_83_window_audit.py";
const SCRIPT_EVIDENCE =
  "apps/api-python/scripts/v2_100_operational_certification_evidence.py";

const TASK_NAME = "BolsaV1_WindowForward";
//: V2.88.158 — la ventana se movio de 18:00 a 18:30. Motivo medido (2026-10-21): con
//: `AUTO_ENGINE_SIM_REAL_PRICE=1` el productor exige la barra del dia B en `ohlcv_bars`;
//: el cierre es a las 17:35 y el worker de auto-sync del API (scan cada 30 min, 1
//: instrumento por tick ~18 s) tarda ~24 min en drenar 80 simbolos. A las 18:00 la
//: cobertura era 1/80 ⇒ `OhlcvPriceSource.execution()` None ⇒ todo HOLD ⇒ 0 fills.
const DEFAULT_TASK_TIME = "18:30";
//: V2.88.158 — tarea de INGESTA previa: encola los instrumentos con diarias desfasadas
//: (`POST /api/sync/queue/enqueue-stale`) y deja que el worker del API los drene antes
//: del run-day. Sin esta pieza la cadencia dependia de que el escaneo de 30 min del API
//: cayera justo entre el cierre y el run.
const BARS_TASK_NAME = "BolsaV1_BarsSync";
const DEFAULT_BARS_TIME = "17:40";
//: v2.88.142 — vigía diario: tarea INDEPENDIENTE del stack dev, después del run-day.
const WATCH_TASK_NAME = "BolsaV1_WindowWatch";
const DEFAULT_WATCH_TIME = "20:20";
const WATCH_MODULE = "bolsa_api.background.window_day_watch_worker";
/** Exit code del CLI del vigía cuando hay día perdido/HARD_ERROR (queda en `LastTaskResult`). */
const WATCH_ALERT_EXIT = 3;
//: 2026-11-09 — supervisor del stack: comprueba `/api/health/ready`. Desde 2026-12-22
//: NO arranca `pnpm dev`: el unico mando operativo es el lanzador Qt. Dos disparos:
//: antes de la ingesta (17:33) y antes del run-day (18:25).
const STACK_TASK_NAME = "BolsaV1_StackReady";
const STACK_BARS_TASK_NAME = "BolsaV1_StackReadyBars";
const STACK_LATE_TASK_NAME = "BolsaV1_StackReadyLate";
const DEFAULT_STACK_TIME = "17:33";
const DEFAULT_STACK_LATE_TIME = "18:25";
const SCOPE = "window";

// ---------------------------------------------------------------------------
// CLI
// ---------------------------------------------------------------------------

function parseArgs(argv) {
  const flags = {
    force: false,
    dryRun: false,
    skipApiCheck: false,
    unsafeOverride: false,
    json: false,
    noPersist: false,
    noWatch: false,
    noBars: false,
    noStack: false,
    at: null,
    watchAt: null,
    barsAt: null,
    stackAt: null,
    stackLateAt: null,
    lookbackDays: null,
    help: false,
  };
  const positionals = [];
  const unknown = [];
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === "--force") flags.force = true;
    else if (arg === "--dry-run") flags.dryRun = true;
    else if (arg === "--skip-api-check") flags.skipApiCheck = true;
    else if (arg === "--unsafe-override-window-config")
      flags.unsafeOverride = true;
    else if (arg === "--json") flags.json = true;
    else if (arg === "--no-persist") flags.noPersist = true;
    else if (arg === "--no-watch") flags.noWatch = true;
    else if (arg === "--no-bars") flags.noBars = true;
    else if (arg === "--no-stack") flags.noStack = true;
    else if (arg === "--help" || arg === "-h") flags.help = true;
    else if (arg === "--at") {
      flags.at = argv[i + 1] ?? null;
      i += 1;
    } else if (arg.startsWith("--at=")) flags.at = arg.slice("--at=".length);
    else if (arg === "--bars-at") {
      flags.barsAt = argv[i + 1] ?? null;
      i += 1;
    } else if (arg.startsWith("--bars-at="))
      flags.barsAt = arg.slice("--bars-at=".length);
    else if (arg === "--watch-at") {
      flags.watchAt = argv[i + 1] ?? null;
      i += 1;
    }     else if (arg.startsWith("--watch-at="))
      flags.watchAt = arg.slice("--watch-at=".length);
    else if (arg === "--stack-at") {
      flags.stackAt = argv[i + 1] ?? null;
      i += 1;
    } else if (arg.startsWith("--stack-at="))
      flags.stackAt = arg.slice("--stack-at=".length);
    else if (arg === "--stack-late-at") {
      flags.stackLateAt = argv[i + 1] ?? null;
      i += 1;
    } else if (arg.startsWith("--stack-late-at="))
      flags.stackLateAt = arg.slice("--stack-late-at=".length);
    else if (arg === "--lookback-days") {
      flags.lookbackDays = argv[i + 1] ?? null;
      i += 1;
    } else if (arg.startsWith("--lookback-days="))
      flags.lookbackDays = arg.slice("--lookback-days=".length);
    else if (arg.startsWith("--")) unknown.push(arg);
    else positionals.push(arg);
  }
  return { command: positionals[0] ?? "help", positionals, flags, unknown };
}

function printHelp() {
  console.log(`Runner de la ventana PAPER forward (v2.88.30-beta)

Comandos:
  preflight                 Solo v2_76 --preflight-only (read-only). Declara el regimen de hoy.
  run-day [--force]         Dia completo: preflight -> forward -> v2_77 -> v2_80 -> v2_83.
  status                    Dias del ledger + gate LIGADO al run (>=4 dias, >=2 episodios, >=32 ciclos).
  evidence                  Bundle diario P1-P4 (read-only): certificador v2_98 + cadena ESTUDIO v2_99
                            + enlace DIA-D + aislamiento. Escribe operability_runs/daily-evidence/<DIA>/.
  unlock [--force]          Reclama el lock diario de hoy SOLO si esta huerfano (misma logica de
                            ownership que run-day). Nunca borra un PID vivo de este host: si hay un
                            run en curso, deniega (exit 1). --force solo fuerza un lock ajeno con TTL
                            fresco o un lock ilegible; para un PID vivo, mata el proceso.
  sync-bars                 Encola en el API los instrumentos con diarias desfasadas
                            (POST /api/sync/queue/enqueue-stale) y deja que el worker del API las
                            drene. Existe porque con AUTO_ENGINE_SIM_REAL_PRICE=1 el forward marca
                            con la APERTURA de la barra del dia: sin ella todo cae a HOLD y el dia
                            se mide con 0 fills (medido 2026-10-21: 1/80 barras).
  watch [--lookback-days N] Vigia diario (v2.88.142): evalua el dia + arrastre de dias perdidos y
                            AVISA (log + email). NO toca la ventana; deja latido en
                            operability_runs/window-runs/day-watch.json. Exit 0 sin aviso, 3 con aviso.
                            Corre sin el stack dev (su tarea programada es independiente).
  task:install [--at HH:MM] [--bars-at HH:MM] [--watch-at HH:MM]
               [--stack-at HH:MM] [--stack-late-at HH:MM]
                            Registra las tareas diarias de Windows (schtasks): supervisor del stack
                            (17:33 y 18:25), ingesta (17:40), run-day (18:30) y vigia (20:20).
                            --no-stack / --no-bars / --no-watch registran solo el resto. Opcional.
                            El run-day tiene puerta de barras: exige el 95 % de las 80 barras del
                            dia (espera hasta 30 min) y, si no llegan, NO marca el dia como terminal.
  task:remove               Elimina las tareas diarias de Windows.

Flags:
  --dry-run                 Valida config/freeze/cadena sin abrir el motor.
  --force                   Re-ejecuta un dia ya terminal; NO salta un lock vivo (solo un lock huerfano de otro host/TTL). En unlock, reclama un lock ajeno con TTL fresco o ilegible.
  --skip-api-check          No exige /api/health/ready (el scheduler de barras vive en el API).
  --json                    (watch) Imprime el latido por stdout.
  --no-persist              (watch) No escribe el latido (dry-run).
  --unsafe-override-window-config
                            Permite que WINDOW_APPS_HASH/WINDOW_PACKAGES_HASH/WINDOW_ACCOUNT/
                            WINDOW_VERSION_A/WINDOW_VERSION_B/WINDOW_WATCH_SIZE sustituyan la config
                            certificada. Sella configMode=UNSAFE y el gate deja de ser valido.
  -h, --help                Esta ayuda.`);
}

// ---------------------------------------------------------------------------
// Procesos
// ---------------------------------------------------------------------------

/** Flags de operacion SOLO en el `env` del hijo (no mutan el shell del operador). */
function childEnv(config) {
  return { ...process.env, ...config.operatorEnv };
}

function uvBin() {
  return process.env.WINDOW_UV || "uv";
}

let LAUNCHER = null;

/**
 * Resuelve como lanzar Python, una sola vez:
 *   1. `WINDOW_PY` (override explicito del interprete, p. ej. `python`).
 *   2. `uv run --no-sync python` (convencion del repo), si `uv` puede lanzarlo.
 *   3. `python` directo: algunos entornos bloquean el spawn interno de `uv`
 *      (Application Control) y el interprete activo ya tiene los paquetes.
 */
async function resolveLauncher() {
  if (LAUNCHER) return LAUNCHER;
  if (process.env.WINDOW_PY) {
    LAUNCHER = {
      bin: process.env.WINDOW_PY,
      prefix: [],
      label: process.env.WINDOW_PY,
    };
    return LAUNCHER;
  }
  const uv = uvBin();
  const probe = await runProcess(
    uv,
    ["run", "--no-sync", "python", "-c", "print(0)"],
    {
      echo: false,
    },
  );
  if (probe.code === 0) {
    LAUNCHER = {
      bin: uv,
      prefix: ["run", "--no-sync", "python"],
      label: `${uv} run --no-sync python`,
    };
    return LAUNCHER;
  }
  const detail = (probe.err || "").trim().split(/\r?\n/).pop() || "fallo";
  logWarn(
    SCOPE,
    `uv no puede lanzar python (${detail}); se usa 'python' directo (override con WINDOW_PY)`,
  );
  LAUNCHER = { bin: "python", prefix: [], label: "python" };
  return LAUNCHER;
}

/**
 * Ejecuta un proceso capturando stdout/stderr, con eco opcional a consola y
 * volcado incremental a `logBase.out.txt` / `logBase.err.txt`.
 */
function runProcess(bin, args, options = {}) {
  const {
    cwd = ROOT,
    env = process.env,
    logBase = null,
    echo = true,
  } = options;
  return new Promise((resolve) => {
    let child;
    try {
      child = spawn(bin, args, { cwd, env, shell: false, windowsHide: true });
    } catch (error) {
      resolve({ code: null, out: "", err: "", spawnError: error });
      return;
    }
    const outLog = logBase ? `${logBase}.out.txt` : null;
    const errLog = logBase ? `${logBase}.err.txt` : null;
    if (logBase) {
      mkdirSync(dirname(logBase), { recursive: true });
      writeFileSync(outLog, "", "utf8");
      writeFileSync(errLog, "", "utf8");
    }
    let out = "";
    let err = "";
    child.stdout.on("data", (chunk) => {
      const text = chunk.toString();
      out += text;
      if (echo) process.stdout.write(text);
      if (outLog) appendFileSync(outLog, text, "utf8");
    });
    child.stderr.on("data", (chunk) => {
      const text = chunk.toString();
      err += text;
      if (echo) process.stderr.write(text);
      if (errLog) appendFileSync(errLog, text, "utf8");
    });
    child.on("error", (error) =>
      resolve({ code: null, out, err, spawnError: error }),
    );
    child.on("close", (code) => resolve({ code, out, err }));
  });
}

async function runPython(script, args, options = {}) {
  const launcher = await resolveLauncher();
  return runProcess(
    launcher.bin,
    [...launcher.prefix, join(ROOT, script), ...args],
    options,
  );
}

/**
 * Ejecuta un **módulo** del paquete Python (p. ej. el CLI del vigía) desde `apps/api-python`
 * con su `src` en `PYTHONPATH`, igual que hace el stack dev con sus workers.
 */
async function runPythonModule(moduleName, args, options = {}) {
  const launcher = await resolveLauncher();
  const apiDir = join(ROOT, "apps", "api-python");
  return runProcess(
    launcher.bin,
    [...launcher.prefix, "-m", moduleName, ...args],
    {
      cwd: apiDir,
      env: { ...process.env, PYTHONPATH: join(apiDir, "src") },
      ...options,
    },
  );
}

/** `git rev-parse "HEAD:apps" "HEAD:packages"` + contraste con el sello. */
async function gitFreeze(config) {
  const res = await runProcess(
    "git",
    ["rev-parse", "HEAD:apps", "HEAD:packages"],
    {
      echo: false,
    },
  );
  const revisions = parseRevParse(res.out);
  if (res.code !== 0) {
    return {
      ok: false,
      apps: revisions.apps,
      packages: revisions.packages,
      expectedApps: config.appsHash,
      expectedPackages: config.packagesHash,
      appsOk: false,
      packagesOk: false,
      error: res.err.trim() || "git rev-parse fallo",
    };
  }
  return { ...freezeCheck(revisions, config), error: null };
}

/** Precondicion dura: PostgreSQL listo (`db-ensure --ping`, read-only). */
async function pgPing() {
  const res = await runProcess(
    process.execPath,
    [join(ROOT, "scripts", "db-ensure.mjs"), "--ping"],
    {
      echo: false,
    },
  );
  const lines = `${res.out}\n${res.err}`.trim().split(/\r?\n/);
  return {
    ok: res.code === 0,
    code: res.code,
    message: lines[lines.length - 1] ?? "",
  };
}

/**
 * Precondicion: la API responde `ready` (el scheduler de barras vive en su
 * proceso; sin barras frescas el preflight cae en UNKNOWN).
 */
async function apiReady() {
  const port = process.env.API_PYTHON_PORT || process.env.API_PORT || "8000";
  const url =
    process.env.WINDOW_API_READY_URL ||
    `http://127.0.0.1:${port}/api/health/ready`;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 5000);
  try {
    const response = await fetch(url, { signal: controller.signal });
    return { ok: response.ok, status: response.status, url };
  } catch (error) {
    return {
      ok: false,
      status: null,
      url,
      error: error instanceof Error ? error.message : String(error),
    };
  } finally {
    clearTimeout(timer);
  }
}

// ---------------------------------------------------------------------------
// Ingesta de barras (V2.88.158)
// ---------------------------------------------------------------------------

/**
 * `sync-bars` — encola los instrumentos con diarias desfasadas en el API
 * (`POST /api/sync/queue/enqueue-stale`). El worker de auto-sync del API
 * (`bolsa_api.background.auto_sync_worker`, dentro de `scheduler_worker`) drena la cola a
 * razon de 1 instrumento por tick (15 s) + `min_delay_seconds`, de modo que 80 simbolos
 * rondan 24 min. Por eso esta tarea va a las 17:40 y el run-day a las 18:30.
 *
 * Motivo (medido 2026-10-21): con `AUTO_ENGINE_SIM_REAL_PRICE=1` el productor marca con la
 * APERTURA de la barra del dia B. Si esa barra no esta en `ohlcv_bars`,
 * `OhlcvPriceSource.execution()` devuelve `None`, el motor cae a HOLD fail-closed y el dia
 * se mide con 0 fills/0 ciclos. A las 12:15 la cobertura era 1/80.
 *
 * Es idempotente: `enqueue-stale` solo encola lo que ya esta `stale`/`empty`/`error`.
 * exit 0 = encolado (o nada que encolar); exit 1 = el API no respondio o respondio error.
 *
 * Reintento (2026-11-09): el `POST` se repite hasta `SYNC_BARS_MAX_ATTEMPTS` veces con
 * `SYNC_BARS_RETRY_DELAY_MS` entre intentos cuando el fallo es transitorio
 * (`shouldRetrySync`). Un `401`/`4xx` NO se reintenta: es configuracion, no un corte.
 * Esto no arregla un stack caido (para eso esta el supervisor y `StartWhenAvailable`),
 * pero si un error transitorio del API con el stack arriba.
 */
async function postEnqueueStale(url, headers, timeoutMs = 30_000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(url, {
      method: "POST",
      signal: controller.signal,
      headers,
    });
    const text = (await response.text()).trim();
    return { ok: response.ok, status: response.status, text, error: null };
  } catch (error) {
    return {
      ok: false,
      status: null,
      text: "",
      error: error instanceof Error ? error.message : String(error),
    };
  } finally {
    clearTimeout(timer);
  }
}

async function cmdSyncBars(flags) {
  const port = process.env.API_PYTHON_PORT || process.env.API_PORT || "8000";
  const url =
    process.env.WINDOW_SYNC_ENQUEUE_URL ||
    `http://127.0.0.1:${port}/api/sync/queue/enqueue-stale`;
  if (flags.dryRun) {
    console.log(`POST ${url}`);
    return 0;
  }
  // Auth OFF en este entorno (`APP_PASSWORD` ausente ⇒ el middleware deja pasar). Si el
  // operador enciende auth mas adelante, la tarea admite un JWT explicito por entorno; sin
  // el, el API responde 401 y esto falla DECLARADO (exit 1), no en silencio.
  const token = (process.env.WINDOW_SYNC_TOKEN || "").trim();
  const headers = { accept: "application/json" };
  if (token) headers.authorization = `Bearer ${token}`;

  for (let attempt = 1; attempt <= SYNC_BARS_MAX_ATTEMPTS; attempt += 1) {
    const result = await postEnqueueStale(url, headers);
    if (result.ok) {
      logInfo(
        SCOPE,
        `sync-bars: encolado aceptado (${result.status})` +
          (attempt > 1 ? ` en el intento ${attempt}/${SYNC_BARS_MAX_ATTEMPTS}` : "") +
          `${result.text ? `: ${result.text.slice(0, 300)}` : ""}`,
      );
      logInfo(
        SCOPE,
        "sync-bars: el worker del API drena ~1 instrumento/tick; el run-day de las " +
          `${DEFAULT_TASK_TIME} exige la barra del dia ya persistida`,
      );
      return 0;
    }
    const detail = result.error
      ? `no se pudo llamar al API (${url}): ${result.error}`
      : `el API respondio ${result.status}` +
        (result.status === 401
          ? " (auth ON: define WINDOW_SYNC_TOKEN para la tarea)"
          : "") +
        `${result.text ? `: ${result.text.slice(0, 300)}` : ""}`;
    const retry = attempt < SYNC_BARS_MAX_ATTEMPTS && shouldRetrySync(result);
    logError(
      SCOPE,
      `sync-bars: ${detail}` +
        (retry
          ? ` — reintento ${attempt + 1}/${SYNC_BARS_MAX_ATTEMPTS} en ${SYNC_BARS_RETRY_DELAY_MS / 1000} s`
          : attempt === 1
            ? " — NO se reintenta (fallo de configuracion)"
            : " — sin mas reintentos"),
    );
    if (!retry) return 1;
    await new Promise((resolve) => setTimeout(resolve, SYNC_BARS_RETRY_DELAY_MS));
  }
  return 1;
}

// ---------------------------------------------------------------------------
// Puerta de completitud de barras (2026-11-09)
// ---------------------------------------------------------------------------

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Numero de entorno con fallback: un valor invalido NO inventa la puerta. */
function numberFromEnv(name, fallback) {
  const raw = String(process.env[name] ?? "").trim();
  if (!raw) return fallback;
  const value = Number(raw);
  return Number.isFinite(value) ? value : fallback;
}

/** Config efectiva de la puerta (barras minimas, espera y sondeo). */
function barsGateConfig() {
  const minCoverage = numberFromEnv("WINDOW_BARS_MIN_COVERAGE", DEFAULT_BARS_MIN_COVERAGE);
  const waitSeconds = Math.max(0, numberFromEnv("WINDOW_BARS_WAIT_SECONDS", DEFAULT_BARS_WAIT_SECONDS));
  const pollSeconds = Math.max(1, numberFromEnv("WINDOW_BARS_POLL_SECONDS", DEFAULT_BARS_POLL_SECONDS));
  return {
    minCoverage: minCoverage > 0 && minCoverage <= 1 ? minCoverage : DEFAULT_BARS_MIN_COVERAGE,
    waitSeconds,
    pollSeconds,
    listId: ESTUDIO_LIST_ID,
  };
}

/**
 * Espera hasta que el 95 % de las barras del dia del watch ESTUDIO esten en
 * `ohlcv_bars`. Devuelve el ultimo intento con su decision: **nunca** inventa una
 * cobertura (si `psql` falla, el intento cuenta como 0/0 y la puerta no pasa).
 */
async function waitForDailyBars(day, config = barsGateConfig()) {
  const startedAt = Date.now();
  const deadline = startedAt + config.waitSeconds * 1000;
  let attempt = 0;
  let last = null;
  for (;;) {
    attempt += 1;
    const read = readCoverageFromDb({ day, listId: config.listId });
    const decision = coverageDecision({
      total: read.total,
      covered: read.covered,
      minCoverage: config.minCoverage,
    });
    last = { attempt, read, decision, elapsedMs: Date.now() - startedAt };
    if (decision.ok) {
      logInfo(
        SCOPE,
        `bars-gate: ${read.covered}/${read.total} barras del ${day} (${(decision.ratio * 100).toFixed(1)} %)` +
          ` — minimo ${decision.requiredCovered}/${read.total} — pasa en el intento ${attempt}`,
      );
      return { ...last, ok: true, config };
    }
    const detail = read.error
      ? `lectura fallida (${read.error})`
      : `${read.covered}/${read.total} barras (${(decision.ratio * 100).toFixed(1)} %), ` +
        `faltan ${decision.missing}, minimo ${decision.requiredCovered}/${read.total}` +
        (decision.reason ? ` [${decision.reason}]` : "");
    const remainMs = deadline - Date.now();
    if (remainMs <= 0) {
      logError(
        SCOPE,
        `bars-gate: se agoto la espera de ${config.waitSeconds} s con ${detail} — NO se mide el dia`,
      );
      return { ...last, ok: false, config };
    }
    const waitMs = Math.min(config.pollSeconds * 1000, remainMs);
    logWarn(
      SCOPE,
      `bars-gate: ${detail}; reintento ${attempt + 1} en ${Math.round(waitMs / 1000)} s ` +
        `(maximo ${config.waitSeconds} s)`,
    );
    await sleep(waitMs);
  }
}

// ---------------------------------------------------------------------------
// Artefactos
// ---------------------------------------------------------------------------

function readJson(path) {
  try {
    return JSON.parse(readFileSync(path, "utf8"));
  } catch {
    return null;
  }
}

/** sha256 de un fichero (para sellar y re-verificar el `window.json` del run). */
function sha256File(path) {
  return createHash("sha256").update(readFileSync(path)).digest("hex");
}

/** ¿El PID existe en ESTE host? (`EPERM` = existe pero no es nuestro). */
function pidAlive(pid) {
  const value = Number(pid);
  if (!Number.isInteger(value) || value <= 0) return false;
  try {
    process.kill(value, 0);
    return true;
  } catch (error) {
    return error?.code === "EPERM";
  }
}

function readLock(day) {
  return readJson(join(ROOT, runLockDir(day), "lock.json"));
}

/**
 * Adquiere el lock diario con `mkdir` (indivisible). Devuelve una funcion de
 * liberacion, o `null` si ya hay un run en curso (`RUN_ALREADY_IN_PROGRESS`).
 * `--force` NO salta un lock vivo: solo permite reclamar uno huerfano de otro
 * host o superado el TTL.
 */
function acquireDayLock(day, iso, command, config, flags) {
  const lockPath = join(ROOT, runLockDir(day));
  mkdirSync(join(ROOT, runDir(day)), { recursive: true });
  const host = hostname();
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const existing = readLock(day);
    const decision = lockDecision({
      lock: existing,
      host,
      isProcessAlive: pidAlive,
      force: flags.force,
    });
    if (decision.action === "blocked") {
      logError(
        SCOPE,
        `RUN_ALREADY_IN_PROGRESS (${decision.reason}): el dia ${day} ya tiene un run en curso ` +
          `(pid ${existing?.pid ?? "n/d"} · host ${existing?.host ?? "n/d"} · ${existing?.startedAt ?? "n/d"})`,
      );
      return null;
    }
    if (decision.action === "reclaim") {
      logWarn(
        SCOPE,
        `lock huerfano (${decision.reason}); se reclama el lock del dia ${day}`,
      );
      rmSync(lockPath, { recursive: true, force: true });
    }
    try {
      mkdirSync(lockPath);
    } catch (error) {
      if (error?.code === "EEXIST") continue; // otra instancia gano la carrera: se reevalua.
      throw error;
    }
    writeFileSync(
      join(lockPath, "lock.json"),
      `${JSON.stringify(
        {
          day,
          dayIso: iso,
          pid: process.pid,
          host,
          startedAt: new Date().toISOString(),
          command,
          configMode: config.configMode,
        },
        null,
        2,
      )}\n`,
      "utf8",
    );
    return () => rmSync(lockPath, { recursive: true, force: true });
  }
  logError(
    SCOPE,
    `no se pudo adquirir el lock del dia ${day} (contencion tras 3 intentos)`,
  );
  return null;
}

/** Dias (bajo `window-runs/`) con un lock vivo en este host; solo para avisar en `status`. */
function activeLockDays() {
  const runsRoot = dirname(join(ROOT, runDir("x")));
  if (!existsSync(runsRoot)) return [];
  const host = hostname();
  const days = [];
  for (const entry of readdirSync(runsRoot, { withFileTypes: true })) {
    if (!entry.isDirectory()) continue;
    const lock = readLock(entry.name);
    if (lock && String(lock.host ?? "") === host && pidAlive(lock.pid)) {
      days.push({ day: entry.name, ...lock });
    }
  }
  return days;
}

function readLedger() {
  const path = join(ROOT, LEDGER_PATH);
  if (!existsSync(path)) return [];
  const rows = [];
  for (const line of readFileSync(path, "utf8").split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    try {
      rows.push(JSON.parse(trimmed));
    } catch {
      // Fila corrupta: se ignora, nunca se inventa.
    }
  }
  return rows;
}

function appendLedger(entry) {
  const path = join(ROOT, LEDGER_PATH);
  mkdirSync(dirname(path), { recursive: true });
  appendFileSync(path, `${JSON.stringify(entry)}\n`, "utf8");
}

function ledgerEntry(manifest) {
  return {
    day: manifest.day,
    dayIso: manifest.dayIso,
    status: manifest.status,
    veto: manifest.veto,
    reason: manifest.reason,
    account: manifest.account,
    versionA: manifest.versionA,
    watchSize: manifest.watchSize,
    configMode: manifest.configMode ?? "FROZEN",
    configOverrides: manifest.configOverrides ?? [],
    regime: manifest.regime ?? null,
    gate: manifest.gate ?? null,
    freeze: manifest.freeze
      ? {
          ok: manifest.freeze.ok,
          apps: manifest.freeze.apps,
          packages: manifest.freeze.packages,
        }
      : null,
    steps: manifest.steps ?? {},
    startedAt: manifest.startedAt,
    finishedAt: manifest.finishedAt,
    durationMs: manifest.durationMs,
  };
}

/**
 * Sella el manifest del dia **sin** anexar al ledger.
 *
 * Lo usa la puerta de barras: un dia `INCOMPLETE_BARS` no es un dia intentado y
 * medido, asi que no puede entrar en `ledger.jsonl` (el gate y el vigia lo
 * contarian). El manifest queda escrito para el diagnostico y la proxima
 * ejecucion lo rehace porque el estado NO es terminal.
 */
function sealManifest(manifest, steps, artifacts) {
  manifest.steps = steps;
  manifest.artifacts = artifacts;
  manifest.finishedAt = new Date().toISOString();
  manifest.durationMs =
    Date.parse(manifest.finishedAt) - Date.parse(manifest.startedAt);
  const dir = join(ROOT, runDir(manifest.day));
  mkdirSync(dir, { recursive: true });
  writeFileSync(
    join(dir, "manifest.json"),
    `${JSON.stringify(manifest, null, 2)}\n`,
    "utf8",
  );
  printDaySummary(manifest);
  return manifest;
}

/** Sella el dia: adjunta pasos, escribe `manifest.json` y anexa al ledger. */
function finishDay(manifest, steps, artifacts) {
  sealManifest(manifest, steps, artifacts);
  appendLedger(ledgerEntry(manifest));
  return manifest.status;
}

function printDaySummary(manifest) {
  const gate = manifest.gate;
  logInfo(
    SCOPE,
    `dia ${manifest.day} · ${manifest.status}` +
      (manifest.reason ? ` (${manifest.reason})` : "") +
      (manifest.regime
        ? ` · regimen ${manifest.regime.operationalRegime}`
        : ""),
  );
  if (gate) {
    logInfo(
      SCOPE,
      `gate ${gate.verdict} · dias ${gate.days}/${gate.minDays} · ` +
        `episodios ${gate.episodes}/${gate.minEpisodes} · ciclos ${gate.cycles}/${gate.minCycles}`,
    );
  }
}

// ---------------------------------------------------------------------------
// Comandos del pipeline
// ---------------------------------------------------------------------------

function preflightArgs(config) {
  const args = [
    "--preflight-only",
    "--watch-size",
    String(config.watchSize),
    "--json",
  ];
  if (config.watchFromEstudio) args.push("--watch-from-estudio");
  return args;
}

function forwardArgs(config, day) {
  const args = [
    "--account-id",
    config.account,
    "--version-a",
    config.versionA,
    "--watch-size",
    String(config.watchSize),
    "--interval-seconds",
    "60",
    "--max-ticks",
    "400",
    "--stop-when-ready",
    "--level",
    "evidence",
    "--json",
    "--out",
    forwardPath(day),
  ];
  if (config.watchFromEstudio) args.push("--watch-from-estudio");
  return args;
}

async function cmdPreflight(config, flags) {
  const launcher = await resolveLauncher();
  if (flags.dryRun) {
    logInfo(
      SCOPE,
      `--dry-run · preflight: ${launcher.label} ${SCRIPT_FORWARD} ${preflightArgs(config).join(" ")}`,
    );
    return 0;
  }
  const res = await runPython(SCRIPT_FORWARD, preflightArgs(config), {
    env: childEnv(config),
  });
  const classification = classifyPreflight(res.code);
  const prePayload = parseJsonLoose(res.out);
  const payloadOk = isPreflightPayload(prePayload);
  const regime = parsePreflight(prePayload);
  if (regime) {
    logInfo(
      SCOPE,
      `preflight: eje ${regime.operationalRegime} · LONG ${regime.entriesAllowedLong ? "PERMITIDAS" : "VETADAS"} · símbolos operables ${regime.symbolsOperable ?? "n/d"} (exit ${res.code})`,
    );
  }
  // Un `exit 2` SIN payload de preflight es un fallo duro (p. ej. el interprete
  // no arranco), nunca un veto de regimen.
  if (classification.veto && !payloadOk) {
    logError(
      SCOPE,
      `preflight devolvio exit ${res.code} sin payload valido: se trata como FALLO DURO, no como veto`,
    );
    return 1;
  }
  if (classification.veto) {
    logWarn(
      SCOPE,
      "veto de regimen legitimo: se DECLARA NO_MEDIDO_REGIMEN; no se fuerza el gobernador",
    );
  } else if (classification.hard) {
    logError(SCOPE, `preflight fallo de forma dura (exit ${res.code})`);
  }
  return classification.hard ? 1 : 0;
}

async function cmdRunDay(config, flags) {
  const startedAt = new Date();
  const day = dayStamp(startedAt);
  const iso = dayIso(startedAt);

  if (flags.dryRun) {
    return dryRunDay(config, day, iso);
  }

  // v2.88.143 — un dia SIN sesion no es un dia de ventana. La tarea corre `/sc daily`
  // tambien sabados y domingos: antes eso escribia una fila de VETO DE REGIMEN y un
  // sabado parecia «un dia intentado y vetado». Aqui se registra NON_MARKET_DAY y NO se
  // ejecuta preflight (no hay sesion que medir). `--force` NO convierte un sabado en
  // dia de mercado: la condicion es del calendario, no del operador.
  if (!isMarketDay(startedAt)) {
    return recordNonMarketDay(config, flags, { day, iso, startedAt });
  }

  // Lock diario atomico ANTES de la idempotencia y del freeze: dos `run-day`
  // simultaneos del mismo dia no pueden coexistir (un `--force` no salta el lock vivo).
  const release = acquireDayLock(day, iso, "run-day", config, flags);
  if (!release) return 1;
  try {
    return await runDayBody(config, flags, { day, iso, startedAt });
  } finally {
    release();
  }
}

/**
 * Registra un dia **sin sesion** (fin de semana) sin tocar el motor ni el preflight.
 *
 * Escribe `manifest.json` y anexa al ledger con `status: NON_MARKET_DAY`, `veto: false`
 * y `reason: non_market_day`; `regime`/`freeze` quedan en `null` porque **no se ejecuto
 * nada** (un freeze roto no puede declarar HARD_ERROR un dia en el que no hubo run).
 * Idempotente: si el dia ya esta en estado terminal y no hay `--force`, se omite.
 */
function recordNonMarketDay(config, flags, { day, iso, startedAt }) {
  const dir = join(ROOT, runDir(day));
  const manifestPath = join(dir, "manifest.json");
  if (existsSync(manifestPath) && !flags.force) {
    const previous = readJson(manifestPath);
    if (previous && isTerminalStatus(previous.status)) {
      logInfo(
        SCOPE,
        `dia ${day} ya registrado como ${previous.status} — se omite (usa --force para repetir)`,
      );
      return previous.status === "HARD_ERROR" ? 1 : 0;
    }
  }
  const manifest = {
    day,
    dayIso: iso,
    status: NON_MARKET_DAY_STATUS,
    veto: false,
    reason: "non_market_day",
    account: config.account,
    versionA: config.versionA,
    versionB: config.versionB,
    watchSize: config.watchSize,
    commit: config.commit,
    configMode: config.configMode,
    configOverrides: config.configOverrides,
    regime: null,
    freeze: null,
    startedAt: startedAt.toISOString(),
  };
  logInfo(
    SCOPE,
    `dia ${day} (${iso}) sin sesion de mercado: se registra ${NON_MARKET_DAY_STATUS} y NO se ejecuta preflight`,
  );
  finishDay(manifest, {}, {});
  return 0;
}

async function runDayBody(config, flags, { day, iso, startedAt }) {
  const steps = {};
  const artifacts = {};

  const manifest = {
    day,
    dayIso: iso,
    status: null,
    veto: false,
    reason: null,
    account: config.account,
    versionA: config.versionA,
    versionB: config.versionB,
    watchSize: config.watchSize,
    commit: config.commit,
    configMode: config.configMode,
    configOverrides: config.configOverrides,
    startedAt: startedAt.toISOString(),
  };

  const dir = join(ROOT, runDir(day));
  mkdirSync(dir, { recursive: true });

  // Idempotencia: un dia terminal no se re-ejecuta salvo `--force`.
  const manifestPath = join(dir, "manifest.json");
  if (existsSync(manifestPath) && !flags.force) {
    const previous = readJson(manifestPath);
    if (previous && isTerminalStatus(previous.status)) {
      logInfo(
        SCOPE,
        `dia ${day} ya registrado como ${previous.status} — se omite (usa --force para repetir)`,
      );
      return previous.status === "HARD_ERROR" ? 1 : 0;
    }
  }

  // Freeze: si el arbol de codigo se movio, la ventana deja de ser de un solo arbol.
  manifest.freeze = await gitFreeze(config);
  if (!manifest.freeze.ok) {
    manifest.status = "HARD_ERROR";
    manifest.reason = "TREE_MOVED";
    logError(
      SCOPE,
      `arbol de codigo movido (apps=${manifest.freeze.apps} esperado ${manifest.freeze.expectedApps}; ` +
        `packages=${manifest.freeze.packages} esperado ${manifest.freeze.expectedPackages}) — aborta fail-closed`,
    );
    finishDay(manifest, steps, artifacts);
    return 1;
  }

  // Precondiciones duras: no son veto de mercado.
  const pg = await pgPing();
  if (!pg.ok) {
    manifest.status = "HARD_ERROR";
    manifest.reason = "POSTGRES_DOWN";
    logError(
      SCOPE,
      `PostgreSQL no responde (${pg.message}) — aborta; NO es veto`,
    );
    finishDay(manifest, steps, artifacts);
    return 1;
  }
  // Puerta de completitud (2026-11-09): sin las barras del dia el forward mediria
  // un dia con 0 fills y lo registraria como MEDIDO. Se espera hasta el maximo y,
  // si no llega, se ABORTA sin fila en el ledger: el dia NO es terminal y la
  // proxima ejecucion lo reintenta.
  const gateConfig = barsGateConfig();
  const bars = await waitForDailyBars(iso, gateConfig);
  manifest.barsCoverage = {
    day: iso,
    listId: gateConfig.listId,
    covered: bars.read.covered,
    total: bars.read.total,
    ratio: Number(bars.decision.ratio.toFixed(4)),
    requiredCovered: bars.decision.requiredCovered,
    missing: bars.decision.missing,
    minCoverage: gateConfig.minCoverage,
    attempts: bars.attempt,
    waitedMs: bars.elapsedMs,
    ok: bars.ok,
    error: bars.read.error,
  };
  if (!bars.ok) {
    manifest.status = "INCOMPLETE_BARS";
    manifest.reason = "BARS_INCOMPLETE";
    logError(
      SCOPE,
      `barras incompletas del ${iso} (${bars.read.covered}/${bars.read.total}, ` +
        `minimo ${bars.decision.requiredCovered}/${bars.read.total}) — dia NO terminal: ` +
        "sin fila en el ledger y sin medir",
    );
    // SOLO manifest: no se anexa al ledger (el dia no es un dia intentado medido).
    sealManifest(manifest, steps, artifacts);
    return 1;
  }

  // 1) Preflight
  const pre = await runPython(SCRIPT_FORWARD, preflightArgs(config), {
    env: childEnv(config),
    logBase: join(dir, "preflight"),
  });
  steps.preflight = { exit: pre.code, ...classifyPreflight(pre.code) };
  const prePayload = parseJsonLoose(pre.out);
  const payloadOk = isPreflightPayload(prePayload);
  if (payloadOk) {
    writeFileSync(
      join(dir, "preflight.json"),
      `${JSON.stringify(prePayload, null, 2)}\n`,
      "utf8",
    );
    artifacts.preflight = "preflight.json";
  }
  // Un `exit 2` SIN payload de preflight es un fallo duro (interprete que no
  // arranca), NO un veto de regimen: no se declara NO_MEDIDO por un fallo.
  if (steps.preflight.veto && !payloadOk) {
    steps.preflight = {
      ...steps.preflight,
      veto: false,
      hard: true,
      kind: "error",
      reason: "preflight_sin_payload",
    };
    logError(
      SCOPE,
      `preflight exit ${pre.code} sin payload valido: FALLO DURO, no veto`,
    );
  }
  manifest.regime = payloadOk ? parsePreflight(prePayload) : null;
  if (manifest.regime) {
    logInfo(
      SCOPE,
      `preflight: eje ${manifest.regime.operationalRegime} · LONG ` +
        `${manifest.regime.entriesAllowedLong ? "PERMITIDAS" : "VETADAS"} · ` +
        `símbolos operables ${manifest.regime.symbolsOperable ?? "n/d"} (exit ${pre.code})`,
    );
  }
  if (steps.preflight.hard) {
    manifest.status = "HARD_ERROR";
    manifest.reason = "PREFLIGHT_ERROR";
    finishDay(manifest, steps, artifacts);
    return 1;
  }
  if (steps.preflight.veto) {
    manifest.status = "NO_MEDIDO_REGIMEN";
    manifest.veto = true;
    manifest.reason = "regime_invalid";
    logWarn(SCOPE, "veto de regimen: dia NO computable; no se lanza forward");
    finishDay(manifest, steps, artifacts);
    return 0;
  }

  // La API solo se exige para el FORWARD (su scheduler mantiene las barras
  // frescas); un dia con veto se registra sin depender de ella.
  if (!flags.skipApiCheck) {
    const api = await apiReady();
    manifest.api = { ok: api.ok, url: api.url, status: api.status };
    if (!api.ok) {
      manifest.status = "HARD_ERROR";
      manifest.reason = "API_NOT_READY";
      logError(
        SCOPE,
        `API no lista en ${api.url} (${api.error ?? `HTTP ${api.status}`}) — aborta; ` +
          "el scheduler de barras vive en el API (usa --skip-api-check para omitir la comprobacion)",
      );
      finishDay(manifest, steps, artifacts);
      return 1;
    }
  }

  // 2) Forward del dia (reloj REAL; los cubos salen de created_at = now).
  const fwd = await runPython(SCRIPT_FORWARD, forwardArgs(config, day), {
    env: childEnv(config),
    logBase: join(dir, "forward"),
  });
  steps.forward = { exit: fwd.code, ...classifyExit(fwd.code) };
  const canonicalForward = join(ROOT, forwardPath(day));
  if (existsSync(canonicalForward)) {
    copyFileSync(canonicalForward, join(dir, "forward.json"));
    artifacts.forward = "forward.json";
  }
  if (steps.forward.hard) {
    manifest.status = "HARD_ERROR";
    manifest.reason = "FORWARD_ERROR";
    logError(SCOPE, `forward fallo de forma dura (exit ${fwd.code})`);
    finishDay(manifest, steps, artifacts);
    return 1;
  }

  // 3) Journal de operabilidad (v2_77)
  if (existsSync(canonicalForward)) {
    const journal = await runPython(
      SCRIPT_JOURNAL,
      ["--forward", forwardPath(day), "--render"],
      { env: childEnv(config), logBase: join(dir, "journal") },
    );
    steps.journal = { exit: journal.code, ...classifyExit(journal.code) };
  } else {
    steps.journal = { exit: null, kind: "skipped", reason: "sin forward json" };
  }

  // 4) Ventana (v2_80): lee el journal DURABLE y enriquece con el forward.
  const win = await runPython(
    SCRIPT_WINDOW,
    [
      "--account-id",
      config.account,
      "--strategy-version",
      config.versionA,
      "--days",
      String(config.days),
      "--forward",
      FORWARD_GLOB,
      "--json",
      "--out",
      WINDOW_JSON,
      "--html",
      WINDOW_HTML,
    ],
    { env: childEnv(config), logBase: join(dir, "window") },
  );
  steps.window = { exit: win.code, ...classifyExit(win.code) };
  const windowJsonPath = join(ROOT, WINDOW_JSON);
  if (existsSync(windowJsonPath)) {
    copyFileSync(windowJsonPath, join(dir, "window.json"));
    artifacts.window = "window.json";
    if (existsSync(join(ROOT, WINDOW_HTML))) {
      copyFileSync(join(ROOT, WINDOW_HTML), join(dir, "window.html"));
      artifacts.windowHtml = "window.html";
    }
    manifest.gate = parseGate(
      parseJsonLoose(win.out) ?? readJson(windowJsonPath),
    );
  }
  if (steps.window.hard) {
    manifest.status = "HARD_ERROR";
    manifest.reason = "WINDOW_ERROR";
    finishDay(manifest, steps, artifacts);
    return 1;
  }

  // 5) Auditoria read-only (v2_83), solo si hay ventana que auditar.
  if (existsSync(windowJsonPath)) {
    const audit = await runPython(
      SCRIPT_AUDIT,
      [
        "--window",
        WINDOW_JSON,
        "--forward",
        FORWARD_GLOB,
        "--json",
        "--out",
        AUDIT_JSON,
      ],
      { env: childEnv(config), logBase: join(dir, "audit") },
    );
    steps.audit = { exit: audit.code, ...classifyExit(audit.code) };
    if (existsSync(join(ROOT, AUDIT_JSON))) {
      copyFileSync(join(ROOT, AUDIT_JSON), join(dir, "audit.json"));
      artifacts.audit = "audit.json";
    }
  } else {
    steps.audit = { exit: null, kind: "skipped", reason: "sin ventana json" };
  }

  const hard = Object.values(steps).some((step) => step.hard);
  manifest.status = resolveDayStatus({
    preflight: steps.preflight,
    window: steps.window,
    hard,
  });
  manifest.veto = Boolean(steps.preflight.veto);
  if (manifest.status === "NO_MEDIDO_REGIMEN")
    manifest.reason = "regime_invalid";

  // Provenance: liga el gate al run (dia/cuenta/version + freeze + sha256 del window.json).
  const runWindowPath = join(dir, "window.json");
  if (existsSync(runWindowPath)) {
    const windowPayload = parseJsonLoose(win.out) ?? readJson(windowJsonPath);
    manifest.windowProvenance = {
      windowRunId: `${day}-${manifest.startedAt}`,
      commit: manifest.commit,
      appsHash: manifest.freeze?.apps ?? null,
      packagesHash: manifest.freeze?.packages ?? null,
      account: manifest.account,
      versionA: manifest.versionA,
      versionB: manifest.versionB,
      watchSize: manifest.watchSize,
      capturedAt: windowPayload?.meta?.header?.capturedAt ?? null,
      windowJsonSha256: sha256File(runWindowPath),
      gate: manifest.gate ?? null,
    };
  }

  finishDay(manifest, steps, artifacts);
  return manifest.status === "HARD_ERROR" ? 1 : 0;
}

async function dryRunDay(config, day, iso) {
  logInfo(
    SCOPE,
    `--dry-run · dia ${day} · cuenta ${config.account} · versionA ${config.versionA} · watch ${config.watchSize} · config ${config.configMode}`,
  );
  // v2.88.143: en un dia sin sesion el plan NO es la cadena de preflight: se registraria
  // NON_MARKET_DAY y no se abriria el motor. Decirlo es mas honesto que listar pasos.
  if (!isMarketDay(new Date())) {
    logWarn(
      SCOPE,
      `--dry-run · fin de semana: el run-day real solo registraria ${NON_MARKET_DAY_STATUS} (sin preflight, sin motor)`,
    );
    return 0;
  }
  // Puerta de completitud (2026-11-09): solo se DECLARA en dry-run; no consulta la BD.
  const gateConfig = barsGateConfig();
  logInfo(
    SCOPE,
    `--dry-run · bars-gate: ${gateConfig.listId} del ${iso} · minimo ` +
      `${(gateConfig.minCoverage * 100).toFixed(0)} % · espera max ${gateConfig.waitSeconds} s ` +
      `(sondeo ${gateConfig.pollSeconds} s) · si no llega, aborta SIN marcar el dia`,
  );
  if (config.configMode === "UNSAFE") {
    logWarn(
      SCOPE,
      `CONFIG_OVERRIDE = UNSAFE · overrides ${config.configOverrides.join(", ") || "ninguno"}`,
    );
  }
  const freeze = await gitFreeze(config);
  if (freeze.ok) {
    logInfo(
      SCOPE,
      `freeze OK · apps ${freeze.apps} · packages ${freeze.packages}`,
    );
  } else {
    logError(
      SCOPE,
      `freeze NO OK · apps ${freeze.apps} (esperado ${freeze.expectedApps}) · ` +
        `packages ${freeze.packages} (esperado ${freeze.expectedPackages})`,
    );
  }
  const scripts = [SCRIPT_FORWARD, SCRIPT_JOURNAL, SCRIPT_WINDOW, SCRIPT_AUDIT];
  const missing = scripts.filter((script) => !existsSync(join(ROOT, script)));
  if (missing.length > 0) {
    logError(SCOPE, `faltan scripts del pipeline: ${missing.join(", ")}`);
    return 1;
  }
  const launcher = await resolveLauncher();
  const py = launcher.label;
  console.log("Cadena que se ejecutaria:");
  console.log(
    `  1. ${py} ${SCRIPT_FORWARD} ${preflightArgs(config).join(" ")}`,
  );
  console.log(
    `  2. ${py} ${SCRIPT_FORWARD} ${forwardArgs(config, day).join(" ")}`,
  );
  console.log(
    `  3. ${py} ${SCRIPT_JOURNAL} --forward ${forwardPath(day)} --render`,
  );
  console.log(
    `  4. ${py} ${SCRIPT_WINDOW} --account-id ${config.account} --strategy-version ${config.versionA} --days ${config.days} --forward ${FORWARD_GLOB} --json --out ${WINDOW_JSON} --html ${WINDOW_HTML}`,
  );
  console.log(
    `  5. ${py} ${SCRIPT_AUDIT} --window ${WINDOW_JSON} --forward ${FORWARD_GLOB} --json --out ${AUDIT_JSON}`,
  );
  console.log(`Artefactos: ${runDir(day)}/`);
  console.log(
    `Flags de operacion (solo en el hijo): ${JSON.stringify(config.operatorEnv)}`,
  );
  return freeze.ok ? 0 : 1;
}

/**
 * Deriva el gate SOLO de un run ligado al ledger y al arbol congelado: recorre
 * los dias MEDIDOS (del mas nuevo al mas viejo), lee el `manifest.json` y el
 * `window.json` del run, y exige que `verifyWindowProvenance` cuadre. Nunca se
 * pinta el `operability_runs/operability-window.json` canonico a pelo (podria
 * ser material stale de otra ejecucion).
 */
function resolveVerifiedGate(days) {
  let lastProblems = null;
  let sawMeasured = false;
  for (const row of [...days].reverse()) {
    if (row.status !== "MEDIDO") continue;
    sawMeasured = true;
    const runWindowPath = join(ROOT, runDir(row.day), "window.json");
    const manifest = readJson(join(ROOT, runDir(row.day), "manifest.json"));
    const windowPayload = existsSync(runWindowPath)
      ? readJson(runWindowPath)
      : null;
    const windowGate = parseGate(windowPayload);
    const windowJsonSha256 = existsSync(runWindowPath)
      ? sha256File(runWindowPath)
      : null;
    const verdict = verifyWindowProvenance({
      ledgerRow: row,
      manifest,
      windowGate,
      windowJsonSha256,
      windowHeader: windowPayload?.meta?.header ?? null,
    });
    if (verdict.ok)
      return { gate: windowGate, day: row.day, problems: [], sawMeasured };
    if (!lastProblems)
      lastProblems = { day: row.day, problems: verdict.problems };
  }
  return {
    gate: null,
    day: null,
    problems: lastProblems?.problems ?? [],
    sawMeasured,
  };
}

function cmdStatus() {
  const rows = readLedger();
  const summary = summarizeLedger(rows, null);
  const verified = resolveVerifiedGate(summary.days);
  const gate = verified.gate;
  logInfo(
    SCOPE,
    `estado de la ventana · ${WINDOW_MIN_DAYS} dias / ${WINDOW_MIN_EPISODES} episodios / ${WINDOW_MIN_CYCLES} ciclos`,
  );
  const locks = activeLockDays();
  for (const lock of locks) {
    logWarn(
      SCOPE,
      `RUN EN CURSO: dia ${lock.day} (pid ${lock.pid} · ${lock.startedAt}) — no lances otro run-day`,
    );
  }
  if (summary.rows === 0) {
    logWarn(
      SCOPE,
      "ledger vacio: aun no hay ningun dia registrado (NO MEDIDO, nunca 0)",
    );
  } else {
    for (const row of summary.days) {
      const regime = row.regime?.operationalRegime ?? "n/d";
      console.log(
        `  ${row.day}  ${String(row.status).padEnd(18)} regimen=${regime}`,
      );
    }
  }
  console.log(
    `  resumen: dias_de_ventana=${summary.total} medidos=${summary.measured} veto=${summary.vetoed} declarados=${summary.declared} duros=${summary.hardErrors} no_mercado=${summary.nonMarket}`,
  );
  if (gate) {
    console.log(
      `  gate ${gate.verdict} (run ${verified.day}): dias ${gate.days}/${gate.minDays} · ` +
        `episodios ${gate.episodes}/${gate.minEpisodes} · ciclos ${gate.cycles}/${gate.minCycles}`,
    );
  } else if (verified.sawMeasured) {
    console.log(
      `  gate: STALE (ningun run MEDIDO con provenance valida${verified.problems.length ? `: ${verified.problems.join(", ")}` : ""})`,
    );
  } else {
    console.log("  gate: NO_MEDIDO (sin dias medidos)");
  }
  console.log(`  ledger: ${LEDGER_PATH}`);
  return 0;
}

/**
 * `evidence` — bundle diario P1-P4 (read-only) sobre la config pinneada.
 *
 * Encadena el certificador de la ventana (`v2_98`) y la cadena durable del ESTUDIO
 * (`v2_99`) en un paquete por dia, ligado a la MISMA cuenta/versiones del pin. NO
 * sustituye la operacion real: solo ORDENA y PERSISTE la evidencia medida.
 */
function evidenceArgs(config) {
  const args = [
    "--account-id",
    config.account,
    "--strategy-version",
    config.versionA,
    "--strategy-version",
    config.versionB,
    "--engine-id",
    "auto-sim",
  ];
  return args;
}

async function cmdEvidence(config, flags) {
  const launcher = await resolveLauncher();
  if (flags.dryRun) {
    logInfo(
      SCOPE,
      `--dry-run · evidence: ${launcher.label} ${SCRIPT_EVIDENCE} ${evidenceArgs(config).join(" ")}`,
    );
    return 0;
  }
  const res = await runPython(SCRIPT_EVIDENCE, evidenceArgs(config), {
    env: childEnv(config),
  });
  if (res.code !== 0) {
    logError(
      SCOPE,
      `evidencia: v2_100 salio con codigo ${res.code} (material no leido)`,
    );
  } else {
    logInfo(
      SCOPE,
      "evidencia: bundle P1-P4 escrito en operability_runs/daily-evidence/<DIA>/",
    );
  }
  return res.code ?? 1;
}

/**
 * `unlock` (escape hatch administrativo) reclama el lock del dia SOLO si esta
 * huerfano: aplica exactamente la misma logica de ownership que `run-day`
 * (`unlockDecision`). Nunca borra el lock de un proceso vivo: para un PID vivo
 * del mismo host ni `--force` lo salta (mata el proceso y el PID pasa a muerto
 * => se reclama solo). Un lock de otro host con TTL fresco o un lock ilegible
 * exigen `--force`, que reclamara incluso un lock vivo de otro host.
 */
function cmdUnlock(flags) {
  const day = flags.at || dayStamp(new Date());
  const lockPath = join(ROOT, runLockDir(day));
  const lockExists = existsSync(lockPath);
  const existing = lockExists ? readLock(day) : null;
  const decision = unlockDecision({
    lockExists,
    lock: existing,
    host: hostname(),
    isProcessAlive: pidAlive,
    force: flags.force,
  });
  if (decision.action === "nothing") {
    logInfo(SCOPE, `no hay lock para el dia ${day}`);
    return 0;
  }
  if (decision.action === "deny") {
    const owner =
      existing && typeof existing === "object"
        ? `(pid ${existing.pid ?? "n/d"} · host ${existing.host ?? "n/d"} · ${existing.startedAt ?? "n/d"})`
        : "(lock ilegible: sin lock.json)";
    logError(
      SCOPE,
      `unlock DENEGADO (${decision.reason}): el lock del dia ${day} ${owner} no es reclamable por defecto` +
        (decision.reason === "pid_vivo"
          ? "; hay un run en curso: no lances otro run-day"
          : "; si estas seguro de que es un resto administrativo, usa --force"),
    );
    return 1;
  }
  if (flags.dryRun) {
    console.log(`rm -rf ${lockPath} (${decision.reason})`);
    return 0;
  }
  rmSync(lockPath, { recursive: true, force: true });
  logInfo(SCOPE, `lock del dia ${day} eliminado (${decision.reason})`);
  return 0;
}

// ---------------------------------------------------------------------------
// Vigia diario (v2.88.142) — vigilancia verificable e independiente del stack
// ---------------------------------------------------------------------------

const WATCH_STATUS_PATH = "operability_runs/window-runs/day-watch.json";

/**
 * `watch`: evalua el dia de hoy + el arrastre de dias perdidos y AVISA (log + email).
 *
 * Read-only sobre la ventana (solo lee el ledger y el lock) y escribe su **latido** en
 * `day-watch.json`, que es el instrumento que permite comprobar desde fuera que el vigia
 * corrio. Corre SIN el stack dev: por eso tiene su propia tarea programada (`20:20`).
 *
 * Exit: `0` sin aviso · `3` con dia perdido/HARD_ERROR (queda en `LastTaskResult`) · `1` error.
 */
async function cmdWatch(flags) {
  const args = ["--once"];
  if (flags.lookbackDays) args.push("--lookback-days", String(flags.lookbackDays));
  if (flags.json) args.push("--json");
  if (flags.noPersist) args.push("--no-persist");

  logInfo(SCOPE, "vigia diario: evaluando el ledger de la ventana (read-only)...");
  const result = await runPythonModule(WATCH_MODULE, args);
  if (result.spawnError) {
    logError(
      SCOPE,
      `no se pudo lanzar el vigia: ${result.spawnError.message ?? String(result.spawnError)}`,
    );
    return 1;
  }
  if (result.code === WATCH_ALERT_EXIT) {
    logWarn(
      SCOPE,
      `vigia: HAY aviso${flags.noPersist ? " (sin latido: --no-persist)" : ` (latido en ${WATCH_STATUS_PATH})`}; revisa el log/email y, si procede, ` +
        "`pnpm window:status` + `pnpm window:run-day`",
    );
    return WATCH_ALERT_EXIT;
  }
  if (result.code !== 0) {
    logError(SCOPE, `el vigia termino con codigo ${result.code ?? "n/d"}`);
    return result.code ?? 1;
  }
  logInfo(
    SCOPE,
    flags.noPersist
      ? "vigia: sin aviso (sin latido: --no-persist)"
      : `vigia: sin aviso (latido en ${WATCH_STATUS_PATH})`,
  );
  return 0;
}

// ---------------------------------------------------------------------------
// Tareas programadas (Windows)
// ---------------------------------------------------------------------------

/** Ruta del wrapper `.cmd` que ejecuta la tarea programada (generado, no versionado). */
function taskWrapperPath() {
  return join(ROOT, RUNS_DIR, "window-forward-task.cmd");
}

/** Ruta del wrapper `.cmd` del vigía diario (generado, no versionado). */
function watchWrapperPath() {
  return join(ROOT, RUNS_DIR, "window-watch-task.cmd");
}

/** Ruta del wrapper `.cmd` de la ingesta previa (V2.88.158, generado, no versionado). */
function barsWrapperPath() {
  return join(ROOT, RUNS_DIR, "window-bars-task.cmd");
}

/** Ruta del wrapper `.cmd` del supervisor del stack (2026-11-09, generado). */
function stackWrapperPath(kind) {
  return join(ROOT, RUNS_DIR, `window-${kind}-task.cmd`);
}

/**
 * Escribe (o reescribe) el wrapper `.cmd` que la tarea de Windows ejecuta.
 *
 * Motivo (fix 2.11.140): registrar `schtasks /tr "cmd /c \"cd ... && ...\""` con comillas
 * ANIDADAS rompe el parseo de `schtasks` en Windows («Falta la opcion obligatoria "sc"»):
 * las comillas internas se consumen y `/sc` deja de ser un flag. Un wrapper con una ruta
 * SIN comillas anidadas elimina el problema: `/tr "<ruta-wrapper.cmd>"` es un unico token.
 *
 * Motivo (fix 2.11.142): el wrapper llamaba a `<root>\node_modules\.bin\pnpm.cmd`, que en
 * este repo **no existe** (pnpm es una instalacion GLOBAL, no una dependencia del arbol) y
 * que ademas no esta en el PATH con el que arranca el Programador de tareas. Medido: el
 * wrapper fallaba con «no se reconoce como un comando interno o externo» => las DOS tareas
 * quedaban registradas y **no ejecutaban nada**. Ahora se invoca **node por ruta absoluta**
 * (`process.execPath`, el mismo interprete con el que se instala) sobre el runner: cero
 * dependencia de pnpm/PATH. `exit /b %ERRORLEVEL%` propaga el codigo (3 = hubo aviso).
 */
function writeCmdWrapper(wrapper, runnerCommand, runnerPath = join(ROOT, "scripts", "window-forward-runner.mjs")) {
  const content = cmdWrapperContent({
    root: ROOT,
    node: process.execPath,
    runner: runnerPath,
    command: runnerCommand,
  });
  mkdirSync(dirname(wrapper), { recursive: true });
  writeFileSync(wrapper, content, "utf8");
  return wrapper;
}

function writeTaskWrapper() {
  return writeCmdWrapper(taskWrapperPath(), "run-day");
}

/** v2.88.142: wrapper de la tarea del vigía (independiente del stack dev). */
function writeWatchWrapper() {
  return writeCmdWrapper(watchWrapperPath(), "watch");
}

/** V2.88.158: wrapper de la ingesta previa (encola barras desfasadas en el API). */
function writeBarsWrapper() {
  return writeCmdWrapper(barsWrapperPath(), "sync-bars");
}

/** Supervisor del stack: solo comprueba `/api/health/ready`; no arranca `pnpm dev`. */
function writeStackWrapper(kind) {
  return writeCmdWrapper(
    stackWrapperPath(kind),
    "--no-start --wait-seconds 300",
    join(ROOT, "scripts", "window-stack-ready.mjs"),
  );
}

/**
 * v2.88.142 — verificacion END-TO-END del wrapper ANTES de registrar la tarea.
 *
 * El `.140` registraba la tarea y daba por buena la cadencia mirando solo
 * `schtasks /query` (Estado: Listo): «Listo» dice que el Programador la acepto, NO que
 * el comando exista. Aqui se escribe un wrapper **temporal** con la MISMA forma
 * (`node` absoluto + runner + `status`, que es read-only y barato), se ejecuta con
 * `cmd /c` y se exige exit 0; si falla, NO se registra ninguna tarea (fail-closed).
 */
function verifyWrapperShape() {
  const probe = join(ROOT, RUNS_DIR, "window-task-probe.cmd");
  writeCmdWrapper(probe, "status");
  try {
    const res = spawnSync("cmd", ["/c", probe], {
      cwd: ROOT,
      encoding: "utf8",
      timeout: 120_000,
    });
    if (res.error) {
      logError(SCOPE, `no se pudo ejecutar el wrapper de prueba: ${res.error.message}`);
      return false;
    }
    if (res.status !== 0) {
      const detail = (res.stderr || res.stdout || "")
        .trim()
        .split(/\r?\n/)
        .slice(-4)
        .join(" | ");
      logError(
        SCOPE,
        `el wrapper de la tarea NO se ejecuta (exit ${res.status})${detail ? `: ${detail}` : ""}`,
      );
      return false;
    }
    logInfo(SCOPE, "wrapper verificado end-to-end (node absoluto + runner, exit 0)");
    return true;
  } finally {
    try {
      rmSync(probe, { force: true });
    } catch {
      /* la sonda es efimera: si no se puede borrar, no invalida la verificacion */
    }
  }
}

/**
 * `2.11.144` — registro por **XML** (no `/tr`): `schtasks /create` no expone
 * `StartWhenAvailable`; solo el XML lo lleva. Ver `taskXml` en el lib para las
 * decisiones declaradas (2026-11-09: bateria que ya no bloquea y `WakeToRun=true`).
 */
function schtasksCreateCommand(name, xmlPath) {
  return `schtasks /create /tn "${name}" /xml "${xmlPath}" /f`;
}

/**
 * `2.11.144` — verifica DESPUES de registrar que la tarea quedo **de verdad** con
 * `StartWhenAvailable = true`, leyendo el XML que devuelve el Programador.
 *
 * Mismo criterio que la sonda del wrapper en el `.142`: no basta con que `schtasks`
 * diga «Listo»; hay que leer lo registrado. Si no casa, se **desregistra** la tarea
 * (fail-closed: mejor ninguna tarea que una que se declara y no lo es).
 */
function verifyTaskXml(name) {
  const result = spawnSync(`schtasks /query /tn "${name}" /xml ONE`, [], {
    shell: true,
    encoding: "utf8",
  });
  const xml = String(result.stdout ?? "");
  if (result.status === 0 && xml.includes(START_WHEN_AVAILABLE_MARKER)) {
    logInfo(
      SCOPE,
      `tarea "${name}" verificada: StartWhenAvailable = true (leido del registro)`,
    );
    return true;
  }
  logError(
    SCOPE,
    `la tarea "${name}" NO quedo con StartWhenAvailable = true — se desregistra (fail-closed)`,
  );
  spawnSync(`schtasks /delete /tn "${name}" /f`, [], { shell: true, encoding: "utf8" });
  return false;
}

/** Registra una tarea diaria y devuelve `true` si `schtasks` salio bien Y se verifico. */
function registerTask(name, time, wrapper, description) {
  const xmlPath = wrapper.replace(/\.cmd$/i, ".xml");
  let xml;
  try {
    xml = taskXml({
      name,
      time,
      wrapper,
      description:
        description ??
        ("Bolsa V1 · cadencia de la ventana PAPER (freeze + preflight + run-day). " +
          "StartWhenAvailable=true: si el equipo estaba dormido, la corrida se recupera al despertar."),
    });
  } catch (error) {
    logError(
      SCOPE,
      `no se pudo construir el XML de la tarea "${name}": ${error.message}`,
    );
    return false;
  }
  // El Programador exige XML en UTF-16 con BOM; se conserva en el directorio de
  // corridas para que el registro sea AUDITABLE (no un flag opaco en el registro).
  writeFileSync(xmlPath, `\ufeff${xml}`, "utf16le");
  logInfo(SCOPE, `XML de la tarea "${name}" escrito en ${xmlPath}`);
  const command = schtasksCreateCommand(name, xmlPath);
  logInfo(SCOPE, `registrando tarea diaria "${name}" a las ${time}...`);
  const result = spawnSync(command, [], {
    shell: true,
    encoding: "utf8",
    stdio: "inherit",
  });
  if (result.status !== 0) {
    logError(
      SCOPE,
      "schtasks devolvio error; revisa permisos (terminal como administrador).",
    );
    return false;
  }
  if (!verifyTaskXml(name)) return false;
  logInfo(SCOPE, `tarea "${name}" registrada.`);
  logInfo(
    SCOPE,
    `consulta/elimina: schtasks /query /tn "${name}" · schtasks /delete /tn "${name}" /f`,
  );
  return true;
}

function cmdTaskInstall(flags) {
  if (process.platform !== "win32") {
    logInfo(
      SCOPE,
      "task:install solo aplica a Windows (schtasks). En otro SO usa cron/systemd-timer.",
    );
    return 0;
  }
  const time = flags.at || DEFAULT_TASK_TIME;
  const watchTime = flags.watchAt || DEFAULT_WATCH_TIME;
  const barsTime = flags.barsAt || DEFAULT_BARS_TIME;
  const stackTime = flags.stackAt || DEFAULT_STACK_TIME;
  const stackLateTime = flags.stackLateAt || DEFAULT_STACK_LATE_TIME;
  const installWatch = !flags.noWatch;
  const installBars = !flags.noBars;
  const installStack = !flags.noStack;
  if (flags.dryRun) {
    const plans = [];
    if (installStack) {
      plans.push([STACK_TASK_NAME, stackTime, stackWrapperPath("stack")]);
      plans.push([STACK_LATE_TASK_NAME, stackLateTime, stackWrapperPath("stack-late")]);
    }
    if (installBars) plans.push([BARS_TASK_NAME, barsTime, barsWrapperPath()]);
    plans.push([TASK_NAME, time, taskWrapperPath()]);
    if (installWatch) plans.push([WATCH_TASK_NAME, watchTime, watchWrapperPath()]);
    for (const [name, at, wrapper] of plans) {
      const xmlPath = wrapper.replace(/\.cmd$/i, ".xml");
      logInfo(
        SCOPE,
        `--dry-run · ${name} ${at} · schtasks /create /tn "${name}" /xml "${xmlPath}" /f`,
      );
      logInfo(
        SCOPE,
        `--dry-run · ${name} · StartWhenAvailable=true · DisallowStartIfOnBatteries=false · WakeToRun=true`,
      );
    }
    return 0;
  }
  const wrapper = writeTaskWrapper();
  logInfo(SCOPE, `wrapper de la tarea escrito en ${wrapper}`);
  // v2.88.142 — fail-closed: si el wrapper NO se ejecuta, no se registra nada.
  if (!verifyWrapperShape()) return 1;
  // 2026-11-09: el supervisor del stack se registra ANTES de la ingesta. Si no se puede
  // registrar, no se sigue: el objetivo es que a las 17:40 el API este arriba.
  if (installStack) {
    for (const [name, at, kind] of [
      [STACK_TASK_NAME, stackTime, "stack"],
      [STACK_LATE_TASK_NAME, stackLateTime, "stack-late"],
    ]) {
      const stackWrapper = writeStackWrapper(kind);
      logInfo(SCOPE, `wrapper del supervisor escrito en ${stackWrapper}`);
      const ok = registerTask(
        name,
        at,
        stackWrapper,
        "Bolsa V1 · supervisor del stack antes de la ventana PAPER: comprueba " +
          "/api/health/ready. No arranca el stack: hay que tener el lanzador y la APP en marcha. StartWhenAvailable=true.",
      );
      if (!ok) return 1;
    }
  }
  // V2.88.158: la ingesta va ANTES del run-day (17:40 < 18:30). Se registra primero y, si
  // falla, no se registra el run-day: una cadencia que mide sin barras produce 0 ciclos.
  if (installBars) {
    const barsWrapper = writeBarsWrapper();
    logInfo(SCOPE, `wrapper de la ingesta escrito en ${barsWrapper}`);
    const barsOk = registerTask(
      BARS_TASK_NAME,
      barsTime,
      barsWrapper,
      "Bolsa V1 · ingesta previa de la ventana PAPER: encola las diarias desfasadas en el API " +
        "para que el worker de auto-sync las drene antes del run-day (sin barras el forward " +
        "mide con 0 fills). StartWhenAvailable=true.",
    );
    if (!barsOk) return 1;
  }
  if (!registerTask(TASK_NAME, time, wrapper)) return 1;
  if (!installWatch) return 0;

  // v2.88.142: el vigía tiene su PROPIA tarea diaria (20:20), de modo que avisa aunque el
  // equipo/stack no esté levantado a la hora del run-day.
  const watchWrapper = writeWatchWrapper();
  logInfo(SCOPE, `wrapper del vigia escrito en ${watchWrapper}`);
  return registerTask(WATCH_TASK_NAME, watchTime, watchWrapper) ? 0 : 1;
}

function cmdTaskRemove(flags) {
  if (process.platform !== "win32") {
    logInfo(SCOPE, "task:remove solo aplica a Windows (schtasks).");
    return 0;
  }
  let ok = true;
  for (const name of [
    STACK_TASK_NAME,
    STACK_BARS_TASK_NAME,
    STACK_LATE_TASK_NAME,
    BARS_TASK_NAME,
    TASK_NAME,
    WATCH_TASK_NAME,
  ]) {
    const command = `schtasks /delete /tn "${name}" /f`;
    if (flags.dryRun) {
      console.log(command);
      continue;
    }
    const result = spawnSync(command, [], {
      shell: true,
      encoding: "utf8",
      stdio: "inherit",
    });
    if (result.status !== 0) {
      logError(SCOPE, `no se pudo eliminar la tarea "${name}".`);
      ok = false;
      continue;
    }
    logInfo(SCOPE, `tarea "${name}" eliminada.`);
  }
  return ok ? 0 : 1;
}

// ---------------------------------------------------------------------------
// Main
// ---------------------------------------------------------------------------

async function main() {
  loadEnvFile();
  const { command, flags, unknown } = parseArgs(process.argv.slice(2));
  const unsafeOverride =
    flags.unsafeOverride || process.env.WINDOW_UNSAFE_CONFIG_OVERRIDE === "1";
  const config = windowConfig(process.env, { unsafeOverride });

  if (flags.help || command === "help") {
    printHelp();
    return 0;
  }
  if (unknown.length > 0) {
    logWarn(SCOPE, `flags desconocidos ignorados: ${unknown.join(", ")}`);
  }
  if (config.configMode === "UNSAFE") {
    logWarn(
      SCOPE,
      `CONFIG_OVERRIDE = UNSAFE: la config certificada NO aplica ` +
        `(overrides: ${config.configOverrides.join(", ") || "ninguno"}); el gate de estos dias no es valido`,
    );
  }

  switch (command) {
    case "preflight":
      return cmdPreflight(config, flags);
    case "run-day":
      return cmdRunDay(config, flags);
    case "status":
      return cmdStatus();
    case "evidence":
      return cmdEvidence(config, flags);
    case "unlock":
      return cmdUnlock(flags);
    case "sync-bars":
      return cmdSyncBars(flags);
    case "watch":
      return cmdWatch(flags);
    case "task:install":
      return cmdTaskInstall(flags);
    case "task:remove":
      return cmdTaskRemove(flags);
    default:
      logError(SCOPE, `comando desconocido: ${command}`);
      printHelp();
      return 1;
  }
}

main()
  .then((code) => {
    process.exit(code ?? 0);
  })
  .catch((error) => {
    logError(
      SCOPE,
      error instanceof Error ? (error.stack ?? error.message) : String(error),
    );
    process.exit(1);
  });
