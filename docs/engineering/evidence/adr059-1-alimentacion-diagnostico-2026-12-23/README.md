# ADR-059.1 — Alimentación y diagnóstico — 2026-12-23

Primer recorte técnico del programa [ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md).
Pregunta: ¿puede la APP aprender de todos los desenlaces de ADR-058 sin alterar el análisis ya publicado?

No se cambiaron umbrales 60/40, T1, pack, fórmulas ni estados de ADR-058. No hay hipótesis, simulación nueva ni promoción. AUTO/PAPER/LIVE siguen apagados.
El dictamen recibido se conserva en [`dictamen-recibido.md`](./dictamen-recibido.md). No se reabrieron goldens.

## Constancia

| Comprobación | Resultado |
| --- | --- |
| Batería | [`pytest-results.txt`](./pytest-results.txt): **66 passed** |
| Goldens del pack (no reabiertos como ciclo; reejecutados en la misma batería) | incluidos en los 66; el fichero de goldens sigue en 32 casos |
| Head Alembic | `085_analysis_outcome_feed` |
| Replay de diagnóstico BBVA/SAN | [`diagnosis-bbva-san.json`](./diagnosis-bbva-san.json) · [`diagnosis-bbva.json`](./diagnosis-bbva.json) · [`diagnosis-san.json`](./diagnosis-san.json) |
| Matriz de cobertura | [`matriz-cobertura-estados.json`](./matriz-cobertura-estados.json) |
| AUTO / PAPER / LIVE | Siguen fuera |

## Qué se implementó

- Snapshot de alimentación: [`learning_feed_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/learning_feed_v1.py)
- Ledger idempotente: Alembic `085_analysis_outcome_feed`, una fila vigente por `card_id`
- Enganche en [`TechnicalAnalysisService`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py): publica, sigue y alimenta también NEUTRO, SIN OBJETIVO y SIN UMBRAL
- Diagnóstico de solo lectura: `GET /instruments/{id}/technical-analysis/diagnosis` y ledger `GET .../outcomes`
- El GET de medición de la ficha no cambia de contrato. El bucle B sigue siendo el único camino de promoción

## Cobertura de estados en la batería

La batería sintética recorre `in_progress`, `target_hit`, `threshold_held`, `threshold_pierced`, `invalidated`, `inconclusive`, `neutral`, `no_target`, `no_invalidation` y `unmeasured`.

EN CURSO no entra en la tasa de error. INCONCLUSIVE no se cuenta como acierto ni como fallo.

## Integridad temporal e idempotencia

- Un desenlace resuelto el 2026-03-10 sigue EN CURSO si `diagnosisAsOf` es 2026-03-05
- Realimentar el mismo snapshot no duplica
- El régimen se clasifica solo con barras hasta el as-of de publicación

## Replay BBVA/SAN

Fuente: fichas ya auditadas en [`auditoria-ficha-v2-2026-12-23`](../auditoria-ficha-v2-2026-12-23/). El JSON auditado no conserva votos de familia ni barras para régimen; esos cubos quedan declarados como hueco en este replay. El ledger vivo sí los calcula al alimentar.

| Recuento | BBVA | SAN |
| --- | ---: | ---: |
| Fichas alimentadas | 421 | 421 |
| Cerradas operables | 248 | 247 |
| Hit rate ADR-058 §16 | 90,73 % | 85,83 % |
| Ventanas solapadas | 247 / 248 | 246 / 247 |
| Episodios no solapados | 21 | 21 |
| Hit rate por episodio | 76,19 % | 95,24 % |
| EN CURSO | 0 | 1 |
| INCONCLUSIVE | 5 | 2 |

Esos N coinciden con la auditoría P0/P1. N=248 no equivale a 248 episodios independientes.

## Aislamiento

El diagnóstico no reescribe `publication`, no cambia umbrales y no promociona. `activationAllowed` permanece false.

## Qué no se hizo

- Hipótesis, selección de pack, ponderaciones ni optimización de periodos
- Cambios de la ficha ADR-058
- ACK inmutable ni rollback multinivel
- UI nueva
- Worker AUTO, PAPER o LIVE

## Siguiente

La verificación independiente de los cuatro puntos de cierre está en [`adr059-1-verificacion-cierre-2026-12-23`](../adr059-1-verificacion-cierre-2026-12-23/). ADR-059.2, cuando se abra, formulará hipótesis; no modificará parámetros. AUTO sigue fuera. La persistencia local de Alembic `085` no forma parte de este expediente.
