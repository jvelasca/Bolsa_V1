# Contraste del dictamen actualizado — inventario de premisas — 2026-12-23

Contraste de solo lectura entre el [dictamen recibido](./dictamen-recibido.md), el [contraste previo del inventario](../dictamen-inventario-premisas-restantes-2026-12-23/README.md), el contrato aprobado [ADR-058](../../../adr/058-ficha-analisis-tecnico.md) / [ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md) y el código vigente.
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
| Fichas | [`fichas-vivo.txt`](./fichas-vivo.txt) · [`fichas-contraste.txt`](./fichas-contraste.txt): el corte vivo coincide con el contraste de las 20:18. El corte 20:20 del dictamen sigue vigente |
| Procesos | [`cierre-procesos.txt`](./cierre-procesos.txt): ningún consumidor de `bolsa_v1`. Puertos 8000 y 3002 libres. Vite sigue en 5173 y reintenta `:8000`. `BolsaV1_WindowForward` en Ready |
| Expedientes previos | 77 ficheros (los 67 del contraste anterior más los 10 de ese expediente); recálculo SHA-256 coincidente |
| Goldens del pack | [`goldens-results.txt`](./goldens-results.txt): **32 passed**. Matriz previa: [`goldens-cobertura.json`](../dictamen-inventario-premisas-restantes-2026-12-23/goldens-cobertura.json) |
| Solicitud de arranque | Sigue sin concesión. Este ciclo no la concede |

Revalidación viva: 2026-12-23T20:22:48+01:00. Recaptura a las 20:22:56+01:00: ausencia puntual de `SYN_SENT`. Recaptura a las 20:23:08+01:00: Vite sigue en `SYN_SENT` hacia `:8000`.

## Criterio rector

El dictamen acierta: primero demostrar alimentación longitudinal; después investigar hipótesis; mucho más adelante optimizar. Esta revisión acepta esa secuencia y la deja bloqueada hasta una autorización expresa que nombre procesos, orden, comprobaciones y parada.

## Dictamen consolidado contrastado

| Ámbito | Dictamen | Código / expediente | Veredicto de esta revisión |
| --- | --- | --- | --- |
| ADR-058: medición | Cerrada, con huecos residuales | Contrato v2 y motor `analysis_engine_v2` | Cumple. Los huecos residuales no reabren ADR-058 |
| ADR-059.1 | Funcionalmente verificado | Ledger idempotente, diagnóstico, persistencia `085` | Cumple. El ledger vivo permanece vacío porque el arranque no está autorizado |
| Goldens ADR-058 | 32 tests; referencia independiente | [`goldens-cobertura.json`](../dictamen-inventario-premisas-restantes-2026-12-23/goldens-cobertura.json) · reejecución **32 passed** | Cumple, con la salvedad de cobertura del propio dictamen |
| ADR-059.2 | No abierto | No hay recorte de hipótesis | Cumple el alcance |
| Selección y optimización | Pendientes | Bucle B solo prueba tres pares de umbral | Cumple el dictamen |
| Generalización | No demostrada | No hay evidencia longitudinal de mejora | Cumple el dictamen |
| ACK inmutable | Pendiente | Perfil sin `profileVersion`; rollback de un solo `previous` | Cumple el dictamen |
| Operación viva | No habilitada | Consumidores detenidos; Vite reintenta `:8000` | Cumple. El entorno no está aislado |
| Persistencia Alembic 085 | Aceptada | `085_analysis_outcome_feed` | Cumple |
| AUTO/PAPER/LIVE | Apagados | ADR-058 y ADR-059 | Cumple |

**Veredicto:** el inventario queda delimitado con las dos correcciones incorporadas. La APP mide, registra y diagnostica. Todavía no evidencia aprendizaje efectivo ni mejora progresiva. El próximo objetivo, cuando exista autorización, es alimentar el ledger.

## 1. UMBRAL CONSERVADO frente a UMBRAL PERFORADO

La corrección prevalece como distinción de estados. No relaja la conservación contractual.

ADR-058 §11:

