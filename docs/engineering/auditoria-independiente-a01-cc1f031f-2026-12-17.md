# Auditoría independiente de A-01 sobre `cc1f031f`

**Fecha:** 2026-12-17  
**Naturaleza:** auditoría de solo lectura con re-ejecución aislada fuera del árbol rastreado y consulta remota de solo lectura a GitHub. No se realizaron cambios en GitHub ni en las campañas de evidencia.  
**Sujeto auditado:** `HEAD = cc1f031facc8e745f94fd2cb8e329568789f0197`, rama `feat/dia-d-por-valor-simulador`.  
**Ámbito:** requisito A-01 (identidad canónica transversal AUTO y aislamiento PostgreSQL de la auditoría), contraste con el CI remoto del HEAD, integridad de las 273 entradas de los manifiestos de campañas y revisión adversarial de las guardas de aislamiento.

**Resultado global:** **PASS técnico independiente de A-01 sobre `cc1f031f`, como candidato y SIN cierre aplicado.** Se verifican: identidad del sujeto, CI remoto del HEAD, 273/273 hashes de campañas, 18/18 ficheros de la campaña A-01 publicados, suites PostgreSQL aislada (3/3) y A-01 completa (55/55) sin skips, CLI `--db` idempotente y fail-closed, y rechazos de configuraciones no aisladas. Se registra **un hallazgo de endurecimiento no bloqueante** (`H-A01-ISO-01`): parámetros de query de la URL pueden sobrescribir el destino/credenciales declarados y provocar creación de engine/conexión antes de la verificación de destino, aunque la sesión se fuerza read-only y el callback de auditoría queda bloqueado fail-closed.

La gobernanza permanece sin cambios: matriz maestra `0/65`, Gate 0 PIT histórico `BLOCKED`, PR #132 no aprobada, Ruta B no autorizada, AUTO/PAPER no autorizado, workers `OFF`, dinero real no autorizado.

---

## 1. Sujeto, atribución y CI remoto

### 1.1 Identidad local y remota

- `git rev-parse HEAD` = `cc1f031facc8e745f94fd2cb8e329568789f0197`.
- Rama activa: `feat/dia-d-por-valor-simulador`.
- `main` = `04796120dc9148faea3963c9b0f295ce0d3a6d8b`; es ancestro del HEAD; `git rev-list --left-right --count main...HEAD` = `0 23` (23 por delante, 0 por detrás).
- Árbol rastreado limpio: `git status --porcelain` vacío al inicio y al final de las verificaciones.
- `git ls-remote origin refs/heads/feat/dia-d-por-valor-simulador refs/heads/main` devuelve exactamente `cc1f031f...` y `04796120...`.
- Sin etiqueta de release apuntando al HEAD (`git tag --points-at HEAD` vacío).
- PR #132 continúa abierta, con `headRefName = feat/dia-d-por-valor-simulador-funcional`, `headRefOid = 41532bd1d48a99bd4ac3d5a82ebadc8826f12094` y base `main`; no es esta rama ni este HEAD.

### 1.2 Ejecuciones de GitHub Actions

Consultadas con `gh` en modo lectura:

| Workflow | Ejecución | `headSha` | Resultado |
|---|---:|---|---|
| Python CI | `50008634632` | `cc1f031f...` | PASS, 6/6 jobs |
| Optimize lab | `50008634714` | `cc1f031f...` | PASS |
| Fase 2 scientific | `50008634785` | `cc1f031f...` | PASS |
| Frontend CI | última `50001900364` sobre `f75e6b99...` | `f75e6b99...` | No ejecutado sobre `cc1f031f`; no se considera certificación frontend de este HEAD |

Jobs de Python CI `50008634632` (todos `success`): `quality`, `a01-audit-pg`, `auto-v2-durable-pg`, `grammar-discovery-pg`, `lifecycle-pg`, `paper-forward-pg`.

Logs revisados:

- `quality` (job `154152307871`): `ruff resuelto: ruff 0.16.2`, `All checks passed!`; `Contracts: 4 kept, 0 broken.` (import-linter); `Success: no issues found in 666 source files` (mypy); pytest `7582 passed, 98 skipped` (los skips son los esperados del job offline sin PostgreSQL; los jobs PG tienen guardas anti-skip propias).
- `a01-audit-pg` (job `154152308239`): migración Alembic previa sobre la base aislada `bolsa_v1_audit_a01`; `3 passed in 1.71s` en `test_auto_identity_audit_pg.py`; `55 passed in 13.22s` en la suite A-01 completa; sin skips; pasos `Fail on skipped` ejecutados en verde.

