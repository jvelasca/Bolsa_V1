# Campaña de remediación — H-A01-ISO-01 (URL de auditoría sin query/fragmento y patrón estricto)

- **Campaña:** `auto-wave1-a01-h-iso-01-2026-12-17`
- **Fecha UTC:** 2026-12-17
- **Sujeto auditado:** commit de código `c7a8813e169839eb6aaaa1485e8e7bb850064753` (`c7a8813e`), rama `feat/dia-d-por-valor-simulador`, anterior `cc1f031facc8e745f94fd2cb8e329568789f0197`.
- **Árbol:** rastreado limpio (`dirty=false`) en la generación de artefactos; los logs y artefactos se generaron fuera del repositorio (`%TEMP%\a01-h-iso-01-c7a8813e`).
- **Base PostgreSQL aislada:** `bolsa_v1_audit_a01`; `bolsa_v1` no fue usada por la campaña.
- **Estado:** corrección implementada y verificada localmente; **NO CERRADO** hasta auditoría adversarial independiente.
- **Gobernanza sin cambios:** matriz maestra `0/65`, Gate 0 PIT histórico `BLOCKED`, PR #132 no aprobada, Ruta B no autorizada, AUTO/PAPER no autorizado, workers `OFF`, dinero real no autorizado.

## 1. Hallazgo H-A01-ISO-01

El dictamen independiente sobre `cc1f031f` (`docs/engineering/auditoria-independiente-a01-cc1f031f-2026-12-17.md`, §3.3) estableció que `resolve_audit_database_url` solo validaba la base del path de la URL: parámetros de query podían alterar el destino efectivo en la conexión real (p. ej. `?dbname=bolsa_v1`), provocando creación de engine y apertura de conexión antes de la verificación `current_database()`, aunque la sesión se forzaba read-only y el callback quedaba bloqueado fail-closed.

## 2. Corrección implementada

Fichero `packages/py/infrastructure/src/bolsa_infrastructure/database/audit_pg.py`:

1. **Rechazo previo a la conexión:** `resolve_audit_database_url` rechaza con `AuditDatabaseError("audit_pg_url_query_not_allowed")` cualquier `?` o `#` en la URL normalizada antes de `make_url`, y de nuevo si `parsed.query` no es vacío. El rechazo ocurre antes de `_create_audit_engine`.
2. **Validación estricta del destino:** `AUDIT_PG_DATABASE_PATTERN = re.compile(r"bolsa_v1_audit[A-Za-z0-9_]*")` con `fullmatch` sobre `parsed.database`; se rechazan rutas, codificaciones, mayúsculas, guiones, puntos, `..` y nombres ambiguos. Se mantiene el rechazo específico de `bolsa_v1`.
3. **Defensa en profundidad:** se conservan `SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY` en el evento `connect`, la verificación de `current_database()` frente a la base declarada y `SHOW transaction_read_only` antes del callback.

Pruebas añadidas en `apps/api-python/tests/test_auto_identity_audit_db_snapshot.py`: bases válidas permitidas, 14 variantes de query/fragmento rechazadas, 11 nombres de base ambiguos rechazados y rechazo de URL con query antes de crear engine con `create_async_engine` monkeypatcheado a fallo y callback no invocado.

## 3. Resultados reales sobre `c7a8813e`

| Comprobación | Comando | Resultado observado | Evidencia |
| --- | --- | --- | --- |
| Configuración DB | `pytest apps/api-python/tests/test_auto_identity_audit_db_snapshot.py -q -rs -p no:cacheprovider` | **35 passed in 1.72s**, exit 0, 0 skips | `logs/A01_db_snapshot.log` |
| Suite hermética A-01 (4 ficheros) | `pytest` de 4 ficheros (sin `test_auto_identity_audit_pg.py`) | **81 passed in 22.92s**, exit 0, 0 skips | `logs/A01_hermetic_suite.log` |
| PostgreSQL aislado | `pytest apps/api-python/tests/test_auto_identity_audit_pg.py -q -rs -p no:cacheprovider` | **3 passed in 2.05s**, exit 0, 0 skips | `logs/A01_pg_isolated.log` |
| Suite A-01 completa (5 ficheros) | `pytest` de los 5 ficheros del job `a01-audit-pg` | **84 passed in 24.16s**, exit 0, 0 skips | `logs/A01_full_suite.log` |
| Ruff | `uv run --no-sync ruff check packages/py apps/api-python --config pyproject.toml` | **All checks passed!**, exit 0 | `logs/ruff.log` |
| Import-linter | `uv run --no-sync lint-imports --config packages/py/.importlinter` | **Contracts: 4 kept, 0 broken** (767 ficheros, 4506 dependencias), exit 0 | `logs/import_linter.log` |
| Mypy local | `uv run --no-sync mypy packages/py apps/api-python` | **NOT_RUN** por limitación de entorno: `ImportError: DLL load failed while importing mypy` (directiva de Control de aplicaciones); se contrasta con el job remoto `quality` | `logs/mypy.log` |

