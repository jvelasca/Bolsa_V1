# Ficha de cierre A-01 — borrador no vinculante

- **Fecha:** 2026-12-17
- **ID de requisito:** `A-01`
- **Naturaleza:** borrador de trabajo, **no vinculante**, con los campos del protocolo §4. **No es una ficha de cierre válida, no aplica adjudicación y no modifica la matriz maestra.**
- **Estado que conserva:** `A-01` **NO CERRADO**; `closureApplied=false`; matriz maestra `0/65`; Gate 0 PIT histórico `BLOCKED`; PR #132 no aprobada; Ruta B no autorizada; AUTO/PAPER no autorizado; workers `OFF`; dinero real no autorizado; decisión de activación **NO AUTORIZADA**.

---

## 1. Ficha de registro (campos del protocolo §4)

| Campo | Contenido del borrador |
| --- | --- |
| ID de requisito | `A-01` |
| Requisito y criterio de cierre | «Identidad canónica consistente en todos los subsistemas; casing, colisiones y ambigüedad fail-closed». Criterio de matriz: `auto_identity_audit.py` read-only con JSON reproducible y `overall=PASS`; falla cerrada ante identidad ausente/ambigua; suites de identidad PG PASS en BD aislada (`docs/engineering/auditoria-maestra-auto-2026-12-16.md`, fila `A-01`). |
| SHA auditado | Código y pruebas: `1a4248c36d90c3ea98477490cc9ab7bd55cf8e68` (`1a4248c3`), rama `feat/dia-d-por-valor-simulador`, fecha de commit 2026-12-17T10:12:55+01:00, `dirty=false` en la generación de la evidencia original; paquete `2.11.248-beta` según audit-pack de `H-A01-ISO-02` (sin bump en este acto). Evidencia: commit `1d0a8892650b3568318aecd4de9f04497a5d7f49` (`1d0a8892`), hijo directo de `1a4248c3`. |
| Atribución | Rama local `feat/dia-d-por-valor-simulador`, por delante de `main` `04796120dc9148faea3963c9b0f295ce0d3a6d8b`; no es la PR #132 (`41532bd1`, rama `feat/dia-d-por-valor-simulador-funcional`). La corrección de `H-A01-ISO-02` modifica `packages/py/infrastructure/src/bolsa_infrastructure/database/audit_pg.py` y `apps/api-python/tests/test_auto_identity_audit_db_snapshot.py`; la corrección acumulada de `H-A01-ISO-01`/`H-A01-ISO-02` afecta a los mismos dos ficheros (+207/-9 desde `cc1f031f`). El commit de evidencia `1d0a8892` no contiene código fuente. |
| Prueba reproducible (positiva) | Registrada en `validation_campaigns/auto-wave1-a01-h-iso-02-2026-12-17/` sobre `1a4248c3`: `pytest apps/api-python/tests/test_auto_identity_audit_db_snapshot.py -q -rs -p no:cacheprovider` → 48 passed, 0 skipped, exit 0; suite hermética A-01 (4 ficheros) → 94 passed, 0 skipped, exit 0; PostgreSQL aislado (`apps/api-python/tests/test_auto_identity_audit_pg.py`) → 3 passed, 0 skipped, exit 0; suite A-01 completa (5 ficheros) → 97 passed, 0 skipped, exit 0; `ruff` PASS; `lint-imports` 4 contratos kept, 0 broken. CI remoto sobre `1a4248c3`: `Python CI` run `50018073857` `success` (6/6 jobs, incluido `a01-audit-pg` y `quality`) y `Fase 2 scientific` run `50018074016` `success`. Mypy local: `NOT_RUN` por limitación de entorno Windows (DLL bloqueada), contrastado con `quality` remoto. **Estos resultados están registrados en la campaña; no fueron re-ejecutados al redactar este borrador.** |
| Prueba adversaria | Registradas localmente: en `test_auto_identity_audit_db_snapshot.py`, rechazo de 14 variantes de query/fragmento, 11 nombres ambiguos, espacios/tabuladores/CR/LF en el nombre de base, espacios exteriores en la URL, `%20` final, no creación de engine con callback no invocado y rechazo de destino con espacio inicial; CLI con rechazos `audit_pg_url_query_not_allowed`, `audit_pg_not_isolated_database:bolsa_v1`, `audit_pg_url_invalid`, `audit_pg_database_not_allowed` antes de crear engine. En `auto-wave1-a01-h-iso-01-2026-12-17/` constan 84 passed/0 skipped sobre `c7a8813e` y artefactos de rechazo de query y `bolsa_v1`. **Limitación:** la auditoría adversarial independiente de `H-A01-ISO-01` sigue pendiente; no hay dictamen independiente de ese hallazgo. |
| Evidencia persistida | `validation_campaigns/auto-wave1-a01-h-iso-02-2026-12-17/` (`dictamen.md`, `checks/REQ-A-01-H-ISO-02.json`, 12 logs, 7 artefactos JSON, `hashes.sha256` con 21 entradas) y `validation_campaigns/auto-wave1-a01-h-iso-01-2026-12-17/` (`dictamen.md`, `checks/REQ-A-01-H-ISO-01.json`, `hashes.sha256` con 17 entradas). Fecha UTC de campaña: 2026-12-17. Verificación local de integridad: 311/311 hashes de campañas y 159/159 entradas de manifiestos `auto-rev`; 21/21 y 19/19 en `H-A01-ISO-02`, sin modificar campañas. Hashes de ejemplo de `H-A01-ISO-02`: `artifacts/auto_identity_audit.db.json` = `d7c9e22d5d51010388cd3c6a0b71e6d34730d8f7e3fd375baa6a0bfa6d91fe62`; `logs/A01_full_suite.log` = `07d3dac8fdb49a97d82d8251e6b2055ad5c1cd2562f49a3e4fe9bef2799df547`; `dictamen.md` y `checks/REQ-A-01-H-ISO-02.json` están cubiertos por `hashes.sha256`. Responsable técnico: módulo de identidad canónica AUTO / infraestructura de auditoría PostgreSQL. Verificador independiente: auditoría independiente de solo lectura registrada para `H-A01-ISO-02`; **pendiente** para `H-A01-ISO-01`. La verificación local de coherencia no es un verificador independiente sustituto. |
| Estado de la comprobación | **INCONCLUSIVE / NO CERRADO** (propuesta no vinculante). `H-A01-ISO-02` tiene PASS técnico provisional registrado; `A-01` en conjunto no cumple el criterio literal de cierre (`overall=PASS` no demostrado; `H-A01-ISO-01` sin auditoría independiente; cobertura transversal de las 14 capas no evidenciada con datos aislados/consistencia completa). |
| Dependencia | Matriz `A-01`: «Catálogo canónico y correspondencia entre OHLCV, sector PIT, trials, propuestas, bindings, fills y evidencias; Gate 0 G0-PIT-10/11». Gate 0 PIT histórico permanece `BLOCKED`/`NOT_PASSED` (`operability_runs/gate0-audit-2026-12-15/manifest.json`); el `identity-estudio` histórico con `G0-PIT-10/11` PASS sobre el universo ESTUDIO no desbloquea Gate 0 ni el cierre de `A-01`. La capa `bindings` carece de fuente durable en el esquema actual (ver `docs/engineering/ficha-brecha-overall-pass-a01-2026-12-17.md`). |
| Responsable técnico | Módulo de identidad canónica AUTO y capa de auditoría PostgreSQL (`packages/py/application/src/bolsa_application/auto_identity_audit.py`, `packages/py/infrastructure/src/bolsa_infrastructure/database/audit_pg.py`, CLI `apps/api-python/scripts/auto_identity_audit.py`), custodia de evidencia en `validation_campaigns/`. |
| Fecha de verificación y veredicto | 2026-12-17. Veredicto de este borrador: **NO CERRADO**; `closureApplied=false`. Observaciones y limitaciones: mypy local `NOT_RUN` por entorno (cubierto por CI remoto); auditoría independiente de `H-A01-ISO-01` pendiente; `overall=PASS` no demostrado; verificación local de integridad no re-ejecuta pruebas ni CI. |
| Decisión de activación | **NO AUTORIZADA / no aplica**. Separada de cualquier aceptación técnica; Gate 0 `BLOCKED`; PR #132 no aprobada; Ruta B no autorizada; AUTO/PAPER no autorizado; workers `OFF`; dinero real no autorizado. |

