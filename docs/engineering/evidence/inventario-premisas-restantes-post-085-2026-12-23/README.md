# Inventario de premisas restantes — tras cierre Alembic 085 — 2026-12-23

Contraste de solo lectura entre las premisas originales de la ficha, el contrato aprobado [ADR-058](../../../adr/058-ficha-analisis-tecnico.md) / [ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md) y el código vigente.
El [cierre consolidado de Alembic 085](../dictamen-consolidacion-cierre-alembic-085-2026-12-23/README.md) queda como estado operativo de partida.
Los expedientes anteriores no se reescribieron. Sus huellas coinciden: [`expedientes-intactos.sha256.txt`](./expedientes-intactos.sha256.txt).

Este ciclo revalidó destino, revisión Alembic, ledger, fichas ADR-058 y procesos.
No arrancó API, launcher, workers ni runner forward.
No detuvo Vite. No alimentó el ledger. No abrió ADR-059.2. ADR-058 permanece congelado. AUTO/PAPER/LIVE siguen apagados.
La [solicitud de arranque](../dictamen-aplicacion-alembic-085-2026-12-23/solicitud-autorizacion-arranque.md) no concede el arranque y no sustituye una autorización expresa.

## Estado operativo al inventario

| Estado | Valor |
| --- | --- |
| Persistencia | Aceptada |
| Arranque | Sin permiso concedido |
| Premisas de medición ADR-058 | Cumplidas en contrato y código |
| Premisas de autoaprendizaje original | Incompletas; gobernadas por ADR-059 |

## Constancia de esta revisión

| Comprobación | Resultado |
| --- | --- |
| Destino y Alembic | [`destino-alembic-vivo.txt`](./destino-alembic-vivo.txt): `bolsa_v1` / usuario `bolsa` / puerto 5432 / `085_analysis_outcome_feed` |
| Ledger | 0 filas. 197 instrumentos. 10 fichas |
| Fichas | [`fichas-vivo.txt`](./fichas-vivo.txt) · [`fichas-contraste.txt`](./fichas-contraste.txt): el corte vivo coincide con la consolidación de las 20:07 |
| Procesos | [`cierre-procesos.txt`](./cierre-procesos.txt): ningún consumidor de `bolsa_v1`. Puertos 8000 y 3002 libres. Vite sigue en 5173 y reintenta `:8000`. `BolsaV1_WindowForward` en Ready |
| Expedientes previos | 60 ficheros (los 50 de la consolidación más los 10 de ese expediente); recálculo SHA-256 coincidente |
| Solicitud de arranque | Sigue sin concesión. Este ciclo no la concede |

Revalidación viva: 2026-12-23T20:11:25+01:00. Recaptura a las 20:11:34+01:00: Vite sigue en `SYN_SENT` hacia `:8000`.

## Tres varas

Mezclarlas produce un falso incumplimiento o un falso cierre.

1. Texto original de las premisas: estados «Pte definir», umbral atribuido a la IA, autoaprendizaje silencioso.
2. Contrato aprobado: [ADR-058](../../../adr/058-ficha-analisis-tecnico.md) de medición y [ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md) de aprendizaje gobernado.
3. Producto deseado: análisis medible, separado de rentabilidad y de trading automático.

**Veredicto:** la ficha cumple el contrato ADR-058 de medición. El texto original de autoaprendizaje permanente sigue incompleto, a propósito de la gobernanza vigente. El ledger vivo permanece vacío porque el arranque no está autorizado.

## 1. Estados de análisis

El texto original dejaba EN CURSO, NEUTRO, SIN OBJETIVO y SIN UMBRAL como pendientes de definir, e INVALIDADO como dos cierres por encima del umbral. Ese texto no aplica a tesis alcistas. ADR-058 §11 ya los definió.

