# Contraste del dictamen — inventario de premisas restantes — 2026-12-23

Contraste de solo lectura entre el [dictamen recibido](./dictamen-recibido.md), el [inventario de premisas restantes](../inventario-premisas-restantes-post-085-2026-12-23/README.md), el contrato aprobado [ADR-058](../../../adr/058-ficha-analisis-tecnico.md) / [ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md) y el código vigente.
El dictamen se conserva sin reescribir.
Los expedientes anteriores no se reescribieron. Sus huellas coinciden: [`expedientes-intactos.sha256.txt`](./expedientes-intactos.sha256.txt).

Este ciclo revalidó destino, revisión Alembic, ledger, fichas ADR-058, procesos y goldens del pack.
No arrancó API, launcher, workers ni runner forward.
No detuvo Vite. No alimentó el ledger. No abrió ADR-059.2. ADR-058 permanece congelado. AUTO/PAPER/LIVE siguen apagados.
La [solicitud de arranque](../dictamen-aplicacion-alembic-085-2026-12-23/solicitud-autorizacion-arranque.md) no concede el arranque y no sustituye una autorización expresa.

## Estado operativo al contraste

| Estado | Valor |
| --- | --- |
| Persistencia | Aceptada |
| Arranque | Sin permiso concedido |
| Medición ADR-058 | Cerrada en contrato y código, con huecos residuales de presentación y medición |
| Aprendizaje ADR-059 | En desarrollo. 059.1 verificado. Ledger vivo vacío. 059.2 sin abrir |
| Operación viva | No habilitada |

## Constancia de esta revisión

| Comprobación | Resultado |
| --- | --- |
| Dictamen recibido | Conservado en [`dictamen-recibido.md`](./dictamen-recibido.md). No se reescribió |
| Destino y Alembic | [`destino-alembic-vivo.txt`](./destino-alembic-vivo.txt): `bolsa_v1` / usuario `bolsa` / puerto 5432 / `085_analysis_outcome_feed` |
| Ledger | 0 filas. 197 instrumentos. 10 fichas |
| Fichas | [`fichas-vivo.txt`](./fichas-vivo.txt) · [`fichas-contraste.txt`](./fichas-contraste.txt): el corte vivo coincide con el inventario de las 20:11 |
| Procesos | [`cierre-procesos.txt`](./cierre-procesos.txt): ningún consumidor de `bolsa_v1`. Puertos 8000 y 3002 libres. Vite sigue en 5173 y reintenta `:8000`. `BolsaV1_WindowForward` en Ready |
| Expedientes previos | 67 ficheros (los 60 del inventario más los 7 de ese expediente); recálculo SHA-256 coincidente |
| Goldens del pack | [`goldens-results.txt`](./goldens-results.txt): **32 passed**. Matriz: [`goldens-cobertura.json`](./goldens-cobertura.json) |
| Solicitud de arranque | Sigue sin concesión. Este ciclo no la concede |

Revalidación viva: 2026-12-23T20:18:21+01:00. Recaptura a las 20:18:43+01:00: Vite sigue en `SYN_SENT` hacia `:8000`.

## Tres varas

Mezclarlas produce un falso incumplimiento o un falso cierre.

1. Texto original de las premisas: estados «Pte definir», umbral atribuido a la IA, autoaprendizaje silencioso, canal de noticias.
2. Contrato aprobado: [ADR-058](../../../adr/058-ficha-analisis-tecnico.md) de medición y [ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md) de aprendizaje gobernado.
3. Producto deseado: análisis medible, separado de rentabilidad y de trading automático; más adelante, aprendizaje que demuestre generalización.

**Veredicto:** el dictamen acierta al separar medición, aprendizaje y operación viva. La APP mide, registra y diagnostica. Todavía no demuestra que aprende ni que, como consecuencia, mejora. El ledger vivo permanece vacío porque el arranque no está autorizado.