### 1.3 Integridad de la campaña de evidencia

Se recalcularon los SHA-256 declarados en los 8 manifiestos `validation_campaigns/*/hashes.sha256`:

| Campaña | Entradas | Recalculadas OK | Discrepancias |
|---|---:|---:|---:|
| `auto-gap-2026-12-16` | 4 | 4 | 0 |
| `auto-rev-2026-12-16-001` | 80 | 80 | 0 |
| `auto-rev-2026-12-16-002` | 81 | 81 | 0 |
| `auto-wave1-2026-12-16` | 37 | 37 | 0 |
| `auto-wave1-a01-pg-2026-12-17` | 9 | 9 | 0 |
| `auto-wave1-a01-pg-remediacion-2026-12-17` | 18 | 18 | 0 |
| `auto-wave1-remediacion-2026-12-16` | 19 | 19 | 0 |
| `auto-wave1-remediacion-f1f3-2026-12-16` | 25 | 25 | 0 |
| **Total** | **273** | **273** | **0** |

Notas de verificación:

- Las cuatro entradas de `auto-gap-2026-12-16` están declaradas con rutas relativas a la raíz del repositorio (incluye `docs/engineering/auditoria-brecha-auto-2026-12-16.md`); las demás usan rutas relativas al directorio de campaña. Resueltas correctamente en ambos casos: 4/4 OK.
- No hay ficheros declarados faltantes ni ficheros no declarados dentro de las campañas (salvo el propio `hashes.sha256`).
- Campaña A-01 `auto-wave1-a01-pg-remediacion-2026-12-17`: 18/18 hashes locales coinciden con el manifiesto. Las 18 rutas existen en GitHub en `ref=cc1f031f` (18/18 respuesta de fichero en Contents API) y el blob SHA remoto coincide con el blob Git local (`git hash-object`) en 18/18 casos; por tanto el contenido remoto es byte-idéntico al local y los SHA-256 del manifiesto aplican al contenido publicado.
- Precisión de transparencia: 6 de los 18 ficheros (los logs de pytest/CLI) son UTF-16 LE con BOM; la Contents API de GitHub devuelve el `.content` recodificado a UTF-8 con BOM, por lo que hashear directamente ese `.content` no reproduce el SHA-256 del manifiesto. La comprobación criptográfica válida es la anterior: SHA-256 local coincide con manifiesto y blob SHA remoto coincide con el blob local.
- Ninguna campaña fue modificada durante la auditoría.

---

## 2. Re-ejecución aislada local

Entorno: Windows, PostgreSQL 16-alpine local (`bolsa-postgres`, puerto 5432), base aislada `bolsa_v1_audit_a01` (nunca `bolsa_v1`). `AUTO_AUDIT_PG_DATABASE_URL=postgresql+psycopg://.../bolsa_v1_audit_a01`, `AUTO_AUDIT_PG_REQUIRED=1`, `PYTHONDONTWRITEBYTECODE=1` y `-p no:cacheprovider`; salidas en `%TEMP%\audit-a01-cc1f031f`, fuera del repo. En las suites se declaró también `DATABASE_URL=postgresql://.../bolsa_v1_audit_a01` para que `conftest` no tocara la base operativa. La CLI standalone se ejecutó **sin** `DATABASE_URL` en el proceso y con el `.env` del repo apuntando a `bolsa_v1`.

| Verificación | Resultado observado |
|---|---|
| Suite PostgreSQL aislada `apps/api-python/tests/test_auto_identity_audit_pg.py -q -rs` | **3 passed, 0 skipped**, exit 0 (1.96 s) |
| Suite A-01 completa (5 ficheros del workflow `a01-audit-pg`) | **55 passed, 0 skipped**, exit 0 (24.04 s) |
| CLI `auto_identity_audit.py --db` run 1 | exit 2; `overall=FAIL`; `mode=db_readonly`; `issues=[identity_catalog_empty, identity_layer_unavailable:bindings]`; `evidenceHash=sha256:f3503996d84b56a103f1d4091bd7d945e6b7603cddebf4c8484e812fe26740e6` |
| CLI `auto_identity_audit.py --db` run 2 | exit 2; `report` idéntico al run 1 e `evidenceHash` idéntico (`sha256:f3503996...`); sin stderr |
| Metadatos de código del CLI local | `report.code.sha=cc1f031facc8e745f94fd2cb8e329568789f0197`, `report.code.dirty=false` |
| Contraste con artefacto de campaña (`b163a4c2`) | `report` idéntico salvo `report.code.sha`; el cambio de SHA explica la diferencia de `evidenceHash` (`sha256:7c30b049...` en campaña frente a `sha256:f3503996...` en HEAD) |
| CLI con `AUTO_AUDIT_PG_DATABASE_URL=.../bolsa_v1` | exit 2; `identity_source_unavailable:AuditDatabaseError:audit_pg_not_isolated_database:bolsa_v1`; sin stderr |
| CLI sin `AUTO_AUDIT_PG_DATABASE_URL` con `DATABASE_URL` envenenado a `bolsa_v1`, `.env` a `bolsa_v1` y legacy `AUDIT_PG_DATABASE_URL` presente | exit 2; `identity_source_unavailable:AuditDatabaseError:audit_pg_database_url_missing`; la variable legacy se ignora |
| Ruff local (`uv run ruff check packages/py apps/api-python --config pyproject.toml`) | `ruff 0.16.2`; `All checks passed!` |
| Import-linter local (`uv run lint-imports --config packages/py/.importlinter`) | `Contracts: 4 kept, 0 broken.` |
| Mypy local | No reproducible en esta máquina: `ImportError: DLL load failed while importing mypy: Una directiva de Control de aplicaciones bloqueó este archivo.` (limitación de entorno, no del código; el log remoto `quality` certifica `Success: no issues found in 666 source files`) |

