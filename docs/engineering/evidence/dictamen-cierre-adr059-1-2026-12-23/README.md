# Contraste del dictamen actualizado — ADR-059.1 — 2026-12-23

Contraste de solo lectura entre el [dictamen recibido](./dictamen-recibido.md), el código y los expedientes de 059.1.
El dictamen declaró basarse en la verificación comunicada, no en una inspección independiente del repositorio.
Esta revisión sí inspecciona el código y los expedientes.

Los expedientes previos [`adr059-1-alimentacion-diagnostico-2026-12-23`](../adr059-1-alimentacion-diagnostico-2026-12-23/) y [`adr059-1-verificacion-cierre-2026-12-23`](../adr059-1-verificacion-cierre-2026-12-23/) no se reescribieron.
No se cambiaron umbrales 60/40, T1, pack, fórmulas ni estados de ADR-058. No hay hipótesis ni promoción. AUTO/PAPER/LIVE siguen apagados.
Este ciclo no arrancó la API ni los workers, no aplicó Alembic `085` y no consultó la base local.

## Constancia de esta revisión

| Comprobación | Resultado |
| --- | --- |
| Batería 059.1 | [`pytest-results.txt`](./pytest-results.txt): **73 passed** |
| Goldens del pack ADR-058 | [`goldens-results.txt`](./goldens-results.txt): **32 passed**. La cadena documental de goldens sigue cerrada |
| Replay publicado | Recuento recalculado desde los JSON de [`adr059-1-verificacion-cierre-2026-12-23`](../adr059-1-verificacion-cierre-2026-12-23/). El motor de ficha no se relanzó |
| Dictamen recibido | Conservado en [`dictamen-recibido.md`](./dictamen-recibido.md). No se reescribió |
| Head Alembic en código | `085_analysis_outcome_feed` |
| Persistencia local de `085` | No aplicada en este ciclo. No se consultó `alembic_version` |
| ADR-059.2 | No abierto |
| AUTO / PAPER / LIVE | Siguen fuera |

## Veredicto

El dictamen actualizado retira las cuatro reservas del [dictamen provisional](../adr059-1-verificacion-cierre-2026-12-23/dictamen-recibido.md). El repositorio sostiene ese cierre funcional.

ADR-059.1 queda funcionalmente verificado. El cierre funcional y la persistencia local de `085` siguen siendo estados distintos. Arrancar la API, el scheduler o el queue worker aplicaría `085` por `database_bootstrap`. Ese arranque no forma parte de este contraste.

## 1. Matriz del dictamen contrastada

| Control | Dictamen | Código / expediente | Veredicto de esta revisión |
| --- | --- | --- | --- |
| Reconstrucción temporal | PASS | [`_effective_row`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/learning_feed_v1.py) corta por `diagnosisAsOf`, `asOfBarDate` y `resolvedBarDate`. El corte declara que no filtra por `updated_at` ni por `fedAt`. Prueba `test_merge_then_as_of_reconstructs_open_window_without_using_updated_at` | Cumple |
| Idempotencia y correcciones | PASS | `test_reprocess_does_not_duplicate_history_or_episodes`, `test_closed_outcome_correction_keeps_trace_and_identity`, `test_evidence_change_on_closed_card_is_not_dropped`, `test_feed_transition_keeps_history_and_does_not_rewrite_publication` | Cumple |
| Independencia estadística | PASS | Replay actual: BBVA 248 cerradas / 21 episodios / `independentObservations=false`; SAN 247 / 21 / `false`. Prueba `test_overlap_reports_raw_n_and_non_overlapping_episodes` | Cumple |
| Tratamiento de estados y ventanas | PASS | EN CURSO no entra en la tasa de error. INCONCLUSIVE no se fuerza a acierto ni a fallo. Un cierre sin fecha de resolución queda en `resolutionDateGaps`. SAN al 2026-12-23 conserva `SAN.MC-324-2026-04-20` abierta | Cumple |
| Batería ADR-059.1 | 73 passed | Reejecutada en este ciclo: **73 passed** | Cumple |
| Goldens ADR-058 | 32 passed | Reejecutados en este ciclo: **32 passed** | Cumple |
| Integridad de ficha publicada | Sin modificaciones comunicadas | [`diagnosis-bbva.json`](../adr059-1-verificacion-cierre-2026-12-23/diagnosis-bbva.json) y el resto de replays declaran `modifiesPublication=false`, `modifiesThresholds=false`, `promotesImprovement=false`, `activationAllowed=false`. ADR-058 permanece el contrato de medición | Cumple |
| Migración 085 en base local | No aplicada | Este ciclo no arrancó procesos que migren ni consultó la base. Los expedientes previos ya declaraban `085` no aplicada. La persistencia local sigue pendiente | Pendiente, operación independiente |
| ADR-059.2 | No abierto | No hay recorte de hipótesis implementado. Este contraste no lo abre | Cumple el alcance |