## 1. Matriz del dictamen contrastada

| Premisa | Dictamen | Vara | Código / expediente | Veredicto de esta revisión |
| --- | --- | --- | --- | --- |
| Estados de análisis definidos | Cumplida, con huecos residuales | Contrato ADR-058 §11 | [`card_v1.py:20-30`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py) · [`outcome_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) | Cumple el contrato. Los huecos residuales coinciden con el inventario y no reabren ADR-058 |
| Dirección única, umbral y objetivos | Cumplida | Contrato y original | [`card_v1.py:73-97`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py) · [`levels_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/levels_v1.py) | Cumple. El umbral lo calcula el motor, no el LLM |
| IA separada del trading automático | Cumplida | Contrato | La ficha no envía órdenes. AUTO/PAPER/LIVE apagados | Cumple |
| Autoaprendizaje permanente | Parcial | Original vs ADR-059 | 059.1 alimenta y diagnostica. No propone ni generaliza | Parcial. El original sigue incompleto, a propósito de la gobernanza |
| Optimización después de cada análisis | No cumplida literalmente | Original | El bucle B se dispara al cerrar una ficha que nació `in_progress`. NEUTRO / SIN OBJETIVO / SIN UMBRAL nacen cerrados | Cumple el matiz. El contrato no optimiza tras cada análisis |
| Simulación de propuestas de mejora | Parcial | Contrato ADR-058 §18 / ADR-059 | Solo umbrales `(65,35)`, `(70,30)`, `(55,45)` | Parcial |
| Validación de mejoras | Parcial | Contrato | Puertas y ACK. Falta generalización de pack | Parcial |
| Adaptación a cada activo | Parcial | Original / producto | [`diagnosis_v1`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/learning_feed_v1.py) diagnostica por activo. No hay selección demostrada | Parcial |
| Supervisión del usuario | Cumplida en gobernanza | Contrato | ACK humano. `integratesAutomatically: false` | Cumple |
| Mejorar la tasa de acierto con el tiempo | No demostrado | Original / producto | Hay medición. No hay evidencia longitudinal de mejora | Cumple el dictamen |
| Pack de indicadores técnicos | Parcialmente cumplida | Original / goldens | El motor calcula el pack. La cita del inventario a goldens incompletos está desfasada | El cálculo cumple. La cobertura documental queda reconciliada en §4 |
| Medias móviles y valoraciones agregadas | Cumplida según evidencia comunicada | Contrato | Familias y porcentajes | Cumple |
| Cuatro metodologías de pivots | Cálculo cumplido; contrato temporal parcial | Contrato | Fórmulas coinciden. T1/T2 no publican OHLC ni `availableAt` | Cumple el dictamen |
| Analizador fundamental con IA | No cumplida | Producto / 059.7 | Canal de titulares ADR-058 §17. No hay motor de resultados ni balance | Ver §5. El original pedía noticias. El listón de fundamentales completos es posterior |

## 2. Estados de análisis

Las nueve definiciones funcionales del dictamen coinciden en lo esencial con ADR-058 §11. Matices:

| Estado | Dictamen | Contrato aprobado | Veredicto |
| --- | --- | --- | --- |
| EN CURSO | Ventana abierta. No es desenlace negativo | Dirección, umbral y objetivo; ventana abierta o hueco | Cumple |
| OBJETIVO ALCANZADO | T1 dentro de las 20 velas. Cierra la ficha | T1 tocado dentro de la ventana, antes de la invalidación. T2 aparte | Cumple, con T1 como cierre |
| UMBRAL CONSERVADO | 20 cierres válidos del lado correcto del umbral | Al cierre de la vela 20, sin T1, sin dos cierres de invalidación y ningún cierre más allá | Cumple el contrato. Una perforación aislada no es umbral conservado: es UMBRAL PERFORADO |
| NEUTRO / SIN OBJETIVO / SIN UMBRAL | Definidos | Nacen cerrados | Cumple |
| INVALIDADO | Dos cierres consecutivos adversos | Dos cierres consecutivos más allá del umbral, contra la tesis | Cumple |
| UMBRAL PERFORADO | Distinto de INVALIDADO | Ventana cerrada, sin T1, sin dos cierres, con al menos un cierre más allá | Cumple |
| INCONCLUSIVE | Ni favorable ni desfavorable | Misma vela ambigua sin orden demostrable | Cumple |