No se re-ejecutó localmente la suite completa offline de `quality` (7582 tests): se verificó el resultado en el log remoto del job. El resultado fail-closed `overall=FAIL` de la CLI sobre base aislada vacía se considera comportamiento esperado (`bindings` no medida), no un fallo de A-01.

---

## 3. Revisión de guardas de aislamiento y matriz adversarial

### 3.1 Inspección de código

- `packages/py/infrastructure/src/bolsa_infrastructure/database/audit_pg.py`:
  - `resolve_audit_database_url` lee exclusivamente `AUTO_AUDIT_PG_DATABASE_URL`, normaliza `postgresql://`/`postgresql+psycopg://`, rechaza variable ausente/vacía, esquemas no PostgreSQL, base ausente, `bolsa_v1` y bases fuera de `bolsa_v1_audit*`.
  - `_create_audit_engine` registra `_enable_readonly_default` en el evento `connect`, que ejecuta `SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY` en cada conexión.
  - `_verify_destination_and_readonly` comprueba `current_database()` frente a la base declarada y `SHOW transaction_read_only` antes de invocar el callback.
  - `with_audit_readonly_session` resuelve/valida la URL antes de crear el engine, verifica y libera el engine en `finally`.
- `apps/api-python/scripts/_auto_audit_common.py` reutiliza `with_audit_readonly_session` de `audit_pg`; importa de `_dia_d_sim_audit_common` solo `collect_code_metadata`, `load_json_file` y `run_async`. La función `load_runtime_settings` de `_dia_d_sim_audit_common` (que sí usa `load_dotenv`/`get_settings`) no se invoca en la ruta de auditorías AUTO.
- `apps/api-python/scripts/auto_identity_audit.py` separa `async def run_audit(args)` de `main()`; la lectura `--db` solo usa `SELECT` a través de la sesión read-only y rechaza `--write`/`--migrate`.

### 3.2 Sonda adversarial ejecutada

Script temporal fuera del repo contra `resolve_audit_database_url`, `with_audit_readonly_session`, la verificación de destino y una sesión real sobre `bolsa_v1_audit_a01`:

- Matriz de 28 configuraciones de URL en `resolve_audit_database_url`:
  - Rechazadas fail-closed: ausente, vacía, solo espacios, solo legacy `AUDIT_PG_DATABASE_URL`, solo `DATABASE_URL`, `not-a-url`, `sqlite`, `mysql`, `http`, `postgresql+asyncpg`, esquema `postgres://`, esquema en mayúsculas, sin base, `bolsa_v1`, `BOLSA_V1`, `bolsa_v1?schema=public`, `bolsa%5Fv1` (esta última rechazada por prefijo, sin decodificar a `bolsa_v1`).
  - Permitidas: `bolsa_v1_audit_a01` en formatos válidos con y sin `+psycopg`, con espacios exteriores, `bolsa_v1_auditx` (familia `bolsa_v1_audit*`); también se permiten literalmente rutas con `/` o `%2F` del tipo `bolsa_v1_audit/../bolsa_v1` (no conectan a ninguna base real; la protección efectiva es la verificación de destino, ver hallazgo).