- **UMBRAL CONSERVADO:** al cerrar la vela 20 no se tocó el objetivo 1, no hubo dos cierres de invalidación y ningún cierre de la ventana quedó más allá del umbral.
- **UMBRAL PERFORADO:** la ventana cerró sin objetivo 1 y sin dos cierres de invalidación, pero al menos un cierre quedó más allá del umbral.
- **INVALIDADO:** dos cierres consecutivos más allá del umbral, antes del objetivo 1.

El motor ya separa las tres condiciones ([`outcome_v1.py:182-326`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py)):

- `pierced = True` si algún cierre queda más allá ([`_close_beyond`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:389-390`).
- Racha `>= 2` cierra `invalidated`.
- Al cierre de ventana, `pierced` cierra `threshold_pierced`; si no, `threshold_held`.

Pruebas: [`test_threshold_held_after_window`](../../../../packages/py/analytics/tests/test_analysis_card_v1.py) y [`test_isolated_pierce_closes_as_threshold_pierced`](../../../../packages/py/analytics/tests/test_analysis_card_v1.py). Etiquetas: [`card_v1.py:20-30`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py). UMBRAL PERFORADO no entra en el porcentaje de éxito ([`NON_CONCLUSIVE_STATUSES`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) `:32-39`).

Lectura de la frase «no se puede exigir simplemente que el precio permanezca siempre al lado correcto»: una perforación puntual no se clasifica como INVALIDADO ni como CONSERVADO. Esa frase no autoriza a llamar UMBRAL CONSERVADO a una ventana perforada. La conservación contractual sigue exigiendo que ningún cierre quede más allá del umbral.

El dictamen anterior definía CONSERVADO como «20 cierres válidos del lado correcto». Esa frase era incompleta respecto a PERFORADO. El contrato aprobado y el motor ya distinguen los tres desenlaces. Dos cierres consecutivos adversos pueden satisfacer INVALIDADO. Una perforación aislada corresponde a UMBRAL PERFORADO.

Huecos residuales de medición, sin reabrir ADR-058: camino `1h` con umbral primero ([`outcome_v1.py:234`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py): la racha solo incrementa si el cierre diario queda más allá); calendario laborable sin festivos BME; OpenAPI del GET con `additionalProperties: true`; glosa UI de los tres desenlaces; `-1R` de INCONCLUSIVE informado aparte.

## 2. Canal de noticias frente a analizador fundamental

La corrección prevalece. Ambos requisitos quedan separados.

- Premisa original: canal de noticias del mercado con evaluación mediante IA. Ese canal existe. ADR-058 §17 lo congela al as-of. [`technical_analysis_news.py`](../../../../packages/py/application/src/bolsa_application/technical_analysis_news.py) filtra titulares por disponibilidad, clasifica con LLM local (`allow_cloud=False`) o heurística declarada, y no altera los porcentajes técnicos.
- Contrato posterior ADR-059.7: analizador fundamental completo, con fuentes, fechas de publicación y disponibilidad, interpretación y validación histórica. El dictamen anterior decía que «el canal de noticias existente no satisface la premisa original». Esa frase queda desfasada. El listón de fundamentales completos es ampliación posterior; no se declara incumplido de forma retroactiva.

El canal de titulares cumple la premisa original. No es el contrato 059.7.

## 3. Goldens

La cita a P2-B como si siguieran faltando referencias numéricas estaba desfasada. Esta revisión reejecutó **32 passed**. La matriz del contraste previo sigue vigente:

| Familia | Referencia numérica independiente | Notas |
| --- | --- | --- |
| 18 analizadores | Serie completa frente a `analysis_pack_v2_reference.py` y digest del fixture | Incluye MACD, estocástico, DEMA, TEMA, Vortex, CMO, TRIX, Coppock, Repulse, ROCnROLL y ZigZag |
| 8 medias SMA/EMA | Serie completa y digest | El test de último valor de ficha no afirma todas las medias |
| 8 ratios Precio/MM | Último valor frente a referencia; no votan | Cubiertos por test propio |
| 4 pivots | Fórmulas independientes sobre la vela anterior | T1/T2 no publican OHLC ni `availableAt` |

32 tests no equivalen a un test dedicado por fórmula. El calentamiento y los casos límite son una muestra. El digest del fixture cubre `firstDefinedIndex` de todas las series. Este ciclo no añadió goldens.

El límite de 20 indicadores activos no aparece en ADR-058. No se trata como restricción contractual de ese ADR. ADR-058 §19 agrupa por familias. Precio/MM no vota dos veces. ZigZag no vota. Los pivots no votan.

## 4. Aprendizaje y operación

ADR-059.1 alimenta y diagnostica. El ledger vivo permanece vacío. Alimentarlo exige autorización expresa: `GET /instruments/{id}/technical-analysis` sigue fichas `in_progress` y llama a `_rebuild_feed` ([`technical_analysis_service.py:147-187`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py)).

ADR-059.2 permanece sin abrir. Selección, optimización, generalización y ACK inmutable siguen pendientes. Un hit rate mayor en el histórico no basta.

Vite continúa en 5173. Los reintentos a `:8000` son intermitentes. El entorno no está completamente aislado. El cierre de Alembic no autoriza el arranque.

## 5. Secuencia que permanece

El dictamen ordena por dependencia del aprendizaje. Esta revisión lo acepta.

1. Autorización operativa. Sin inferirla del cierre de Alembic.
2. Alimentación longitudinal: poblar el ledger con desenlaces reales y comprobar idempotencia, correcciones y reconstrucción temporal.
3. ADR-059.2: formular hipótesis a partir de diagnósticos con suficiente evidencia. Sin modificar parámetros.
4. Selección y optimización: comparar configuraciones sin sobreajuste.
5. Generalización: demostrar resultados en periodos y activos no usados para formular las hipótesis.
6. Promoción gobernada: ACK inmutable y bucle B.

Optimizar antes de tener una población suficiente y temporalmente fiable de resultados produciría conclusiones prematuras.

```mermaid
flowchart TD
  contraste[ContrasteDictamenActualizado]
  hold[ArranqueSinPermiso]
  ledger[AlimentacionLongitudinal]
  recorte0592[ADR059_2]
  seleccion[SeleccionYOptimizacion]
  generalizacion[Generalizacion]
  promocion[ACKInmutable]
  contraste --> hold
  hold --> ledger
  ledger --> recorte0592
  recorte0592 --> seleccion
  seleccion --> generalizacion
  generalizacion --> promocion
```

## Qué no se hizo

- Arrancar API, launcher, workers o runner forward
- Detener o relanzar Vite
- Alimentar el ledger vivo
- Abrir ADR-059.2, formular hipótesis o cambiar parámetros
- Cambios de ADR-058
- AUTO, PAPER o LIVE
- Conceder la solicitud de arranque
- Reescribir expedientes previos, incluido el contraste anterior y el dictamen recibido
- Añadir goldens nuevos
- Commit

## Gobernanza

- ADR-058: congelado; las 10 publicaciones conservan identidad y contenido
- ADR-059.1: funcionalmente verificado; persistencia preparada; ledger vivo vacío
- Alembic 085: aplicada en la base de trabajo; cierre documental consolidado
- Persistencia: aceptada
- Arranque: sin permiso concedido
- Goldens: referencia independiente reconciliada; cita P2-B declarada desfasada
- Canal de noticias: premisa original cumplida; fundamentales completos quedan en 059.7
- ADR-059.2: sin abrir
- Bucle B: único camino de promoción
- AUTO/PAPER/LIVE: apagados

## Siguiente

Contraste documental del dictamen actualizado cerrado.
Persistencia aceptada. Ningún permiso de arranque concedido.
La solicitud de autorización no sustituye una decisión expresa.
El siguiente cambio operativo exige una autorización expresa que identifique los procesos permitidos, su orden de arranque y sus condiciones de parada.
Cuando exista esa autorización, el primer objetivo es alimentar el ledger, no optimizar.
ADR-059.2 permanece sin abrir.
