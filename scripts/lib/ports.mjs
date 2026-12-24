import { execSync } from 'node:child_process';
import { ROOT } from './logger.mjs';

/**
 * PIDs en LISTEN sobre un puerto TCP (puede haber varios en Windows).
 * En Windows usa solo `netstat` (rápido). PowerShell Get-NetTCPConnection
 * añadía ~1s por puerto y dominaba el arranque F5 (~3s).
 * @param {number} port
 * @returns {number[]}
 */
export function getListenerPids(port) {
  const pids = new Set();

  if (process.platform === 'win32') {
    try {
      const out = execSync(`netstat -ano -p tcp`, { encoding: 'utf8' });
      const needle = `:${port}`;
      for (const line of out.split(/\r?\n/)) {
        if (!line.includes('LISTENING')) continue;
        const parts = line.trim().split(/\s+/);
        const local = parts[1] ?? '';
        // :5173 o 0.0.0.0:5173 / [::]:5173
        if (!local.endsWith(needle)) continue;
        // Evitar falsos positivos (:51730)
        const idx = local.lastIndexOf(':');
        if (idx < 0 || Number(local.slice(idx + 1)) !== port) continue;
        const pid = Number(parts[parts.length - 1]);
        if (Number.isFinite(pid) && pid > 0) pids.add(pid);
      }
    } catch {
      // Puerto libre o comando sin resultados.
    }
  } else {
    try {
      const out = execSync(`lsof -ti tcp:${port} -sTCP:LISTEN`, { encoding: 'utf8' });
      for (const line of out.split('\n')) {
        const pid = Number(line.trim());
        if (Number.isFinite(pid) && pid > 0) pids.add(pid);
      }
    } catch {
      // Puerto libre o comando sin resultados.
    }
  }

  return [...pids];
}

/** @param {number} port @returns {number | null} */
export function getListenerPid(port) {
  return getListenerPids(port)[0] ?? null;
}

/** @param {number} ms */
function sleep(ms) {
  Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);
}

const STACK_ROLE_RE =
  /run-dev|run_dev\.py|uvicorn|vite|scheduler_worker|queue_poll_worker|arq_worker|xtb-bridge|bolsa_api|dev-api-python|dev-queue|dev-arq/i;

/** @param {string} value */
export function normalizePathText(value) {
  return String(value || '')
    .replace(/\\/g, '/')
    .replace(/\/+$/, '')
    .toLowerCase();
}

const REPO_ROOT_NORMALIZED = normalizePathText(ROOT);

/**
 * True si la ruta del repo aparece con frontera de directorio.
 * `...\Bolsa_V1` no coincide con `...\Bolsa_V1_old`.
 * @param {string} text
 * @param {string} [repoRoot]
 */
export function textContainsRepoRoot(text, repoRoot = REPO_ROOT_NORMALIZED) {
  const haystack = normalizePathText(text);
  const needle = normalizePathText(repoRoot);
  if (!haystack || !needle) return false;
  let start = 0;
  while (start <= haystack.length) {
    const idx = haystack.indexOf(needle, start);
    if (idx < 0) return false;
    const beforeOk = idx === 0 || [' ', '"', "'", '='].includes(haystack[idx - 1]);
    const after = idx + needle.length;
    const afterOk = after >= haystack.length || ['/', ' ', '"', "'"].includes(haystack[after]);
    if (beforeOk && afterOk) return true;
    start = idx + 1;
  }
  return false;
}

/**
 * Identidad de línea de comandos: debe incluir la ruta de ESTE repo y un rol del stack.
 * Un argumento que solo contenga "bolsa" no basta.
 * @param {string} command
 * @param {string} [repoRoot]
 */
export function commandBelongsToRepo(command, repoRoot = REPO_ROOT_NORMALIZED) {
  const cmd = normalizePathText(command);
  const root = normalizePathText(repoRoot);
  if (!cmd || !root) return false;
  if (!textContainsRepoRoot(cmd, root)) return false;
  return STACK_ROLE_RE.test(cmd);
}

