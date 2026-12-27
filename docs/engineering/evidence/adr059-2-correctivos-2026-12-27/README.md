# ADR-059.2 — Correctivos RB y DB (2026-12-27)

**Rama:** `feat/adr-059-2-cierre-funcional`  
**Objeto:** cerrar los dos puntos PARTIAL de la reauditoría independiente del
cierre funcional ADR-059.2:

1. **ADR-059.2-RB** — contrato de rollback preciso y auditado, separado de la
   promoción.
2. **ADR-059.2-DB** — aislamiento del ledger vivo acreditado con permisos
   efectivos de PostgreSQL y pruebas negativas reales.

El dictamen recibido se conserva en
[`dictamen-reauditoria-adr059-2-2026-12-27/dictamen-recibido.md`](../dictamen-reauditoria-adr059-2-2026-12-27/dictamen-recibido.md).
No se reescribió la evidencia del cierre funcional anterior
([`adr059-2-cierre-funcional-2026-12-26`](../adr059-2-cierre-funcional-2026-12-26/README.md)).

## Referencias de artefacto (sin mezclar)

- Primera ejecución del ciclo: `artifactHash`
  `759a1461e0569c7919ed303c11ae12b0a704dfd5b101ff1568770e7274255915`.
- Ejecución sobre árbol limpio `S`
  (`2d412366982a63e72fe852fa9ac5cb49bf243474` / commit `534a7e2f`), con bytes
  CRLF preservados por `.gitattributes`: `artifactHash`
  `fda384d7e68651c28419e82e531bbd915a94f24968fef65d24fc21f9854d0fcd`.
- Ambas referencias quedan documentadas por separado; el corpus congelado, su
  manifiesto y `run_research_cycle.py` no se modificaron en estos correctivos.

## ADR-059.2-RB — Rollback gobernado

### Contrato

- Migración `088_profile_rollbacks` crea `analysis_profile_rollbacks`
  append-only con `id`, `from_version_id`/`to_version_id` (FK `RESTRICT`),
  números de versión, `relation='ancestor_restore'`, `target_parameter_hash`,
  `actor`, `reason` y `created_at`.
- `SqlAlchemyTechnicalAnalysisRepository.rollback_profile_version` es el único
  camino de rollback:
  - exige `from_version_id` igual a la versión activa real;
  - exige que `target_version_id` sea antepasado de la activa siguiendo
    `parent_version_id` (fue promovida antes; rechaza ramas no ancestras, la
    activa y versiones superiores);
  - recalcula `profile_parameter_hash` del destino y aborta si no coincide con
    el `parameter_hash` almacenado;
  - mueve el puntero activo y registra el evento; no crea versiones ni toca
    propuestas/experimentos.
- El veto que restaura el padre usa el mismo camino gobernado con actor y motivo
  explícitos.
- La API exige `fromVersionId`, `targetVersionId` y `reason`; el actor se toma
  de `get_request_principal(request)`, nunca del cliente.
- El panel web envía `fromVersionId = activeVersion.id`,
  `targetVersionId = activeVersion.parentVersionId` y un motivo explícito.

### Pruebas RB

- Unitarias/aplicación:
  `packages/py/application/tests/test_technical_analysis_profile_versions.py`.
- API: `apps/api-python/tests/test_instrument_technical_analysis_route.py`.
- Web: `apps/web/src/features/trading/technical-analysis-card.test.tsx`.
- PostgreSQL real (base scratch, migración 088 aplicada y evento persistido):
  `packages/py/infrastructure/tests/test_adr059_2_rb_rollback_pg.py`.
- Comandos:

```powershell
.\.venv\Scripts\python.exe -m pytest `
  packages\py\application\tests\test_technical_analysis_profile_versions.py `
  apps\api-python\tests\test_instrument_technical_analysis_route.py `
  packages\py\infrastructure\tests\test_alembic_global_head_and_revision_id_length.py -q

pnpm --filter @bolsa/web exec vitest run `
  src/features/trading/technical-analysis-card.test.tsx
pnpm --filter @bolsa/web run typecheck
```

Resultado: **18 passed** (Python unit/API/Alembic), **7 passed** (web),
typecheck sin errores.

## ADR-059.2-DB — Aislamiento por permisos efectivos

Evidencia detallada en
[`adr059-2-db-2026-12-27/README.md`](../adr059-2-db-2026-12-27/README.md) y
[`evidence.json`](../adr059-2-db-2026-12-27/evidence.json).

- Rol versionado sin privilegios elevados, con `SELECT` solo en las cinco tablas
  de investigación y sin permisos sobre el ledger vivo.
- Prueba contra PostgreSQL 16 real en contenedor desechable
  (`postgres:16-alpine`, puerto alternativo `55432`):
  `packages/py/infrastructure/tests/test_adr059_2_db_isolation_pg.py` y
  `packages/py/infrastructure/tests/test_adr059_2_rb_rollback_pg.py`.
- Resultado conjunto PG: **7 passed** (incluye `test_086_analysis_profile_versions_pg.py`),
  con `ADR059_2_RB_PG_REQUIRED=1` y `ADR059_2_DB_PG_REQUIRED=1`.
- 34/34 intentos negativos rechazados con `SQLSTATE 42501`
  (`InsufficientPrivilege`); snapshot completo antes/después idéntico:
  `c8aa9a9c507c62f588c87b3de960ac378c543618ab9182b3cc6c92191d89ee16`.
- Job `lifecycle-pg` de `.github/workflows/python-ci.yml` ejecuta ambos tests con
  guard fail-if-skipped.

## Gobernanza

- `main`, tags, PR #133/#134 y ledger vivo sin tocar; contenedor PostgreSQL
  desechable eliminado tras la certificación.
- `activationAllowed=false`; AUTO/PAPER/LIVE siguen deshabilitados.
- Sin cambios en el corpus replay congelado ni en el artefacto del ciclo.

## Cierre tras el dictamen de 2026-12-27

El dictamen recibido sobre estos correctivos es **7 PASS · 0 PARTIAL · 0 FAIL**
(cierre funcional completo ADR-059.2), archivado en
[`dictamen-cierre-funcional-adr059-2-2026-12-27`](../dictamen-cierre-funcional-adr059-2-2026-12-27/README.md).

- **ADR-059.2-RB cerrado:** rollback gobernado separado de promoción, con
  ancestro, integridad, actor, motivo y auditoría append-only.
- **ADR-059.2-DB cerrado:** aislamiento acreditado con rol PostgreSQL real de
  solo lectura, 34/34 intentos negativos rechazados y snapshot inmutable; la
  garantía queda referida al entorno probado y debe reverificarse si cambia el
  aprovisionamiento o el esquema.
- **Resultado de aprendizaje:** mecanismo verificado; mejora empírica **NO
  DEMOSTRADA**; 0 hipótesis confirmadas; sin promoción de perfil.
- **Gobernanza intacta:** `activationAllowed=false`; AUTO/PAPER/LIVE
  deshabilitados; `main`, tags, ledger vivo y corpus congelado sin tocar.
