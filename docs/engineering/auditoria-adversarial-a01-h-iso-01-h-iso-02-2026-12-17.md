# Auditoría adversarial acumulada A-01 — H-A01-ISO-01 y H-A01-ISO-02 sobre `1a4248c3`

- **Fecha:** 2026-12-17
- **Naturaleza:** informe documental de auditoría adversarial en solo lectura, ejecutada por el agente sobre el repositorio local. **No es una ficha de cierre**, no modifica la matriz maestra, no aplica adjudicaciones, no modifica campañas, hashes, ramas, PR ni gobernanza.
- **Sujeto auditado:** commit de código y pruebas `1a4248c36d90c3ea98477490cc9ab7bd55cf8e68` (`1a4248c3`), que acumula `c7a8813e169839eb6aaaa1485e8e7bb850064753` (`c7a8813e`, corrección `H-A01-ISO-01`). Commit de evidencia vigente: `1d0a8892650b3568318aecd4de9f04497a5d7f49` (`1d0a8892`), hijo directo de `1a4248c3`, que solo añade evidencia y documentación.
- **Rama:** `feat/dia-d-por-valor-simulador` (no `main`, no la rama de la PR #132).
- **Referencia de checklist:** `docs/engineering/audit-pack-a01-h-iso-01-c7a8813e-1a4248c3-2026-12-17.md` §5.
- **Resultado global de la auditoría:** **PASS en los 11 puntos de la checklist**, con los matices y límites declarados en §4. Este resultado **no cierra** `H-A01-ISO-01`, `H-A01-ISO-02` ni `A-01`, y **no acredita** el criterio literal `overall=PASS` de `A-01`.

> Estado de gobernanza que se conserva sin cambios: `A-01` **NO CERRADO**; `closureApplied=false`; matriz maestra `0/65`; Gate 0 PIT histórico `BLOCKED`; PR #132 `OPEN` sin revisiones aprobadas; Ruta B no autorizada; AUTO/PAPER no autorizado; workers `OFF`; dinero real no autorizado; activación **NO AUTORIZADA**.

---

## 1. Alcance y método

Verificación local de solo lectura con comandos `git` de inspección, `gh pr view 132` de lectura, `Get-FileHash`/SHA-256 con Python, ejecución de las suites de prueba indicadas por el audit-pack contra el árbol actual y contra la base PostgreSQL aislada `bolsa_v1_audit_a01`, y sondas adversarias en memoria (sin crear motores ni modificar datos). No se ejecutaron migraciones nuevas, escrituras de negocio, commits, cambios de rama, `fetch` ni modificación de campañas o documentos existentes.

Entorno medido: Windows, `uv 0.12.3`, PostgreSQL 16-alpine en contenedor `bolsa-postgres` (puerto local 5432), base aislada `bolsa_v1_audit_a01` existente. `AUTO_AUDIT_PG_DATABASE_URL=postgresql+psycopg://bolsa:bolsa_dev@localhost:5432/bolsa_v1_audit_a01`.

---

## 2. Verificación de la checklist §5 del audit-pack

| # | Punto | Resultado | Evidencia observada |
| ---: | --- | --- | --- |
| 1 | Identidad, ancestro y alcance del diff acumulado | **PASS con matiz** | `HEAD` = `1d0a8892650b3568318aecd4de9f04497a5d7f49`; `git merge-base --is-ancestor c7a8813e 1a4248c3` ⇒ ancestro confirmado. `git diff --stat cc1f031f 1a4248c3 -- <dos ficheros de código>` = 2 ficheros, **+207 / -9** (`audit_pg.py` y `test_auto_identity_audit_db_snapshot.py`). El diff completo del rango incluye además documentos/evidencia de `ad5fb807` (audit-pack, dictamen y campaña `H-A01-ISO-01`); no hay otros ficheros de código. `git show --stat c7a8813e` = +107/-4; `git show --stat 1a4248c3` = +100/-5; `git show --stat 1d0a8892` = 24 ficheros nuevos de evidencia/documentación, sin `.py`/`.ts`. **Matiz:** el árbol rastreado está limpio; existen 5 documentos no rastreados previos a esta auditoría (los cinco documentos valorados). |
| 2 | Query string y fragmento rechazados antes del engine | **PASS** | Tests existentes: 14 variantes de query/fragmento en `test_resolve_audit_database_url_rejects_query_and_fragment`, más pruebas de no creación de engine y callback no invocado. Sondas adicionales ejecutadas: `?dbname=bolsa_v1`, `?` vacío, `#frag` ⇒ `AuditDatabaseError:audit_pg_url_query_not_allowed`; `%3F` en path (`bolsa_v1_audit_a01%3F`, `bolsa_v1_audit_a01%3Fdbname=bolsa_v1`) ⇒ `audit_pg_database_not_allowed:...`; `?options=-c%20default_transaction_read_only=off` ⇒ `audit_pg_url_query_not_allowed`. En todas las sondas con monkeypatch: **cero llamadas** a `create_async_engine` y callback no invocado. |
| 3 | Codificaciones y nombres ambiguos | **PASS** | Tests existentes: 11 nombres ambiguos (`bolsa_v1_audit/../bolsa_v1`, `%2F`, `%2e%2e`, `%20`, `%3F`, `;`, `\`, mayúsculas, guiones, puntos). Sondas adicionales: `bolsa_v1_audit%2F..%2Fbolsa_v1`, `...%3Fdbname=bolsa_v1`, `bolsa_v1_audit_a01;host=evil`, `bolsa_v1_audit\..\bolsa_v1`, `bolsa_v1_audit_a01%20` ⇒ rechazo `audit_pg_database_not_allowed`; sin creación de engine ni callback. |
| 4 | Bases válidas siguen permitidas | **PASS** | `bolsa_v1_audit`, `bolsa_v1_audit_a01`, `bolsa_v1_auditx` resuelven a `postgresql+psycopg://...` con el nombre intacto; normalización `postgresql://` → `postgresql+psycopg://` confirmada. |
| 5 | Rechazo de `bolsa_v1` y variables/esquemas no autorizados | **PASS** | `AUTO_AUDIT_PG_DATABASE_URL` ausente/vacía ⇒ `audit_pg_database_url_missing` (incluso con `DATABASE_URL` o `AUDIT_PG_DATABASE_URL` presentes); solo `DATABASE_URL` o solo la variable legacy ⇒ `audit_pg_database_url_missing`; `AUTO_AUDIT_PG_DATABASE_URL` válida + `DATABASE_URL` apuntando a `bolsa_v1` ⇒ resuelve la URL de auditoría. Esquemas `sqlite`, `mysql`, `http`, `postgresql+asyncpg`, `postgres://` y `POSTGRESQL://` ⇒ `audit_pg_url_invalid`. `bolsa_v1` ⇒ `audit_pg_not_isolated_database:bolsa_v1`. |
| 6 | Espacios y comparación exacta (`H-A01-ISO-02`) | **PASS** | Tests existentes: espacios/tabulador/LF/CR en ambos extremos del nombre de base, espacios exteriores en la URL completa, `%20` final, nombre efectivo con espacio inicial, no creación de engine y callback no invocado. Sondas adicionales: base con espacio inicial y `%20` final rechazadas; URL con espacio inicial ` audit_pg_url_invalid`, URL con espacio final `audit_pg_database_not_allowed:...`; `normalize_pg_url` no recorta espacios. |
| 7 | Defensa en profundidad sobre base aislada real | **PASS** | Sesión real mediante `with_audit_readonly_session` sobre `bolsa_v1_audit_a01`: `current_database()=bolsa_v1_audit_a01`, `transaction_read_only=on`. En sesiones independientes: `CREATE TEMP TABLE`, `CREATE TABLE`, `DELETE` e `INSERT` ⇒ `ReadOnlySqlTransaction` (bloqueados); `SELECT` permitido. La URL con `?options=-c default_transaction_read_only=off` se rechaza con `audit_pg_url_query_not_allowed` antes de crear engine y sin invocar callback. |
| 8 | Destino efectivo distinto | **PASS** | Contra sesión real, esperar `bolsa_v1_audit_a01_other` ⇒ `AuditDatabaseError:audit_pg_destination_mismatch:expected=bolsa_v1_audit_a01_other:actual=bolsa_v1_audit_a01`. Con sesión stub de nombre efectivo `" bolsa_v1_audit_a01"` frente a esperado `"bolsa_v1_audit_a01"` ⇒ `audit_pg_destination_mismatch`, antes del callback. |
| 9 | Rutas alternativas | **PASS con alcance declarado** | `_auto_audit_common.with_readonly_session` es exactamente `bolsa_infrastructure.database.audit_pg.with_audit_readonly_session` (`is` ⇒ `True`). Las cuatro CLI AUTO (`auto_identity_audit.py`, `auto_indicator_audit.py`, `auto_data_integrity_audit.py`, `auto_lookahead_audit.py`) usan `_auto_audit_common` y llaman a `return await audit_common.with_readonly_session(_load)`. Los scripts legacy `sim_walk_*`/`dia_d_sim_pit_preflight.py` usan `_dia_d_sim_audit_common.create_readonly_database()`, fuera del alcance declarado de las CLI AUTO de A-01 (coincide con el audit-pack). |
| 10 | Correspondencia pruebas / evidencia / SHA / CI | **PASS con matiz** | Manifiestos de campañas: **311/311** hashes SHA-256 correctos; manifiestos `auto-rev`: **159/159** correctos. `H-A01-ISO-02`: `hashes.sha256` 21/21, evidencias del REQ 19/19; `H-A01-ISO-01`: `hashes.sha256` 17/17, evidencias del REQ 15/15. Los 5+4 artefactos CLI declaran `code.sha=c7a8813e` / `1a4248c3`, `dirty=false` y `overall=FAIL`; `evidenceHash` recalculado con el algoritmo de `_auto_audit_common.canonical_json` coincide en los 9 artefactos. Los logs JSON coinciden byte a byte con su artefacto (run1/run2 difieren solo en `generatedAtUtc`). Los JSON de CI (`50018073857` Python CI, 6/6 jobs `success` incluido `a01-audit-pg`; `50018074016` Fase 2 scientific `success`) se parsean con `headSha=1a4248c3`, `status=completed`, `conclusion=success`. **Matiz:** los resúmenes CI se verificaron localmente; no se consultó la API de GitHub para contrastar su contenido remoto. |
| 11 | Separación de hallazgos y cierre | **PASS** | Los documentos, REQ y dictámenes conservan `H-A01-ISO-01` y `A-01` sin cierre, `closureApplied=false`, gobernanza sin cambios y `overall=FAIL` sobre base aislada vacía presentado como comportamiento fail-closed esperado, no como PASS de `A-01`. El PASS técnico provisional de `H-A01-ISO-02` cubre solo ese hallazgo. |

---

## 3. Ejecuciones re-ejecutadas en esta auditoría

Todas las pruebas se ejecutaron con `PYTHONDONTWRITEBYTECODE=1` y `-p no:cacheprovider`, sobre el árbol actual (`HEAD=1d0a8892`, cuyo contenido de código es idéntico al de `1a4248c3`).

| Comprobación | Comando | Resultado |
| --- | --- | --- |
| Snapshot DB hermético | `uv run --no-sync pytest apps/api-python/tests/test_auto_identity_audit_db_snapshot.py -q -rs -p no:cacheprovider` | **48 passed**, exit 0, 0 skipped |
| Suite hermética A-01 (4 ficheros) | `pytest` de `test_auto_identity_audit.py`, `test_instrument_identity_repository.py`, `test_auto_identity_audit_db_snapshot.py`, `test_auto_wave1_audit_clis.py` | **94 passed**, exit 0, 0 skipped |
| PostgreSQL aislado (`AUTO_AUDIT_PG_REQUIRED=1`) | `uv run --no-sync pytest apps/api-python/tests/test_auto_identity_audit_pg.py -q -rs -p no:cacheprovider` | **3 passed**, exit 0, 0 skipped |
| Suite A-01 completa (5 ficheros) | `pytest` de los 5 ficheros del job `a01-audit-pg` | **97 passed**, exit 0, 0 skipped |
| Ruff | `uv run --no-sync ruff check packages/py apps/api-python --config pyproject.toml` | **All checks passed!**, exit 0 |
| Import-linter | `uv run --no-sync lint-imports --config packages/py/.importlinter` | **4 contratos kept, 0 broken**, exit 0 |
| Mypy local | — | **NOT_RUN**: no re-ejecutado; limitación de entorno Windows ya registrada en campañas (`DLL load failed` al importar `mypy`), contrastado con el job remoto `quality` |
| CLI `--db` contra `bolsa_v1_audit_a01` (2 pasadas, sin `DATABASE_URL`) | `uv run --no-sync python apps/api-python/scripts/auto_identity_audit.py --db --out <temp>/runN.json` | Exit **2** en ambas; `overall=FAIL`; `issues=[identity_catalog_empty, identity_layer_unavailable:bindings]`; `report` idéntico y mismo `evidenceHash` `sha256:2d38bfb8af4b32ebff5eb7bf51aa43202e4562983ca568e1f917fa9df9ad96d1`; solo difiere `generatedAtUtc`. `code.sha=1d0a8892...` y `dirty=true` por los 5 documentos no rastreados, no por cambios de código. |

Los artefactos temporales de las dos pasadas CLI se escribieron fuera del repositorio (`%TEMP%`) y no se incorporaron a ninguna campaña.

---

## 4. Matices y límites

1. **Re-ejecución sobre `1d0a8892`, no sobre `1a4248c3`:** el commit de evidencia no contiene código fuente; las pruebas y sondas se ejecutaron sobre el árbol actual con el mismo contenido de código que `1a4248c3`. El `code.sha` registrado por la CLI es `1d0a8892` y `dirty=true` por los cinco documentos no rastreados, por lo que el `evidenceHash` actual difiere del registrado en la campaña (`b83fb994...`, generado sobre `1a4248c3` con `dirty=false`). Es una diferencia de metadatos de atribución, no del cuerpo de auditoría.
2. **CI remoto:** los JSON de CI se validaron localmente; no se contrastaron contra la API de GitHub ni se re-ejecutó CI. La consulta `gh pr view 132` devolvió `state=OPEN`, `isDraft=false`, `headRefName=feat/dia-d-por-valor-simulador-funcional`, `headRefOid=41532bd1d48a99bd4ac3d5a82ebadc8826f12094`, `reviews=[]` (sin aprobaciones) y checks del head de la PR en `SUCCESS`.
3. **Mypy:** `NOT_RUN` local; se mantiene el contraste indicado en campañas con el job remoto `quality`.
4. **Alcance de rutas:** la comprobación de rutas alternativas cubre las cuatro CLI AUTO objeto de A-01; los scripts legacy `sim_walk_*` no están incluidos en el alcance declarado del audit-pack y conservan su camino propio.
5. Este informe no sustituye una nueva auditoría independiente por un tercero distinto del autor de la corrección si la gobernanza así lo exige; documenta la repetición local de la checklist.

---

## 5. Dictamen y siguiente paso

- La checklist acumulada §5 del audit-pack se cumple en sus 11 puntos con los matices declarados; las correcciones de `H-A01-ISO-01` y `H-A01-ISO-02` resisten las pruebas adversarias ejecutadas y las defensas en profundidad permanecen activas.
- `H-A01-ISO-01` y `H-A01-ISO-02` permanecen **NO CERRADOS** en la matriz hasta adjudicación formal de gobernanza; `A-01` permanece **NO CERRADO**.
- El criterio literal `overall=PASS` de `A-01` sigue **no demostrado**: la capa `bindings` no tiene fuente durable y la CLI falla cerrada en modo `--db`. Cerrar esa brecha requiere decisión/autorización expresa separada para un cambio de modelo/migración y pruebas; no se ha iniciado en esta fase.

Referencias: `docs/engineering/audit-pack-a01-h-iso-01-c7a8813e-1a4248c3-2026-12-17.md`, `docs/engineering/auditoria-independiente-a01-h-iso-02-1a4248c3-2026-12-17.md`, `docs/engineering/ficha-brecha-overall-pass-a01-2026-12-17.md`, `docs/engineering/ficha-cierre-a01-borrador-2026-12-17.md`, `validation_campaigns/auto-wave1-a01-h-iso-01-2026-12-17/`, `validation_campaigns/auto-wave1-a01-h-iso-02-2026-12-17/`.