/** @param {number} pid @returns {string} */
function processCommandLine(pid) {
  try {
    if (process.platform === 'win32') {
      const out = execSync(
        `powershell -NoProfile -Command "(Get-CimInstance Win32_Process -Filter \\"ProcessId=${pid}\\").CommandLine"`,
        { encoding: 'utf8' },
      );
      return String(out || '').trim();
    }
    return execSync(`ps -p ${pid} -o args=`, { encoding: 'utf8' }).trim();
  } catch {
    return '';
  }
}

/** @param {number} pid @returns {number | null} */
function processParentPid(pid) {
  try {
    if (process.platform === 'win32') {
      const out = execSync(
        `powershell -NoProfile -Command "(Get-CimInstance Win32_Process -Filter \\"ProcessId=${pid}\\").ParentProcessId"`,
        { encoding: 'utf8' },
      );
      const value = Number(String(out || '').trim());
      return Number.isFinite(value) && value > 0 ? value : null;
    }
    const out = execSync(`ps -p ${pid} -o ppid=`, { encoding: 'utf8' }).trim();
    const value = Number(out);
    return Number.isFinite(value) && value > 0 ? value : null;
  } catch {
    return null;
  }
}

/**
 * Hijo conocido: la cadena de padres llega a un run-dev.mjs de este repo.
 * @param {number} pid
 */
export function parentChainBelongsToRepo(pid) {
  let current = processParentPid(pid);
  const seen = new Set([pid]);
  for (let depth = 0; depth < 12 && current; depth += 1) {
    if (seen.has(current)) return false;
    seen.add(current);
    const cmd = processCommandLine(current);
    if (commandBelongsToRepo(cmd) && /run-dev\.mjs/i.test(cmd)) {
      return true;
    }
    current = processParentPid(current);
  }
  return false;
}

/** @param {number} pid @returns {boolean} */
export function isBolsaListener(pid) {
  const cmd = processCommandLine(pid);
  if (commandBelongsToRepo(cmd)) return true;
  return parentChainBelongsToRepo(pid);
}

/** @param {number} pid @returns {boolean} */
function killPid(pid) {
  if (pid === process.pid) return false;
  if (!isBolsaListener(pid)) {
    console.warn(
      `[ports] PID ${pid} escucha pero no acredita identidad de este repo; no se mata. cmd=${processCommandLine(pid) || '(desconocido)'}`,
    );
    return false;
  }

  try {
    if (process.platform === 'win32') {
      try {
        execSync(`taskkill /PID ${pid} /F /T`, { stdio: 'ignore' });
        return true;
      } catch {
        try {
          execSync(
            `powershell -NoProfile -Command "Stop-Process -Id ${pid} -Force -ErrorAction SilentlyContinue"`,
            { stdio: 'ignore' },
          );
          return true;
        } catch {
          return false;
        }
      }
    }

    process.kill(pid, 'SIGTERM');
    return true;
  } catch {
    return false;
  }
}

/**
 * Libera un puerto matando todos los procesos en LISTEN.
 * @param {number} port
 * @returns {boolean} true si se terminó al menos un proceso
 */
export function freePort(port) {
  let killed = false;

  for (const pid of getListenerPids(port)) {
    if (killPid(pid)) killed = true;
  }

  return killed;
}

/**
 * Intenta liberar el puerto varias veces antes de arrancar un servidor.
 * @param {number} port
 * @param {{ attempts?: number, label?: string }} [options]
 * @returns {boolean} true si el puerto quedó libre
 */
export function ensurePortFree(port, options = {}) {
  const { attempts = 3, label = 'ports' } = options;

  for (let attempt = 1; attempt <= attempts; attempt += 1) {
    const pids = getListenerPids(port);
    if (pids.length === 0) {
      return true;
    }

    for (const pid of pids) {
      killPid(pid);
    }

    if (attempt < attempts) {
      sleep(400);
    }
  }

  const remaining = getListenerPids(port);
  if (remaining.length > 0) {
    console.warn(
      `[${label}] Puerto ${port} sigue ocupado por PID(s): ${remaining.join(', ')}`,
    );
    console.warn(
      `[${label}] Detén sesiones de depuración anteriores (Bolsa: API Python) y vuelve a arrancar.`,
    );
    return false;
  }

  return true;
}
