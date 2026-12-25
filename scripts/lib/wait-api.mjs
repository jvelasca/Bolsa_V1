import http from 'node:http';

/**
 * Espera a que /api/health/ready responda 200 con status=ready.
 * /api/health puede devolver 200 con status=degraded; eso NO cuenta como listo.
 * @param {{ port?: number, maxWaitMs?: number, intervalMs?: number, log?: (msg: string) => void }} [options]
 */
export async function waitForApi(options = {}) {
  const port = options.port ?? Number(process.env.API_PYTHON_PORT ?? 8000);
  const maxWaitMs = options.maxWaitMs ?? 90_000;
  const intervalMs = options.intervalMs ?? 400;
  const log = options.log ?? (() => {});
  const healthUrl = `http://127.0.0.1:${port}/api/health/ready`;

  function pingReady() {
    return new Promise((resolve) => {
      const req = http.get(healthUrl, (res) => {
        const chunks = [];
        res.on('data', (chunk) => chunks.push(chunk));
        res.on('end', () => {
          if (res.statusCode !== 200) {
            resolve(false);
            return;
          }
          try {
            const body = JSON.parse(Buffer.concat(chunks).toString('utf8'));
            resolve(body && body.status === 'ready');
          } catch {
            resolve(false);
          }
        });
      });
      req.on('error', () => resolve(false));
      req.setTimeout(1500, () => {
        req.destroy();
        resolve(false);
      });
    });
  }

  function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  const started = Date.now();
  log(`Esperando API ready en ${healthUrl} (max ${Math.round(maxWaitMs / 1000)}s)...`);

  while (Date.now() - started < maxWaitMs) {
    if (await pingReady()) {
      const elapsed = Date.now() - started;
      log(`API ready en ${elapsed}ms`);
      return { ok: true, elapsedMs: elapsed, url: healthUrl };
    }
    await sleep(intervalMs);
  }

  return {
    ok: false,
    elapsedMs: Date.now() - started,
    url: healthUrl,
    error: 'API timeout',
  };
}