Huecos residuales, sin reabrir ADR-058:

- Camino `1h` con umbral primero: ADR-058 §10 vs [`outcome_v1.py:234`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py). El código solo incrementa la racha si el cierre diario queda más allá. No hay test de `threshold_first`.
- Calendario laborable sin festivos BME ([`weekday_session_dates`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:329-337`).
- OpenAPI del GET es `additionalProperties: true` ([`openapi.json:40306-40310`](../../../../apps/web/api/openapi.json)).
- La UI muestra la evidencia del desenlace ([`technical-analysis-card.tsx:251-253`](../../../../apps/web/src/features/trading/technical-analysis-card.tsx)) y no una glosa fija de que perforado, invalidado y conservado son desenlaces distintos.
- `-1R` de INCONCLUSIVE: ADR-058 §10 pide informarlo aparte. [`reference_expectancy_r`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:477-478` asigna `-1`. El scorecard excluye INCONCLUSIVE de la media ([`:501-507`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py)).

## 3. Aprendizaje

Las seis etapas del dictamen coinciden con ADR-059:

1. Captura 059.1: funcionalmente verificada. Persistencia `085` aplicada. Ledger vivo vacío.
2. Diagnóstico `diagnosis_v1`: por activo, horizonte, dirección, régimen y familia; N bruto y episodios.
3. ADR-059.2 hipótesis: sin abrir.
4. Selección y optimización: no implementada.
5. Validación fuera de muestra de pack: no demostrada.
6. Promoción: bucle B y ACK. Sin `profileVersion` inmutable; rollback de un solo `previous`.

El dictamen acierta en los dos bloqueos: el ledger está vacío y no hay mejora longitudinal. Un hit rate mayor en el histórico no basta.

Alimentar el ledger vivo exige autorización expresa. `GET /instruments/{id}/technical-analysis` sigue fichas `in_progress` y llama a `_rebuild_feed` ([`technical_analysis_service.py:147-187`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py)).

## 4. Reconciliación de goldens

El inventario §5 afirma goldens numéricos incompletos citando P2-B. Esa frase está desfasada. P2-B solo miraba `indicator_golden.json`. El expediente posterior [goldens-pack-adr058](../goldens-pack-adr058-2026-12-23/README.md) cubre el pack con referencia independiente. Esta revisión reejecutó **32 passed** y construyó [`goldens-cobertura.json`](./goldens-cobertura.json).

El dictamen acierta al no dar por cerrada la cobertura solo porque existan 32 tests. Resultado de la matriz:

| Familia | Referencia numérica independiente | Notas |
| --- | --- | --- |
| 18 analizadores | Serie completa frente a `analysis_pack_v2_reference.py` y digest del fixture | Incluye MACD, estocástico, DEMA, TEMA, Vortex, CMO, TRIX, Coppock, Repulse, ROCnROLL y ZigZag |
| 8 medias SMA/EMA | Serie completa y digest | El test de último valor de ficha no afirma todas las medias |
| 8 ratios Precio/MM | Último valor frente a referencia; no votan | Cubiertos por test propio |
| 4 pivots | Fórmulas independientes sobre la vela anterior | T1/T2 no publican OHLC ni `availableAt` |

Matices de cobertura, no de fórmula:

- Los 32 tests no son un test dedicado por indicador.
- El calentamiento dedicado es una muestra. Elder Ray, Williams %R y CMO no tienen caso de warmup parametrizado. El digest del fixture sí comprueba `firstDefinedIndex` de todas las series.
- Los casos límite (insuficiente, periodo inválido, rango plano, denominador cero) también son una muestra.
- No apareció discrepancia numérica. Este ciclo no añadió goldens.
- Hallazgos de contrato que siguen abiertos: ZigZag publica la fecha del extremo y no la de confirmación; pivots sin procedencia temporal publicada.

El límite de 20 indicadores activos citado por el dictamen no aparece en ADR-058 ni en el inventario documental del pack. ADR-058 §19 agrupa por familias. Precio/MM no vota dos veces. ZigZag no vota. Los pivots no votan. DEMA y TEMA votan en el bloque de medias.

## 5. Fundamentales

Hay que separar dos varas:

- Premisa original: canales de noticias del mercado y evaluación con IA. ADR-058 §17 implementa ese canal, congelado al as-of, con LLM local o heurística declarada.
- Contrato posterior ADR-059.7: fuentes, fechas de publicación y disponibilidad, interpretación y validación histórica. El dictamen describe ese listón ampliado: resultados, márgenes, deuda, ratios, sector y PIT.

El canal de titulares existe y es útil. No es un analizador fundamental completo. El original no listaba estados contables. El pendiente 059.7 sí.

## 6. Orden de pendientes

El dictamen ordena por dependencia del aprendizaje. Esta revisión lo acepta, con un ajuste documental: la reconciliación de goldens podía hacerse ahora, sin arrancar, y queda hecha en este expediente.

1. Autorización expresa de arranque. Sin ella el ledger vivo permanece vacío.
2. Alimentación viva de ADR-059.1 y diagnóstico reproducible.
3. ADR-059.2: hipótesis, sin modificar parámetros.
4. Selección y optimización, con hold-out.
5. Validación de generalización / P2-A.
6. ACK inmutable.
7. Contrato temporal ZigZag/pivots.
8. Contrato de noticias y fundamentales.
9. Huecos residuales ADR-058.

Optimizar antes de tener una población suficiente y temporalmente fiable de resultados produciría conclusiones prematuras.

```mermaid
flowchart TD
  contraste[ContrasteDictamen]
  goldens[GoldensReconciliados]
  hold[ArranqueSinPermiso]
  ledger[LedgerVivoSoloConAutorizacion]
  recorte0592[ADR059_2]
  contraste --> goldens
  contraste --> hold
  hold --> ledger
  ledger --> recorte0592
```

## Qué no se hizo

- Arrancar API, launcher, workers o runner forward
- Detener o relanzar Vite
- Alimentar el ledger vivo
- Abrir ADR-059.2, formular hipótesis o cambiar parámetros
- Cambios de ADR-058
- AUTO, PAPER o LIVE
- Conceder la solicitud de arranque
- Reescribir expedientes previos, incluido el inventario
- Añadir goldens nuevos
- Commit

## Gobernanza

- ADR-058: congelado; las 10 publicaciones conservan identidad y contenido
- ADR-059.1: funcionalmente verificado; persistencia preparada; ledger vivo vacío
- Alembic 085: aplicada en la base de trabajo; cierre documental consolidado
- Persistencia: aceptada
- Arranque: sin permiso concedido
- Goldens: referencia independiente reconciliada; cita P2-B del inventario declarada desfasada
- ADR-059.2: sin abrir
- Bucle B: único camino de promoción
- AUTO/PAPER/LIVE: apagados

## Siguiente

Contraste documental del dictamen de inventario cerrado.
Persistencia aceptada. Ningún permiso de arranque concedido.
La solicitud de autorización no sustituye una decisión expresa.
El siguiente cambio operativo exige una autorización expresa que identifique los procesos permitidos, su orden de arranque y sus condiciones de parada.
Cuando exista esa autorización, el primer objetivo es alimentar el ledger, no optimizar.
ADR-059.2 permanece sin abrir.