| Premisa original | Contrato aprobado | Código | Veredicto |
| --- | --- | --- | --- |
| EN CURSO: «Pte definir claramente» | ADR-058 §11: dirección, umbral y objetivo; ventana abierta o hueco | [`outcome_v1.py:281-294`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) · [`card_v1.py:98`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py) | Definido. El original quedó cerrado por el contrato |
| OBJETIVO ALCANZADO durante X velas | Toque de T1 antes de dos cierres de invalidación. T2 aparte | [`outcome_v1.py:266-279`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) · [`_touched_target`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:385-387` | Cumple, con T1 como cierre |
| UMBRAL CONSERVADO durante Y velas, precio por encima del umbral | Al cierre de la vela 20, sin T1, sin dos cierres adversos y sin ningún cierre más allá | [`outcome_v1.py:314-326`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) | Cumple v2. El motor es direccional |
| NEUTRO / SIN OBJETIVO / SIN UMBRAL: «Pte definir» | Prioridad al publicar: Neutro, luego Sin umbral, luego Sin objetivo. Nacen cerrados | [`card_v1.py:80-97`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py) | Definidos |
| INVALIDADO: dos cierres por encima del umbral | Dos cierres consecutivos más allá del umbral, contra la tesis | [`_close_beyond`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:389-390`: alcista `close < umbral`; bajista `close > umbral` | Cumple la corrección aprobada |
| X, Y, Z | Una sola ventana `N = 20`. La vela de publicación no cuenta | [`WINDOW_BARS = 20`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:14` | Unificados a N=20 |
| INCONCLUSIVE y UMBRAL PERFORADO | Añadidos por el dictamen de las 13:41 | ADR-058 §11 | Implementados. No estaban en el requerimiento original |

Etiquetas canónicas: [`card_v1.py:20-30`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py). UI: [`technical-analysis-card.tsx:72-83`](../../../../apps/web/src/features/trading/technical-analysis-card.tsx).

Las 10 fichas vivas siguen sin alimentar el ledger: 6 `in_progress`, 2 `neutral`, 2 `unmeasured`. Con arranque prohibido, el seguimiento de `in_progress` no puede materializar desenlaces en `bolsa_v1`.

Queda de medición, sin reabrir el contrato:

- Camino `1h` con umbral primero: ADR-058 §10 vs [`outcome_v1.py:234`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py). El código solo incrementa la racha si el cierre diario queda más allá. No hay test de `threshold_first`.
- Calendario laborable sin festivos BME ([`weekday_session_dates`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:329-337`). Un festivo sin barra deja la ficha EN CURSO.
- OpenAPI del GET es `additionalProperties: true` ([`openapi.json:40306-40310`](../../../../apps/web/api/openapi.json)). El contrato HTTP no enumera estados.
- La UI muestra la evidencia del desenlace ([`technical-analysis-card.tsx:251-253`](../../../../apps/web/src/features/trading/technical-analysis-card.tsx)) y no una glosa fija de que perforado, invalidado y conservado son desenlaces distintos.
- `-1R` de INCONCLUSIVE: ADR-058 §10 pide informarlo aparte. [`reference_expectancy_r`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:477-478` asigna `-1`. El scorecard excluye INCONCLUSIVE de la media ([`:501-507`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py)).

## 2. IA de análisis frente a trading automático

| Premisa | Código / contrato | Veredicto |
| --- | --- | --- |
| Dirección única, umbral y objetivos | [`card_v1.py:73-97`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py) · [`levels_v1.py:55-114`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/levels_v1.py) | Cumple |
| La ficha no es una orden | [`instrument_technical_analysis.py:1`](../../../../apps/api-python/src/bolsa_api/api/v1/routes/instrument_technical_analysis.py) · [`technical-analysis-card.tsx:204-205`](../../../../apps/web/src/features/trading/technical-analysis-card.tsx) | Cumple |
| El LLM no fija umbral, objetivo ni estado | [`card_v1.py:1`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py) · ADR-058 §2 | Cumple |
| Producto long-only; ficha bajista se mide y no abre cortos | ADR-058 §15 | Cumple |
| AUTO / PAPER / LIVE apagados | ADR-058 y ADR-059 | Cumple |

El umbral lo calcula el motor determinista (mínimo/máximo estructural, SuperTrend, PSAR). El texto original atribuía el umbral a «la IA». El contrato aprobado lo asigna al motor.

Queda: no hay plan de trading automático. La ficha no dimensiona posición ni envía órdenes.

## 3. Optimización / autoaprendizaje permanente

El texto original pedía autooptimización permanente tras cada análisis e integración automática. ADR-058 lo sustituyó por el bucle B: simular, validar, ACK humano. ADR-059 abre el programa gobernado.

Lo que sí existe:

- Tras cerrar una ficha operable, si no hay propuesta `awaiting_ack` y hay ≥ 120 barras, se evalúan candidatos de umbral `(65,35)`, `(70,30)`, `(55,45)` ([`improvement_v1.py:16`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/improvement_v1.py) · [`technical_analysis_service.py:156-166`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py)).
- El disparo no es cada análisis. NEUTRO, SIN OBJETIVO y SIN UMBRAL nacen cerrados. El seguimiento solo corre si la publicación nació `in_progress` ([`_follow_card`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py) `:353-355`).
- `integratesAutomatically: false` ([`improvement_v1.py:232`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/improvement_v1.py)). ACK integra; veto restaura `previous` ([`technical_analysis_service.py:389-426`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py)).
- 059.1 alimentación y diagnóstico: código y batería verificados. Persistencia `085` aplicada. Ledger vivo vacío.

Lo que el original pedía y el producto no hace, a propósito del contrato aprobado:

- No cambia cálculos, interpretaciones, patrones ni ponderaciones de indicadores.
- No hay laboratorio de selección ni barrido de parámetros ([P2-B](../auditoria-multindicador-p2b-2026-12-23/README.md): selección NO IMPLEMENTADO).
- No integra sola.
- El ACK no tiene `profileVersion` inmutable; el rollback es un solo nivel `previous` ([`save_profile`](../../../../packages/py/infrastructure/src/bolsa_infrastructure/database/repositories/technical_analysis_repository.py) `:124-147`).
- 059.2 hipótesis permanece sin abrir.

Pendiente, en el orden de ADR-059:

1. **Operativo bloqueado:** alimentar el ledger vivo exige autorización expresa de arranque (procesos, orden, parada, comprobaciones). La solicitud existente no concede el arranque. `GET /instruments/{id}/technical-analysis` sigue fichas `in_progress` y llama a `_rebuild_feed` ([`technical_analysis_service.py:147-187`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py)).
2. **059.2 hipótesis:** formular hipótesis desde el diagnóstico; no cambiar parámetros.
3. **Selección y optimización** de familias/combinaciones por activo y régimen, con hold-out.
4. **P2-A:** otros valores y tramo no usado para diseñar 60/40.
5. **Identidad inmutable** de versión, ACK y rollback de más de un nivel.
6. **Contrato temporal** de ZigZag y pivots.

## 4. Tasa de éxito frente a rentabilidad

| Premisa | Código | Veredicto |
| --- | --- | --- |
| El porcentaje mide veracidad técnica | [`summarize_analysis_scorecard`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:485-543`; acierto = OBJETIVO ALCANZADO; N siempre visible | Cumple |
| UMBRAL CONSERVADO e INVALIDADO se informan aparte | Mismo scorecard; UI [`technical-analysis-card.tsx:279-297`](../../../../apps/web/src/features/trading/technical-analysis-card.tsx) | Cumple |
| INCONCLUSIVE, PERFORADO, Neutro, sin objetivo y sin umbral no entran en el porcentaje | [`NON_CONCLUSIVE_STATUSES`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:32-39` | Cumple |
| Expectancy de referencia aparte; no es rentabilidad de cartera | [`reference_expectancy_r`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:461-470` · nota `:543` | Cumple |
| Money management fuera de la ficha | La ficha publica R:R y «objetivo cercano»; no dimensiona posición | Cumple |

Replay BBVA/SAN ([expediente](../ficha-analisis-v2-2026-12-23/README.md)):

| Valor | N | Hit rate | Expectancy de referencia | R:R medio T1 |
| --- | ---: | ---: | ---: | ---: |
| BBVA | 248 | 90,73 % | +0,0433 R | 0,1769 |
| SAN | 247 | 85,83 % | −0,0229 R | 0,1957 |

Queda: no hay evidencia de que la tasa mejore con el tiempo. El único candidato medido (55/45) quedó `rejected_by_gate`. El aprendizaje gobernado no persigue esa tasa aislada. Subir el acierto acercando T1 empeoraría la lectura económica.

## 5. Indicadores, medias, pivots y noticias

El pack `analysis_pack_v2` calcula el inventario pedido ([`votes_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/votes_v1.py) · [`inventario P2-B`](../auditoria-multindicador-p2b-2026-12-23/inventario.json)).

| Ítem original | Implementación | Nota |
| --- | --- | --- |
| Super Trend (3,10) | ATR 10, multiplicador 3 ([`votes_v1.py:240-245`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/votes_v1.py)) | La etiqueta conserva `(3,10)` |
| Parabolic SAR (0,02-0,02-0,2) | `step=0.02`, `max_af=0.2` | El incremento es el propio `step` |
| Directional Movement | ADX/DI 14 | El original no fijaba periodo |
| ROCnROLL / Coppock | Calculados en el pack | El original no fijaba periodos |
| ZigZag (10) | Retroceso 10 %. Confirma estructura y no vota ([`card_v1.py:109-114`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py)) | El original no fijaba unidad |
| Precio/MM | Se publica y no vota ([`votes_v1.py:6-7, 141-154`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/votes_v1.py)) | El voto de la media ya es precio frente a esa media |
| DEMA (21) / TEMA (21) | Votan en el bloque de medias, familia `ma_smooth` | ADR-058 §19; el original las listaba en indicadores |
| Dos porcentajes | Familias alcistas / familias medidas ([`family_percent`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/votes_v1.py) `:107-127`) | Dirección: ambos ≥ 60 alcista, ambos ≤ 40 bajista |
| Pivots Standard, Camarilla, Woodie, Fibonacci | T1/T2 con la vela anterior; no votan ([`levels_v1.py:22-114`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/levels_v1.py)) | Cumple el cálculo |
| Noticias + IA | Bloque separado, congelado al as-of; LLM local `allow_cloud=False` o heurística declarada ([`technical_analysis_news.py`](../../../../packages/py/application/src/bolsa_application/technical_analysis_news.py)) | Canal de titulares. No es un analizador fundamental completo |

Queda del pack:

- Goldens numéricos incompletos: MACD, estocástico, DEMA, TEMA, Vortex, CMO, TRIX, Coppock, Repulse, ROCnROLL, ZigZag y los cuatro pivots ([P2-B](../auditoria-multindicador-p2b-2026-12-23/README.md)).
- Selección/optimización de indicadores: no implementada (entra en 059.3).
- Contrato temporal ZigZag/pivots (059.6): ZigZag publica la fecha del extremo y no la de confirmación; T1/T2 no publican OHLC ni `availableAt`.

Queda de fundamentales (059.7): fuentes, fechas de publicación y disponibilidad, interpretación y validación histórica. Sin motor de resultados ni balance en la ficha. El canal de titulares existe; no es ese contrato.

## 6. Qué queda para finalizar las premisas

Cumplido como medición:

- Estados definidos por ADR-058.
- Dirección, umbral, objetivos y seguimiento inmutable.
- Pack calculado y agrupado.
- Tasa técnica separada de expectancy.
- AUTO, PAPER y LIVE fuera.

Pendiente como sistema que aprende y mejora el análisis, y como operación viva:

1. Autorización expresa de arranque. Sin ella el ledger vivo permanece vacío y las 6 fichas `in_progress` no se siguen.
2. ADR-059.2: generación de hipótesis, sin modificar parámetros.
3. Selección y optimización de familias y combinaciones.
4. P2-A: otros valores y un tramo no usado para diseñar 60/40.
5. Identidad inmutable de versión, ACK y rollback de más de un nivel.
6. Contrato temporal de ZigZag y pivots.
7. Contrato propio de noticias y fundamentales.
8. Huecos residuales de medición listados en el §1.

Orden que respeta el cierre vigente:

```mermaid
flowchart TD
  cierre085[Cierre085_persistenciaAceptada]
  arranque[AutorizacionExpresaArranque]
  ledger[LedgerVivoAlimentado]
  recorte0592[ADR059_2_hipotesis]
  recorte0593[SeleccionYOptimizacion]
  resto[P2A_ACK_ZigZag_Noticias]
  cierre085 --> arranque
  arranque --> ledger
  ledger --> recorte0592
  recorte0592 --> recorte0593
  recorte0593 --> resto
```

Sin autorización expresa, el siguiente paso permitido sigue siendo documental. Cualquier cambio operativo (detener Vite, arrancar API, alimentar ledger, abrir 059.2) exige una autorización que nombre procesos, orden, parada y comprobaciones.

## Qué no se hizo

- Arrancar API, launcher, workers o runner forward
- Detener o relanzar Vite
- Alimentar el ledger vivo
- Abrir ADR-059.2, formular hipótesis o cambiar parámetros
- Cambios de ADR-058
- AUTO, PAPER o LIVE
- Conceder la solicitud de arranque
- Reescribir expedientes previos
- Commit

## Gobernanza

- ADR-058: congelado; las 10 publicaciones conservan identidad y contenido
- ADR-059.1: funcionalmente verificado; persistencia preparada; ledger vivo vacío
- Alembic 085: aplicada en la base de trabajo; cierre documental consolidado
- Persistencia: aceptada
- Arranque: sin permiso concedido
- ADR-059.2: sin abrir
- Bucle B: único camino de promoción
- AUTO/PAPER/LIVE: apagados

## Siguiente

Inventario documental de premisas restantes cerrado.
Persistencia aceptada. Ningún permiso de arranque concedido.
La solicitud de autorización no sustituye una decisión expresa.
El siguiente cambio operativo exige una autorización expresa que identifique los procesos permitidos, su orden de arranque y sus condiciones de parada.
El siguiente recorte técnico, cuando se abra y solo después de esa autorización si hace falta diagnóstico vivo, será ADR-059.2: formular hipótesis, no modificar parámetros.
