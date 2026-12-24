/**
 * Identidad de listeners: no matar procesos ajenos a este repo.
 * Ejecutar: node --test scripts/lib/ports.test.mjs
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import { ROOT } from './logger.mjs';
import { commandBelongsToRepo } from './ports.mjs';

test('commandBelongsToRepo: acepta run-dev de este repo', () => {
  const cmd = `node ${ROOT}\\scripts\\run-dev.mjs`;
  assert.equal(commandBelongsToRepo(cmd, ROOT), true);
});

test('commandBelongsToRepo: rechaza un proceso cuyo argumento solo contiene bolsa', () => {
  assert.equal(commandBelongsToRepo('C:\\Tools\\other.exe --name bolsa', ROOT), false);
});

test('commandBelongsToRepo: rechaza uvicorn de otro directorio', () => {
  assert.equal(
    commandBelongsToRepo('C:\\otra\\venv\\python.exe -m uvicorn bolsa_api.main:app', ROOT),
    false,
  );
});

test('commandBelongsToRepo: acepta uvicorn cuya ruta incluye este repo', () => {
  const cmd = `${ROOT}\\apps\\api-python\\.venv\\Scripts\\python.exe -m uvicorn bolsa_api.main:app`;
  assert.equal(commandBelongsToRepo(cmd, ROOT), true);
});

test('commandBelongsToRepo: rechaza una ruta hermana Bolsa_V1_old', () => {
  const root = String(ROOT).replace(/[\\/]+$/, '');
  const cmd = `node ${root}_old\\scripts\\run-dev.mjs`;
  assert.equal(commandBelongsToRepo(cmd, root), false);
});

test('commandBelongsToRepo: rechaza un comando de este repo sin rol del stack', () => {
  const cmd = `node ${ROOT}\\scripts\\backup.mjs`;
  assert.equal(commandBelongsToRepo(cmd, ROOT), false);
});