---

## 2. Contraste con las condiciones de cierre del protocolo §3.2

| # | Condición | Estado en este borrador |
| ---: | --- | --- |
| 1 | SHA de atribución inequívoco (árbol limpio o `dirtyDiffHash` declarado) | **Cumplida para la evidencia registrada**: `1a4248c3` con `dirty=false` en generación; `1d0a8892` como commit de evidencia; rama distinta de `main` y de PR #132. La redacción de este borrador añade documentación nueva no rastreada y no pretende modificar los hashes de las campañas. |
| 2 | Prueba reproducible ejecutada con `PASS` en las condiciones exigidas | **Parcial / registrada, no re-ejecutada en este acto**: constan 48/94/3/97 passed y CI remoto `success` sobre `1a4248c3`; no se re-ejecutaron pruebas ni CI al redactar este borrador. |
| 3 | Prueba adversaria específica con fallo seguro | **Parcial**: existen pruebas y artefactos de rechazo para query/fragmento, nombres ambiguos, espacios, `%20`, URL exterior, `bolsa_v1` y no creación de engine; la auditoría adversarial independiente de `H-A01-ISO-01` está pendiente y no consta dictamen independiente. |
| 4 | Evidencia persistida, hasheada, fechada y enlazada al ID | **Cumplida localmente** para las campañas existentes: `hashes.sha256` de ambas campañas, REQ, logs y artefactos; 311/311 hashes de campañas y 159/159 entradas `auto-rev` verificados en solo lectura. |
| 5 | Criterio de cierre y dependencias cerradas o que no bloqueen | **No cumplida**: `overall=PASS` no demostrado; `bindings` sin fuente durable; cobertura transversal de las 14 capas no evidenciada; Gate 0 `BLOCKED` y dependencia declarada `G0-PIT-10/11`; `H-A01-ISO-01` pendiente de auditoría independiente. |
| 6 | El cierre no implica autorización de activación ni cambia PR #132, dinero real o límites | **Se conserva**: no se autoriza activación, merge de PR #132, Ruta B, AUTO/PAPER, workers ni dinero real. |

