/**
 * Destino efectivo de DATABASE_URL para db-ensure / migraciones.
 * Fail-closed: un host remoto no se migra en silencio.
 */

const LOCAL_HOSTS = new Set([
  'localhost',
  '127.0.0.1',
  '::1',
  '0.0.0.0',
  'host.docker.internal',
  'bolsa-postgres',
]);

export function parseDatabaseUrl(raw = process.env.DATABASE_URL ?? '') {
  const value = String(raw || '').trim();
  if (!value) return { ok: false, reason: 'DATABASE_URL ausente', host: '', database: '' };
  try {
    const normalized = value.replace(/^postgresql\+psycopg:/i, 'postgresql:');
    const url = new URL(normalized);
    const host = (url.hostname || '').toLowerCase();
    const database = decodeURIComponent((url.pathname || '').replace(/^\//, '').split('/')[0] || '');
    return { ok: true, host, database, href: value };
  } catch {
    return { ok: false, reason: 'DATABASE_URL no parseable', host: '', database: '' };
  }
}

export function isLocalDatabaseHost(host) {
  return LOCAL_HOSTS.has(String(host || '').toLowerCase());
}

export function assertLocalDatabaseTarget(options = {}) {
  const allowRemote =
    options.allowRemote === true ||
    String(process.env.BOLSA_ALLOW_REMOTE_DB || '').trim() === '1';
  const parsed = parseDatabaseUrl(options.databaseUrl ?? process.env.DATABASE_URL);
  if (!parsed.ok) {
    return parsed;
  }
  if (!isLocalDatabaseHost(parsed.host) && !allowRemote) {
    return {
      ok: false,
      reason:
        `DATABASE_URL apunta a host remoto (${parsed.host}). ` +
        'db-ensure no migra destinos remotos. Usa BOLSA_ALLOW_REMOTE_DB=1 solo si es deliberado.',
      host: parsed.host,
      database: parsed.database,
    };
  }
  return parsed;
}

export function databaseIdentity(options = {}) {
  const parsed = parseDatabaseUrl(options.databaseUrl ?? process.env.DATABASE_URL);
  if (!parsed.ok) return 'missing-database-url';
  return `${parsed.host}/${parsed.database}`;
}
