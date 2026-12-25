/**
 * Cache de migraciones Alembic.
 * El skip exige: mismo árbol de versions/, misma identidad de DATABASE_URL
 * y revisión viva igual al head esperado. Un restore o un cambio de BD no
 * puede saltarse un upgrade necesario.
 */

import { createHash } from 'node:crypto';
import {
  existsSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  writeFileSync,
} from 'node:fs';
import { join } from 'node:path';
import { ROOT } from './logger.mjs';
import { databaseIdentity } from './database-target.mjs';

const CACHE_DIR = join(ROOT, '.cache');
const STAMP_PATH = join(CACHE_DIR, 'alembic-migrate-stamp.json');
const MIGRATIONS_DIR = join(ROOT, 'packages', 'py', 'infrastructure', 'alembic', 'versions');

export function migrationsFingerprint(dir = MIGRATIONS_DIR) {
  if (!existsSync(dir)) return 'missing';
  const names = readdirSync(dir).filter((name) => name.endsWith('.py'));
  names.sort();
  const hash = createHash('sha1');
  hash.update(names.join('\n'));
  for (const name of names) {
    hash.update(name);
    hash.update(readFileSync(join(dir, name)));
  }
  return hash.digest('hex');
}

export function expectedAlembicHead(dir = MIGRATIONS_DIR) {
  if (!existsSync(dir)) return '';
  const downs = new Set();
  const revs = [];
  for (const name of readdirSync(dir).filter((item) => item.endsWith('.py'))) {
    const text = readFileSync(join(dir, name), 'utf8');
    const rev = text.match(/^revision\s*=\s*["']([^"']+)["']/m);
    const down = text.match(/^down_revision\s*=\s*["']([^"']+)["']/m);
    if (rev) revs.push(rev[1]);
    if (down) downs.add(down[1]);
  }
  const heads = revs.filter((rev) => !downs.has(rev));
  return heads.length === 1 ? heads[0] : '';
}

export function shouldSkipMigrateDeploy(options = {}) {
  const fp = migrationsFingerprint();
  const db = options.databaseIdentity ?? databaseIdentity();
  const live = String(options.liveRevision ?? '').trim();
  const expected = String(options.expectedHead ?? expectedAlembicHead()).trim();
  if (!existsSync(STAMP_PATH)) return { skip: false, fp, db, live, expected };
  if (!live || !expected || live !== expected) {
    return { skip: false, fp, db, live, expected };
  }
  try {
    const prev = JSON.parse(readFileSync(STAMP_PATH, 'utf8'));
    if (prev && prev.fp === fp && prev.db === db && prev.revision === live) {
      return { skip: true, fp, db, live, expected };
    }
  } catch {
    // ignore corrupt stamp
  }
  return { skip: false, fp, db, live, expected };
}

export function writeMigrateStamp(fp, extra = {}) {
  mkdirSync(CACHE_DIR, { recursive: true });
  writeFileSync(
    STAMP_PATH,
    JSON.stringify(
      {
        fp,
        db: extra.db ?? databaseIdentity(),
        revision: extra.revision ?? extra.live ?? '',
        at: new Date().toISOString(),
      },
      null,
      2,
    ),
    'utf8',
  );
}