Entorno: `AUTO_AUDIT_PG_DATABASE_URL=postgresql+psycopg://bolsa:bolsa_dev@localhost:5432/bolsa_v1_audit_a01`, `DATABASE_URL=postgresql://bolsa:bolsa_dev@localhost:5432/bolsa_v1_audit_a01`, `AUTO_AUDIT_PG_REQUIRED=1`, `PYTHONDONTWRITEBYTECODE=1`; PostgreSQL 16-alpine local en el puerto 5432.

## 4. Evidencia CLI

La CLI `auto_identity_audit.py --db` se ejecutó **sin** `DATABASE_URL` en el proceso, usando solo `AUTO_AUDIT_PG_DATABASE_URL`:

| Caso | Exit | Observable | `evidenceHash` | Artefacto |
| --- | ---: | --- | --- | --- |
| Run 1 base aislada | 2 | `overall=FAIL`; `issues=[identity_catalog_empty, identity_layer_unavailable:bindings]`; `code.sha=c7a8813e...`; `dirty=false` | `sha256:5f69b94bb5994c78e7e70dc6250c84793d48ff3bae1f189fbb57bdb8ede98cf4` | `artifacts/auto_identity_audit.db.json` |
| Run 2 reproducibilidad | 2 | `report` y `evidenceHash` idénticos a run 1 | `sha256:5f69b94bb5994c78e7e70dc6250c84793d48ff3bae1f189fbb57bdb8ede98cf4` | `artifacts/auto_identity_audit.db.run2.json` |
| Rechazo `?dbname=bolsa_v1` | 2 | `identity_source_unavailable:AuditDatabaseError:audit_pg_url_query_not_allowed`; sin conexión ni engine | `sha256:f462d27b8d3ebf5933cb3fae86f4697102158aa1cc4a1eda3db9dfdfe06756a6` | `artifacts/auto_identity_audit.reject_query.json` |
| Rechazo `.../bolsa_v1` | 2 | `identity_source_unavailable:AuditDatabaseError:audit_pg_not_isolated_database:bolsa_v1`; sin conexión ni engine | `sha256:5653153c1398a2378a70278fbcb845d5e25dacc00f58686b58ed858804e52af8` | `artifacts/auto_identity_audit.reject_bolsa_v1.json` |

El `overall=FAIL` sobre base aislada vacía es el comportamiento fail-closed esperado (`bindings` no medida) y no constituye un PASS de A-01. Los cuatro artefactos declaran `report.code.sha=c7a8813e169839eb6aaaa1485e8e7bb850064753` y `report.code.dirty=false`.

## 5. Inventario de rutas de conexión de auditoría

- Las cuatro CLI AUTO (`auto_identity_audit.py:314`, `auto_indicator_audit.py:534`, `auto_data_integrity_audit.py:492`, `auto_lookahead_audit.py:557`) llaman a `audit_common.with_readonly_session`, que en `apps/api-python/scripts/_auto_audit_common.py:44` es `with_audit_readonly_session` de `bolsa_infrastructure.database.audit_pg`. Esa función ejecuta `resolve_audit_database_url()` antes de `_create_audit_engine`, por lo que todas pasan por la validación corregida.
- Nota de transparencia: los scripts legacy `sim_walk_identity_audit.py`, `sim_walk_causality_audit.py` y `sim_walk_pit_integrity_audit.py` usan `_dia_d_sim_audit_common.create_readonly_database()`, fuera del alcance de las CLI AUTO de A-01; no se modificaron en este cambio y se declaran como superficie separada para el auditor.

## 6. Dictamen y límites

- **H-A01-ISO-01:** corrección implementada y verificada localmente; **pendiente de auditoría adversarial independiente; no cerrado**.
- **A-01:** se mantiene como candidato con PASS técnico independiente sobre `cc1f031f`, sin cierre formal.
- La validación es local; la auditoría independiente debe re-verificar sobre el SHA exacto publicado (código `c7a8813e` y commit de evidencia que contiene esta campaña), incluyendo variantes de URL/codificación, no creación de engine en rechazos, bases válidas/no válidas, rutas alternativas y correspondencia pruebas/evidencia/SHA.
- Mypy local no fue reproducible por bloqueo de DLL del entorno; el contraste remoto es el job `quality` de Python CI.
- No se modificó `main`, ni la PR #132, ni `package.json`/CHANGELOG/`docs/CURRENT_SYSTEM.md`, ni campañas previas; no se creó tag.

## Decisión de activación

**NO AUTORIZADA.** Gate 0 `BLOCKED`; PR #132 no aprobada; Ruta B no autorizada; AUTO/PAPER no autorizado; workers `OFF`; dinero real no autorizado.