Conclusión: al faltar condiciones de §3.2 (en particular el criterio literal `overall=PASS`, la auditoría independiente de `H-A01-ISO-01` y la cobertura transversal), `A-01` **no puede pasar a `CERRADO`**. Se conserva su estado anterior en la matriz y `0/65`.

---

## 3. Condiciones de un cierre futuro (no aplicadas)

1. **Auditoría adversarial independiente de `H-A01-ISO-01`** sobre `c7a8813e` + `1a4248c3` (o el SHA que se decida), según `docs/engineering/audit-pack-a01-h-iso-01-c7a8813e-1a4248c3-2026-12-17.md`; registrar dictamen sin modificar la matriz.
2. **Cerrar la brecha de `overall=PASS`**: obtener una ejecución `--db` read-only reproducible sobre base aislada con `overall=PASS`, exit 0 y evidencia hasheada, lo que requiere fuente durable de `bindings` y datos/capas consistentes, o una decisión de gobernanza explícita sobre el criterio (no tomada aquí). Ver `docs/engineering/ficha-brecha-overall-pass-a01-2026-12-17.md`.
3. **Demostrar cobertura transversal de A-01** en los subsistemas AUTO y la correspondencia de capas exigida; documentar la relación con `G0-PIT-10/11` y el estado de Gate 0.
4. **Adjudicación formal de gobernanza** con ficha válida de §4 del protocolo, revisión documentada y sin activar nada.

---

## 4. Referencias y límites

- Verificación local independiente: `docs/engineering/verificacion-local-independiente-a01-h-iso-02-2026-12-17.md`.
- `H-A01-ISO-02`: `validation_campaigns/auto-wave1-a01-h-iso-02-2026-12-17/dictamen.md`, `checks/REQ-A-01-H-ISO-02.json`, `docs/engineering/auditoria-independiente-a01-h-iso-02-1a4248c3-2026-12-17.md`.
- `H-A01-ISO-01`: `validation_campaigns/auto-wave1-a01-h-iso-01-2026-12-17/dictamen.md`, `checks/REQ-A-01-H-ISO-01.json`, `docs/engineering/audit-pack-a01-h-iso-01-c7a8813e-1a4248c3-2026-12-17.md`.
- Matriz y protocolo: `docs/engineering/auditoria-maestra-auto-2026-12-16.md`, `docs/engineering/protocolo-revision-aceptacion-auto-2026-12-16.md`.

Este borrador no modifica código, tests, migraciones, gobernanza, matriz ni campañas existentes. No autoriza activación alguna.
