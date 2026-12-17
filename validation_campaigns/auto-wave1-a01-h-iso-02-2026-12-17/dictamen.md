# Campaña de registro — Dictamen independiente H-A01-ISO-02 (espacios exteriores y comparación exacta de base)

- **Campaña:** `auto-wave1-a01-h-iso-02-2026-12-17`
- **Fecha UTC:** 2026-12-17
- **Sujeto auditado:** commit publicado `1a4248c36d90c3ea98477490cc9ab7bd55cf8e68` (`1a4248c3`), rama `feat/dia-d-por-valor-simulador`; padre `ad5fb80722f62ff93f091b9eb63957dd7eefb62f`.
- **Árbol:** rastreado limpio (`dirty=false`) durante la generación de evidencia; salidas y artefactos generados fuera del repositorio (`%TEMP%\a01-h-iso-02-1a4248c3`) y copiados después a esta campaña.
- **Base PostgreSQL aislada:** `bolsa_v1_audit_a01`; `bolsa_v1` no fue usada por la campaña.
- **Estado:** dictamen independiente registrado; **H-A01-ISO-02 con PASS técnico provisional**; **A-01 sin cierre formal**; **NO CERRADO** en matriz.
- **Gobernanza sin cambios:** matriz maestra `0/65`, Gate 0 PIT histórico `BLOCKED`, PR #132 no aprobada, Ruta B no autorizada, AUTO/PAPER no autorizado, workers `OFF`, dinero real no autorizado.

## 1. Dictamen independiente y alcance

El dictamen independiente está en `docs/engineering/auditoria-independiente-a01-h-iso-02-1a4248c3-2026-12-17.md`. El auditor inspeccionó directamente en GitHub el commit publicado `1a4248c3` (no una copia local ni el estado anterior) y confirmó:

- La comparación `ad5fb807` → `1a4248c3` contiene un único commit con exactamente dos ficheros: `audit_pg.py` y sus pruebas.
- `normalize_pg_url()` ya no aplica `strip()` ni acepta espacios iniciales mediante `\s*`.
- `resolve_audit_database_url()` conserva el nombre de base tal como se parsea y rechaza espacios exteriores antes de aceptar el patrón permitido.
- La comparación con `current_database()` compara el valor exacto con el destino esperado, sin recortar el nombre efectivo.
- La validación de configuración sigue ocurriendo antes de crear el engine; la prueba nueva sustituye `create_async_engine` por una función que falla si se invoca y comprueba que el callback no se ejecuta.
- La batería añadida cubre espacios, tabuladores, CR y LF en ambos extremos del nombre, espacios exteriores de la URL y un nombre efectivo distinto con espacio inicial.

Veredicto del auditor: **H-A01-ISO-02: PASS técnico provisional por inspección del código publicado y ejecución satisfactoria del job específico A-01 en CI.** Mantiene dos distinciones: (1) H-A01-ISO-02 técnicamente resuelto, sujeto a registrar el dictamen; (2) A-01 global sigue sin cierre formal mientras no se complete su adjudicación y se mantenga la evidencia exigida por el protocolo.

## 2. Corrección implementada en `1a4248c3`

Fichero `packages/py/infrastructure/src/bolsa_infrastructure/database/audit_pg.py`:

1. `normalize_pg_url()`: `re.sub(r"^postgresql(\+psycopg)?://", "postgresql+psycopg://", raw)`, sin `strip()` ni `\s*`.
2. `resolve_audit_database_url()`: `database = parsed.database or ""`; rechazo `audit_pg_database_not_allowed:{database}` si `database != database.strip()`, antes de aplicar `AUDIT_PG_DATABASE_PATTERN`.
3. `_verify_destination_and_readonly()`: `actual_db = str(actual or "")`, comparación exacta con `expected_db`.
4. `with_audit_readonly_session()`: `expected_db = make_url(url).database or ""`, sin `strip()`; la validación sigue antes de `_create_audit_engine`.

Pruebas en `apps/api-python/tests/test_auto_identity_audit_db_snapshot.py` (+89 líneas): 8 casos de espacios literales (espacio, tabulador, LF, CR en ambos extremos del nombre), 3 casos de espacios exteriores en la URL, rechazo antes de crear engine con `create_async_engine` sustituido por una función que falla y callback no invocado, y rechazo de nombre efectivo con espacio inicial en la verificación de destino.

## 3. Resultados locales observados sobre `1a4248c3`

| Comprobación | Comando | Resultado observado | Evidencia |
| --- | --- | --- | --- |
| Configuración DB | `uv run --no-sync pytest apps/api-python/tests/test_auto_identity_audit_db_snapshot.py -q -rs -p no:cacheprovider` | **48 passed in 1.73s**, exit 0, 0 skips | `logs/A01_db_snapshot.log` |
| Suite hermética A-01 (4 ficheros) | `pytest` de 4 ficheros (sin `test_auto_identity_audit_pg.py`) | **94 passed in 22.51s**, exit 0, 0 skips | `logs/A01_hermetic_suite.log` |
| PostgreSQL aislado | `uv run --no-sync pytest apps/api-python/tests/test_auto_identity_audit_pg.py -q -rs -p no:cacheprovider` | **3 passed in 1.92s**, exit 0, 0 skips | `logs/A01_pg_isolated.log` |
| Suite A-01 completa (5 ficheros) | `pytest` de los 5 ficheros del job `a01-audit-pg` | **97 passed in 25.13s**, exit 0, 0 skips | `logs/A01_full_suite.log` |
| Ruff | `uv run --no-sync ruff check packages/py apps/api-python --config pyproject.toml` | **All checks passed!**, exit 0 | `logs/ruff.log` |
| Import-linter | `uv run --no-sync lint-imports --config packages/py/.importlinter` | **Contracts: 4 kept, 0 broken**, exit 0 | `logs/import_linter.log` |
| Mypy local | `uv run --no-sync mypy packages/py apps/api-python` | **NOT_RUN** por limitación de entorno: `ImportError: DLL load failed while importing mypy` (directiva de Control de aplicaciones); se contrasta con el job remoto `quality` | `logs/mypy.log` |

