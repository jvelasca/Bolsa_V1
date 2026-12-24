# Revisión de premisas — ficha de análisis ADR-058 — 2026-12-23

Contraste de solo lectura entre el requerimiento original de la ficha, el contrato aprobado y el código de `analysis_engine_v2`.
No se cambiaron umbrales 60/40, T1, pack, fórmulas ni AUTO. El JSON original no se reescribió.

Cadena documental de goldens: **cerrada**. Esta revisión no es una duodécima incorporación de dictamen.

## Constancia de esta revisión

| Comprobación | Resultado |
| --- | --- |
| SHA-256 de [`replay-bbva-san.json`](../ficha-analisis-v2-2026-12-23/replay-bbva-san.json) | `5acd7650ac3a473bac6a16bb7e114bbf63e2503a1f79cafc8cb2d46b397e0786` (**MATCH**) |
| Batería `python -m pytest packages/py/analytics/tests/test_analysis_pack_v2_golden.py -q` | **32 passed** in 0.16s |
| Goldens | Evidencia numérica primaria. PASS numérico no certifica el repositorio ni cierra el ciclo técnico |
| Once dictámenes de goldens | Registros documentales. No son verificaciones independientes acumuladas |

El auditor de la undécima incorporación declaró no haber inspeccionado ficheros ni recalculado el hash. Esta revisión sí recalculó el hash y reejecutó los goldens.

## Tres varas

Mezclarlas produce un falso incumplimiento o un falso cierre.

1. Requerimiento original de las 13:16: estados sin definir, umbral «presentado por la IA», autoaprendizaje permanente.
2. Contrato aprobado: estrategia de las 13:23, dictamen de las 13:41 y [ADR-058](../../../adr/058-ficha-analisis-tecnico.md) v2.
3. Mejora deseada de producto: análisis útil, medible y gobernado, separado de rentabilidad y de AUTO.

**Veredicto:** la ficha cumple el contrato aprobado de medición. El texto original de autoaprendizaje silencioso no está implementado. No hay evidencia de capacidad predictiva económica, ni de selección u optimización de indicadores. Eso es el resultado buscado por ADR-058.

## 1. Estados de análisis

El texto original dejaba EN CURSO, NEUTRO, SIN OBJETIVO y SIN UMBRAL como pendientes de definir, e INVALIDADO como dos cierres por encima del umbral. Ese texto no aplica a tesis alcistas. El contrato aprobado lo corrigió.

