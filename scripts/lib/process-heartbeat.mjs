/**
 * Lectura de latidos de scheduler/cola escritos por los workers Python.
 * El lanzador Node marca ready solo si esos procesos están vivos.
 */

import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { ROOT } from './logger.mjs';

export const HEARTBEAT_TTL_MS = 20_000;

export function heartbeatDir() {
  const override = String(process.env.BOLSA_PROCESS_HEARTBEAT_DIR || '').trim();
  return override || join(ROOT, 'logs', 'agent');
}

export function heartbeatPath(role) {
  const safe = String(role).replace(/[^a-zA-Z0-9_-]/g, '_');
  return join(heartbeatDir(), `${safe}-heartbeat.json`);
}

export function readProcessHeartbeat(role) {
  const path = heartbeatPath(role);
  if (!existsSync(path)) return null;
  try {
    const data = JSON.parse(readFileSync(path, 'utf8'));
    return data && typeof data === 'object' ? data : null;
  } catch {
    return null;
  }
}

export function heartbeatAgeMs(payload) {
  if (!payload || typeof payload.at !== 'string' || !payload.at.trim()) return null;
  const at = Date.parse(payload.at);
  if (!Number.isFinite(at)) return null;
  return Math.max(0, Date.now() - at);
}

export function heartbeatIsFresh(payload, ttlMs = HEARTBEAT_TTL_MS) {
  const age = heartbeatAgeMs(payload);
  return age !== null && age <= ttlMs;
}

export function workersAlive(options = {}) {
  const scheduler = readProcessHeartbeat('scheduler');
  const queue = readProcessHeartbeat('queue');
  const schedulerAlive = heartbeatIsFresh(scheduler, options.ttlMs);
  const queueAlive = heartbeatIsFresh(queue, options.ttlMs);
  return {
    schedulerAlive,
    queueAlive,
    scheduler,
    queue,
    ok: schedulerAlive && queueAlive,
  };
}

export async function waitForProcessHeartbeats(options = {}) {
  const maxWaitMs = options.maxWaitMs ?? 60_000;
  const intervalMs = options.intervalMs ?? 400;
  const log = options.log ?? (() => {});
  const started = Date.now();
  log('Esperando latidos de scheduler y cola...');
  while (Date.now() - started < maxWaitMs) {
    const state = workersAlive();
    if (state.ok) {
      log(`Workers vivos en ${Date.now() - started}ms`);
      return { ok: true, elapsedMs: Date.now() - started, ...state };
    }
    await new Promise((resolve) => setTimeout(resolve, intervalMs));
  }
  return {
    ok: false,
    elapsedMs: Date.now() - started,
    ...workersAlive(),
    error: 'workers heartbeat timeout',
  };
}