- Engine no creado antes del rechazo: se instrumentó `_create_audit_engine` en memoria; para variable ausente, `bolsa_v1` y `asyncpg` el número de llamadas fue `0`.
- Sesión real en `bolsa_v1_audit_a01`: `current_database()=bolsa_v1_audit_a01`, `transaction_read_only=on`; `CREATE TEMP TABLE` y `DELETE ... WHERE false` bloqueados (`InternalError`).
- URL con `?options=-c%20default_transaction_read_only=off`: la sesión sigue con `readonly=on` y DDL/DML bloqueados.
- Destino declarado distinto del efectivo (`expected=wrong_expected_db` frente a `actual=bolsa_v1_audit_a01`): `audit_pg_destination_mismatch` bloquea antes del callback.
- URL con `?dbname=bolsa_v1` sobre path `bolsa_v1_audit_a01`: ver hallazgo siguiente.

### 3.3 Hallazgo

**H-A01-ISO-01 — Endurecimiento recomendado, no bloqueante para la lectura de auditoría.**  
`resolve_audit_database_url` solo valida la base del path de la URL; los parámetros de query pueden sobrescribir el destino en la conexión real. Con `AUTO_AUDIT_PG_DATABASE_URL=postgresql://.../bolsa_v1_audit_a01?dbname=bolsa_v1`, el engine se crea y la conexión efectiva se abre contra `bolsa_v1`; la sesión se marca read-only en el evento `connect` y `_verify_destination_and_readonly` falla cerrado con `audit_pg_destination_mismatch:expected=bolsa_v1_audit_a01:actual=bolsa_v1` antes de ejecutar el callback de auditoría. No se ejecutó ninguna consulta de auditoría ni escritura sobre `bolsa_v1`, pero la afirmación «rechazo antes de crear engine» no cubre este vector de query.

Recomendación (sin aplicar en esta auditoría): rechazar en `resolve_audit_database_url` parámetros de query que puedan alterar destino/credenciales (`dbname`, `host`, `port`, `user`, `password`, `service`, `options` u otros no allowlisted) o construir la URL efectiva solo a partir de componentes validados; opcionalmente endurecer el patrón de base permitida y rechazar `/` o `..` en el nombre de base. Re-clasificar el hallazgo en auditorías posteriores tras corregirlo.

---

## 4. Dictamen y límites

| Dimensión | Dictamen |
|---|---|
| Identidad del sujeto y rama | PASS verificado (`cc1f031f`, remoto coincide, `main` intacto en `04796120`, sin tag) |
| CI remoto del HEAD | PASS verificado en logs (Python CI 6/6, Optimize lab y Fase 2 scientific sobre `cc1f031f`; Frontend CI no ejecutado sobre este HEAD) |
| Integridad de campañas | PASS verificado: 273/273 SHA-256 recalculados sin discrepancias; 18/18 blobs remotos de A-01 coinciden con los locales; 18/18 ficheros presentes en GitHub |
| A-01 funcional y PostgreSQL aislado | PASS técnico independiente: 3/3 y 55/55 pruebas, 0 skips; CLI `--db` reproducible y fail-closed esperado |
| Aislamiento y guardas adversariales | PASS fail-closed en los vectores probados, con hallazgo no bloqueante `H-A01-ISO-01` de endurecimiento recomendado |

A-01 queda **candidato con PASS técnico independiente sobre `cc1f031f`, SIN cierre aplicado**. No se modifica la matriz maestra ni se declara cierre formal; cualquier adjudicación corresponde al proceso de gobernanza posterior. El hallazgo `H-A01-ISO-01` se recomienda corregirlo como endurecimiento aunque no bloquea la lectura read-only auditada.

**Límites de esta auditoría:**

- No se modificó `main`, ni la PR #132, ni las campañas, ni el código; solo se añadió este informe en `docs/engineering/`.
- No se ejecutó Frontend CI sobre `cc1f031f` (no se disparó ni modificó nada en GitHub).
- Mypy local no pudo ejecutarse por bloqueo de DLL del entorno Windows; se contrasta con el log remoto del job `quality`.
- No se re-ejecutó localmente la suite offline completa de 7582 tests; se verificó su resultado en el log remoto.
- La comprobación de los ficheros remotos de A-01 se hizo por blob SHA y presencia; la Contents API recodifica el contenido de los 6 logs UTF-16 LE, por lo que no se usó su `.content` como fuente de hash.

## 5. Gobernanza (sin cambios)

- Matriz maestra: `0/65` (ningún cierre aplicado).
- Gate 0 PIT histórico: `BLOCKED`.
- PR #132: no aprobada; Ruta A aprobada, Ruta B no autorizada.
- AUTO/PAPER: no autorizado; workers: `OFF`; dinero real: no autorizado.
- Decisión de activación: **NO AUTORIZADA**.