| Premisa | Contrato aprobado | Código | Veredicto |
| --- | --- | --- | --- |
| EN CURSO | ADR-058 §11: dirección, umbral y objetivo; ventana abierta o hueco | [`outcome_v1.py:281-294`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) · [`card_v1.py:98`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py) | Cumple, ya definido |
| OBJETIVO ALCANZADO | Toque de T1 antes de dos cierres de invalidación. T2 aparte | [`outcome_v1.py:266-279`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) · [`_touched_target`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:385-387` | Cumple, con T1 como cierre. El dictamen de las 13:41 pedía «al menos un objetivo»; ADR-058 eligió T1 |
| UMBRAL CONSERVADO | Al cierre de la vela 20, sin T1, sin dos cierres adversos y sin ningún cierre más allá | [`outcome_v1.py:314-326`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) | Cumple v2. El original decía «por encima»; el motor es direccional |
| NEUTRO / SIN OBJETIVO / SIN UMBRAL | Prioridad al publicar: Neutro, luego Sin umbral, luego Sin objetivo. Nacen cerrados | [`card_v1.py:80-97`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py) | Cumple, ya definidos |
| INVALIDADO | Dos cierres consecutivos más allá del umbral, contra la tesis | [`_close_beyond`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:389-390`: alcista `close < umbral`; bajista `close > umbral` | Cumple la corrección aprobada |
| X, Y, Z | Una sola ventana `N = 20`. La vela de publicación no cuenta | [`WINDOW_BARS = 20`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:14` · [`technical_analysis_service.py:226-230`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py) | Unificados a N=20 |
| INCONCLUSIVE y UMBRAL PERFORADO | Añadidos por el dictamen de las 13:41 | Tests [`test_analysis_card_v1.py:168-191`](../../../../packages/py/analytics/tests/test_analysis_card_v1.py) | Implementados. No estaban en el requerimiento original |

Etiquetas canónicas: [`card_v1.py:20-30`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py). UI: [`technical-analysis-card.tsx:72-83`](../../../../apps/web/src/features/trading/technical-analysis-card.tsx). `INCONCLUSIVE` permanece en inglés en ambos mapas.

Huecos ya declarados en la [auditoría P0/P1](../auditoria-ficha-v2-2026-12-23/README.md), sin cambio en este ciclo:

- Camino `1h` con umbral primero: ADR-058 §10 vs [`outcome_v1.py:234`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py). El replay BBVA/SAN tenía `hourlyBars=0`. No hay test de `threshold_first`.
- OpenAPI del GET es `additionalProperties: true` ([`openapi.json:40306-40310`](../../../../apps/web/api/openapi.json)). El contrato HTTP no enumera estados.
- La UI muestra la evidencia del desenlace y no una glosa fija de que perforado, invalidado y conservado son desenlaces distintos.
- Calendario laborable sin festivos BME ([`weekday_session_dates`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:329-337`). Un festivo sin barra deja la ficha EN CURSO.

## 2. Análisis frente a sistema de trading

| Premisa | Código / contrato | Veredicto |
| --- | --- | --- |
| Dirección única, umbral y objetivos | [`card_v1.py:73-97`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py) · [`levels_v1.py:55-114`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/levels_v1.py) | Cumple |
| La ficha no es una orden | [`instrument_technical_analysis.py:1`](../../../../apps/api-python/src/bolsa_api/api/v1/routes/instrument_technical_analysis.py) · [`technical-analysis-card.tsx:204-205`](../../../../apps/web/src/features/trading/technical-analysis-card.tsx) | Cumple |
| Dictamen y plan operativo siguen aparte | ADR-058 §1 · PROJECT_PREMISES §6.4 | Cumple |
| Producto long-only; ficha bajista se mide y no abre cortos | ADR-058 §15 | Cumple |
| El LLM no fija umbral, objetivo ni estado | [`card_v1.py:1`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py) · ADR-058 §2 · [RFC-007](../../../rfc/007-ai-governance.md) | Cumple |
| AUTO / PAPER / LIVE apagados | ADR-058 estado | Cumple |

El umbral lo calcula el motor determinista (mínimo/máximo estructural, SuperTrend, PSAR). El texto original atribuía el umbral a «la IA». El contrato aprobado lo asigna al motor.

La mejora económica **no** está demostrada. Replay BBVA/SAN ([expediente](../ficha-analisis-v2-2026-12-23/README.md)):

| Valor | N | Hit rate | Expectancy de referencia | R:R medio T1 |
| --- | ---: | ---: | ---: | ---: |
| BBVA | 248 | 90,73 % | +0,0433 R | 0,1769 |
| SAN | 247 | 85,83 % | −0,0229 R | 0,1957 |

Casi todas las ventanas de 20 velas se solapan. T1 es el pivot más cercano: la mayoría de aciertos ocurren en la primera vela posterior. SAN deja visible el caso del contrato: acierto alto y expectancy de referencia negativa.

## 3. Optimización / autoaprendizaje

El texto original pedía autooptimización permanente tras cada análisis e integración automática. El contrato aprobado lo sustituyó por el bucle B: simular, validar, ACK humano.

Lo que sí existe:

- Tras cerrar una ficha operable, si no hay propuesta `awaiting_ack` y hay ≥ 120 barras, se evalúan candidatos de umbral `(65,35)`, `(70,30)`, `(55,45)` ([`improvement_v1.py:16`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/improvement_v1.py) · [`technical_analysis_service.py:144-159`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py)).
- El disparo **no** es cada análisis. NEUTRO, SIN OBJETIVO y SIN UMBRAL nacen cerrados y no pasan por seguimiento ([`_follow_card`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py) `:223-225`). Reanalizar sin un cierre nuevo no relanza la simulación.
- `latest_open_proposal` solo trata `awaiting_ack` como abierta ([`technical_analysis_repository.py:168-178`](../../../../packages/py/infrastructure/src/bolsa_infrastructure/database/repositories/technical_analysis_repository.py)). Un `rejected_by_gate` no bloquea un cierre posterior.
- Puertas: muestra mínima, fuera de muestra, no empeorar acierto ni expectancy, walk-forward en dos tramos, al menos dos valores ([`improvement_v1.py:82-210`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/improvement_v1.py)).
- `integratesAutomatically: false` ([`:232`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/improvement_v1.py)). ACK integra; veto restaura `previous` ([`technical_analysis_service.py:259-296`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py)).
- En replay, 55/45 quedó `rejected_by_gate`. En la auditoría local, `analysis_engine_profile` y `analysis_improvement_proposals` estaban vacíos: rigen 60/40. Ninguna ficha viva había cerrado todavía para disparar el bucle.

Lo que el original pedía y el producto no hace, a propósito del contrato aprobado:

- No cambia cálculos, interpretaciones, patrones ni ponderaciones de indicadores.
- No hay laboratorio de selección ni barrido de parámetros ([auditoría P2-B](../auditoria-multindicador-p2b-2026-12-23/README.md)).
- No integra sola.
- El ACK no tiene `profileVersion` inmutable; el rollback es un solo nivel `previous`.
- La simulación de mejora no pasa `as_of_bar_date`, `session_dates` ni `1h` (off-by-one declarado: 248 vs 247 en BBVA).
- No modela costes, spread ni fill.

El bucle gobernado está iniciado y acotado. El autoaprendizaje permanente del texto original no está implementado, y no debe implementarse sin una decisión nueva de gobernanza.

## 4. Tasa de éxito frente a rentabilidad

| Premisa | Código | Veredicto |
| --- | --- | --- |
| El porcentaje mide veracidad técnica | [`summarize_analysis_scorecard`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:485-543`; acierto = OBJETIVO ALCANZADO; N siempre visible | Cumple |
| UMBRAL CONSERVADO e INVALIDADO se informan aparte | Mismo scorecard; UI [`technical-analysis-card.tsx:279-297`](../../../../apps/web/src/features/trading/technical-analysis-card.tsx) | Cumple |
| INCONCLUSIVE, PERFORADO, Neutro, sin objetivo y sin umbral no entran en el porcentaje | [`NON_CONCLUSIVE_STATUSES`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:32-39` | Cumple |
| Expectancy de referencia aparte; no es rentabilidad de cartera | [`reference_expectancy_r`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:461-470` | Cumple |
| Money management fuera de la ficha | La ficha publica R:R y «objetivo cercano»; no dimensiona posición | Cumple |

Pendiente declarado: el −1R de INCONCLUSIVE no se informa aparte en el expediente original, aunque ADR-058 §10 lo pide. El scorecard excluye INCONCLUSIVE y PERFORADO de la media.

La pregunta original «¿debe mejorar con el tiempo la tasa de éxito?» no tiene evidencia de mejora. El único candidato medido no mejoró. Subir el acierto acercando T1 empeoraría la lectura económica.

## 5. Indicadores, medias, pivots y noticias

El pack `analysis_pack_v2` calcula el inventario pedido ([`votes_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/votes_v1.py) · [`inventario P2-B`](../auditoria-multindicador-p2b-2026-12-23/inventario.json)).

| Ítem original | Implementación | Nota |
| --- | --- | --- |
| Super Trend (3,10) | ATR 10, multiplicador 3 ([`votes_v1.py:240-245`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/votes_v1.py)) | La etiqueta conserva `(3,10)` |
| Parabolic SAR (0,02-0,02-0,2) | `step=0.02`, `max_af=0.2` | El incremento es el propio `step` |
| Directional Movement | ADX/DI 14, voto si ADX > 20 | El original no fijaba periodo |
| ROCnROLL / Coppock | 10/10 y ROC 14+11 / WMA 10 | El original no fijaba periodos |
| ZigZag (10) | Retroceso 10 %. Confirma estructura y no vota ([`card_v1.py:109-114`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py)) | El original no fijaba unidad |
| Precio/MM | Se publica y no vota ([`votes_v1.py:6-7, 141-154`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/votes_v1.py)) | El voto de la media ya es precio frente a esa media |
| DEMA (21) / TEMA (21) | Votan en el bloque de medias, familia `ma_smooth` | ADR-058 §19; el original las listaba en indicadores |
| Dos porcentajes | Familias alcistas / familias medidas ([`family_percent`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/votes_v1.py) `:107-127`) | Dirección: ambos ≥ 60 alcista, ambos ≤ 40 bajista |
| Pivots Standard, Camarilla, Woodie, Fibonacci | T1/T2 con la vela anterior; no votan ([`levels_v1.py:22-114`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/levels_v1.py)) | Cumple |
| Noticias + IA | Bloque separado, congelado al as-of; LLM local `allow_cloud=False` o heurística declarada ([`technical_analysis_news.py`](../../../../packages/py/application/src/bolsa_application/technical_analysis_news.py)) | Canal de titulares. No es un analizador fundamental completo (sin motor de resultados ni balance en la ficha) |

Goldens reejecutados en esta revisión: **32 passed**. Cubren el pack con referencia independiente. Hallazgos de contrato, sin cambio de fórmulas ([goldens README](../goldens-pack-adr058-2026-12-23/README.md)): ZigZag publica la fecha del extremo y no la de confirmación; T1/T2 no publican OHLC ni `availableAt`.

P2-B demuestra que el pack está calculado, cableado y publicado. No demuestra que el análisis sea mejor.

## 6. Qué queda de la mejora deseada

Cumplido como medición:

- Ficha determinista en la banda de análisis diario ([`operativa-analisis-diario.tsx:308-313`](../../../../apps/web/src/features/trading/operativa-analisis-diario.tsx)).
- Estados, umbral, objetivos y seguimiento inmutable.
- Pack calculado y agrupado.
- Tasa técnica separada de expectancy.
- AUTO, PAPER y LIVE fuera.

Pendiente como sistema que aprende y mejora el análisis. El [dictamen de goldens](../../dictamen-goldens-pack-adr058-2026-12-23.md) lista cuatro trabajos independientes:

1. Selección de indicadores y optimización.
2. P2-A: otros valores y un tramo no usado para diseñar 60/40.
3. Identidad inmutable de versiones y ACK.
4. Contrato temporal de ZigZag y procedencia/disponibilidad de pivots.

El README de goldens resumía tres de esos cuatro y dejaba el contrato temporal en hallazgos. Esta revisión toma los cuatro del dictamen.

## Qué no se hizo

- No se retocaron umbrales, T1, pack, fórmulas ni AUTO.
- No se cambió el contrato publicado de ZigZag ni de pivots.
- No se abrió P2-A, laboratorio de selección ni ACK inmutable.
- No se reescribió el expediente original de la ficha v2.
- No se creó una duodécima incorporación documental de goldens.
- No cambió la UI. No hay verificación de navegador en este ciclo.

## Siguiente

La cadena documental de goldens queda cerrada. El contraste posterior del dictamen de aprendizaje está en [`dictamen-aprendizaje-ficha-adr058-2026-12-23`](../dictamen-aprendizaje-ficha-adr058-2026-12-23/README.md). La gobernanza del motor de aprendizaje está en [ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md). El siguiente ciclo técnico es el primer recorte de ese motor: alimentación y diagnóstico de todos los desenlaces. AUTO sigue fuera hasta un plan propio.
