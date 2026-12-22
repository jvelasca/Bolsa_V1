# Dictamen preliminar recibido — `v2.88.250-beta`

> **Naturaleza:** expediente de **entrada**. Copia el dictamen externo preliminar del 2026-12-22.
> **No** es el dictamen de la parte autora. **No** reescribe el tag.
> **Objeto anclado:** tag anotado `v2.88.250-beta` → commit `444760fa0457091efd12e1c09efb2605c9fb951b` · package `2.11.250-beta`.
> **Resultado recibido:** **NO CERTIFICABLE**. El tag permanece inmóvil.

---

## Identidad

| Elemento | Valor declarado por el auditor |
| --- | --- |
| Tag | `v2.88.250-beta`, anotado, no movido |
| Commit | `444760fa0457091efd12e1c09efb2605c9fb951b` |
| Package | `2.11.250-beta` |
| Tag anterior | `v2.88.247-beta` → `04796120` |
| `main` | `04796120dc9148faea3963c9b0f295ce0d3a6d8b` |
| PR #133 | OPEN, sin fusionar |
| Distancia entre tags | 68 commits, sin divergencia respecto a la base |
| Firma del commit | unsigned (`verified=false`) |

El auditor fija el objeto en el tag. No lo mezcla con `main`, con PR #133 ni con commits posteriores.

## CI del tag

Release tag CI [`51045833600`](https://github.com/jvelasca/Bolsa_V1/actions/runs/51045833600): **failure**.

- `lifecycle-pg`: fallan los tests PostgreSQL de ciclo de vida y los controles que impiden omitirlos.
- `playwright (mock E2E)`: fallan siete casos de navegador mock.
- `certify`: falla al agregar resultados obligatorios.
- Los otros 11 jobs terminan correctamente; el E2E integrado opt-in queda omitido.

Frontend y Python verdes en el push de la rama **no** sustituyen esos gates: no ejecutan las mismas pruebas.

### PostgreSQL (tres tests)

1. `test_auto_scheduler_real_pg_zero_human_intervention`: tick con `vetoes=1`, `proposals=0`, `opened=0`.
2. `test_a9_scheduler_process_full_day_pg_zero_human`: no aparecen `ExecutionEvents`.
3. `test_a9_scheduler_process_restart_with_open_protected_position_pg`: no se produce el BUY durable previo al reinicio.

Los procesos arrancan con `AUTO_ENGINE_SIM_V2=0` y `AUTO_ENGINE_SIM_REAL_PRICE=0`. El auditor lo lee como arnés incompleto, no como prueba del motor V2.

### Playwright

Siete fallos: dos recorridos DÍA-D desde MERCADO y cinco escenarios de simulación por valor. El zoom de gráficos es flaky y se recupera; no forma parte de los siete. Causa localizada: `installAutoDailyFlowMocks` no sirve `/api/dia-d-sim/pit-preflight`; el catch-all devuelve `data: []` y la UI deja el lanzamiento deshabilitado.

El auditor pide **no** relajar el fail-closed PIT.

## Arranque

El expediente `.250` excluye el lanzador Qt, `docker restart: "no"` y los scripts locales. El auditor puede revisar `scripts/run-dev.mjs` versionado en el tag, pero no atribuirle el Qt local.

Hallazgos L-01…L-08 sobre readiness `/api/health` vs `/api/health/ready`, supervisión de workers, worker DÍA-D OFF, `dev:auto` vs `.env`, caché de migraciones, `DATABASE_URL` remota, `freePort` y apagado.

## Feedback BBVA y PIT

- H1 aislamiento por instrumento: **PASS** en código. Deuda histórica de eventos con `strategy_definition_id`.
- Script `dia_d_bbva_feedback_cleanup.py`: dry-run correcto; `--apply` **no atómico** (commit antes de reconciliar). No ejecutar `--apply` hasta corregirlo.
- H2 preflight PIT: **PASS** fail-closed. El preflight certifica datos, no la disponibilidad del worker.

## Evidencia económica

ACS, BBVA, SAN e ITX: **REFUTED**. El +22,54 % de BBVA supera el umbral interno +15 % y no supera Buy & Hold. 35 BME listos / 45 bloqueados. El preflight global `ok=false` es el resultado fail-closed esperado.

## Metadatos de Release

Tag anotado, commit unsigned, Release `immutable=false`, sin assets. El cuerpo de la Release se observó truncado, con caracteres de control, y sin mención legible del rojo de CI.

## Dictamen final recibido

**NO CERTIFICABLE — `v2.88.250-beta`.** No aplicar cierre técnico ni promover el sello. Mantener el tag como sello histórico. Cualquier corrección debe publicarse con un tag posterior.

Condiciones recibidas para un sello corrector:

1. Configurar explícitamente el modo de los tests PostgreSQL.
2. Añadir preflight PIT válido a los fixtures Playwright de éxito y conservar negativos.
3. API/UI deben conocer el estado del worker DÍA-D.
4. Corregir readiness y supervisión del lanzador; validar la BD efectiva antes de migrar.
5. Hacer atómica la limpieza BBVA.
6. Incorporar el lanzador Qt al alcance de auditoría.
7. Corregir el cuerpo de la GitHub Release.

El auditor no cambió código, tag, Release, PR, base de datos ni gobernanza.