Entorno: `AUTO_AUDIT_PG_DATABASE_URL=postgresql+psycopg://bolsa:bolsa_dev@localhost:5432/bolsa_v1_audit_a01`, `DATABASE_URL=postgresql://bolsa:bolsa_dev@localhost:5432/bolsa_v1_audit_a01` (pytest), `AUTO_AUDIT_PG_REQUIRED=1`, `PYTHONDONTWRITEBYTECODE=1`; PostgreSQL 16-alpine local en el puerto 5432.

## 4. Evidencia CLI

La CLI `auto_identity_audit.py --db` se ejecutó **sin** `DATABASE_URL` en el proceso, usando solo `AUTO_AUDIT_PG_DATABASE_URL`:

| Caso | Exit | Observable | `evidenceHash` | Artefacto |
| --- | ---: | --- | --- | --- |
| Run 1 base aislada | 2 | `overall=FAIL`; `issues=[identity_catalog_empty, identity_layer_unavailable:bindings]`; `code.sha=1a4248c3...`; `dirty=false` | `sha256:b83fb994557f47d5a5252d9e18b1fab734362f24bb61856e68fc414236691747` | `artifacts/auto_identity_audit.db.json` |
| Run 2 reproducibilidad | 2 | `report` idéntico a run 1 y mismo `evidenceHash` (solo difiere `generatedAtUtc`) | `sha256:b83fb994557f47d5a5252d9e18b1fab734362f24bb61856e68fc414236691747` | `artifacts/auto_identity_audit.db.run2.json` |
| Rechazo URL con espacio inicial | 2 | `identity_source_unavailable:AuditDatabaseError:audit_pg_url_invalid`; sin conexión ni engine | `sha256:52aaf73005407954e170f48670d2c6b06ed9f242017b90650df42fc1dade79d9` | `artifacts/auto_identity_audit.reject_outer_space_url.json` |
| Rechazo base con espacio literal | 2 | `identity_source_unavailable:AuditDatabaseError:audit_pg_database_not_allowed: bolsa_v1_audit_a01`; sin conexión ni engine | `sha256:3dd26cd779fc722d583b7eee9ad3afe6dfd49805eadfcd4830f6be7dff01aad0` | `artifacts/auto_identity_audit.reject_space_db.json` |
| Rechazo base con espacio codificado `%20` | 2 | `identity_source_unavailable:AuditDatabaseError:audit_pg_database_not_allowed:bolsa_v1_audit_a01%20`; sin conexión ni engine | `sha256:f4ce5b6904ca6b34ba544583944267b48c0b87daf07508c20640ee3e47e6584a` | `artifacts/auto_identity_audit.reject_encoded_space_db.json` |

El `overall=FAIL` sobre base aislada vacía es el comportamiento fail-closed esperado (`bindings` no medida) y no constituye un PASS de A-01. Los cinco artefactos declaran `report.code.sha=1a4248c36d90c3ea98477490cc9ab7bd55cf8e68` y `report.code.dirty=false`.

## 5. CI remoto sobre `1a4248c3`

| Workflow | Ejecución | `headSha` | Estado / conclusión |
| --- | ---: | --- | --- |
| Python CI | `50018073857` | `1a4248c36d90c3ea98477490cc9ab7bd55cf8e68` | `completed` / `success`, 6/6 jobs en `success` (`quality`, `a01-audit-pg`, `auto-v2-durable-pg`, `grammar-discovery-pg`, `lifecycle-pg`, `paper-forward-pg`) |
| Fase 2 scientific | `50018074016` | `1a4248c36d90c3ea98477490cc9ab7bd55cf8e68` | `completed` / `success` (`fase2-battery` en `success`) |

El auditor observó `quality` y `auto-v2-durable-pg` en ejecución al consultar GitHub; ambos finalizaron en `success`. Los JSON de ambas ejecuciones están en `artifacts/ci_python_run_50018073857.json` y `artifacts/ci_fase2_run_50018074016.json`.

## 6. Dictamen de campaña y límites

- **H-A01-ISO-02:** PASS técnico provisional independiente registrado sobre `1a4248c3`; técnicamente resuelto para el defecto concreto, sujeto a registro (este acto).
- **A-01:** sigue sin cierre formal; no se aplica adjudicación en la matriz maestra.
- No se modificó `main`, ni PR #132, ni campañas previas, ni `package.json`/CHANGELOG/`docs/CURRENT_SYSTEM.md`; no se creó tag.
- Mypy local no fue reproducible por bloqueo de DLL del entorno; el contraste remoto es el job `quality` en verde.
- La auditoría independiente corresponde al dictamen enlazado; esta campaña solo registra el dictamen y su evidencia reproducible.

## Decisión de activación

**NO AUTORIZADA.** Gate 0 `BLOCKED`; PR #132 no aprobada; Ruta B no autorizada; AUTO/PAPER no autorizado; workers `OFF`; dinero real no autorizado.