## 2. Reconstrucción temporal

El diagnóstico reconstruye el conocimiento de mercado en `diagnosisAsOf`. Si `resolvedBarDate` es posterior al corte, la ficha vuelve a EN CURSO y permanece en `openWindows`.

Replay BBVA al `2025-04-09`: [`diagnosis-bbva-asof-2025-04-09.json`](../adr059-1-verificacion-cierre-2026-12-23/diagnosis-bbva-asof-2025-04-09.json) deja abierta `BBVA.MC-64-2025-04-09`. La ficha auditada está hoy `invalidated` en [`cards-bbva-mc.json`](../auditoria-ficha-v2-2026-12-23/cards-bbva-mc.json). Al `2025-04-02`, `BBVA.MC-59-2025-04-02`, hoy `target_hit`, vuelve a EN CURSO.

En SAN al `2025-04-09` quedan abiertas `SAN.MC-63-2025-04-08` y `SAN.MC-64-2025-04-09`, hoy invalidadas.

[`reconstruccion-temporal.json`](../adr059-1-verificacion-cierre-2026-12-23/reconstruccion-temporal.json) coincide con esos recuentos.

## 3. Independencia estadística

| Recuento al 2026-12-23 | BBVA | SAN |
| --- | ---: | ---: |
| Cerradas operables | 248 | 247 |
| Ventanas solapadas | 247 / 248 | 246 / 247 |
| Episodios no solapados | 21 | 21 |
| `independentObservations` | false | false |

N=248 no equivale a 248 observaciones independientes. El hit rate por episodio es un control conservador, no la tasa oficial de ADR-058 §16. Esa separación debe seguir visible si más adelante se formulan hipótesis.

## 4. Migración 085: riesgo de arranque

[`main.py`](../../../../apps/api-python/src/bolsa_api/main.py), [`scheduler_worker.py`](../../../../apps/api-python/src/bolsa_api/workers/scheduler_worker.py) y [`queue_poll_worker.py`](../../../../apps/api-python/src/bolsa_api/workers/queue_poll_worker.py) llaman a `database_bootstrap`. Ese arranque ejecuta `ensure_migrated()` hasta `head`. Mientras `085` siga pendiente en la base local, iniciar esos procesos modifica el esquema.

Antes de cualquier arranque o persistencia habrá que comprobar:

- Identidad y destino exacto de la base
- Estado de Alembic y migraciones anteriores (`084_tech_analysis_cards`)
- Tablas, índices o restricciones incompatibles con `analysis_outcome_feed`
- Precondiciones y permisos
- Copia recuperable y `downgrade` a `084`
- Confirmación posterior de `alembic_version` y del ledger

La validación precede a cualquier operación que pueda modificar la base local. No se arranca la API solo para comprobar si todo funciona.

## Qué no se hizo

- Aplicar o revertir Alembic `085` en la base local
- Arrancar API, scheduler o queue worker
- Consultar la base local
- Abrir ADR-059.2, formular hipótesis o cambiar parámetros
- Cambios de ADR-058
- Worker AUTO, PAPER o LIVE
- Reescribir los expedientes previos ni el dictamen recibido

## Siguiente

ADR-059.1 queda cerrado en lo funcional. La persistencia local de `085` es la decisión pendiente, con la checklist anterior. ADR-059.2 permanece sin abrir hasta esa decisión. El bucle B sigue siendo el único camino de promoción. AUTO sigue fuera.
