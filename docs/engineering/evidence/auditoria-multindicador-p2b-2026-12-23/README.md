# Auditoría P2-B — pack multindicador de la ficha v2 — 2026-12-23

Contraste de solo lectura del pack ADR-058 con el código que calcula, publica y mejora la ficha.
P0/P1 permanece cerrado. No se cambiaron umbrales 60/40, pesos, T1, pack ni AUTO. El JSON original no se reescribió (`sha256` `5acd7650ac3a473bac6a16bb7e114bbf63e2503a1f79cafc8cb2d46b397e0786`, igual antes y después).

Artefactos:

- [`inventario.json`](./inventario.json) — clave, parámetros, función de cálculo y si vota
- [`votes-bbva-mc.json`](./votes-bbva-mc.json) / [`votes-san-mc.json`](./votes-san-mc.json) — última ficha con votos reales
- [`contraste-pack.json`](./contraste-pack.json) — cableado, goldens, inventario, PIT y pivots
- [`matriz-p2b.json`](./matriz-p2b.json) — veredicto por verificación
- [`run_audit.py`](./run_audit.py) — reejecución de solo lectura hacia esta carpeta

P2-A (otros activos y periodos) queda fuera de este ciclo.

## Dictamen

`analysis_engine_v2` **sí calcula y agrupa por familias** el inventario de ADR-058. La ficha v2 no está mostrando un conjunto anterior de señales.

El laboratorio de mejora **no selecciona ni optimiza indicadores individuales**. Solo prueba umbrales. El laboratorio DÍA-D selecciona presets de estrategia; es otra superficie.

La ponderación vigente es mayoría dentro de familia y porcentaje de familias alcistas. No hay pesos numéricos por indicador. Hay 25 miembros que votan, reducidos a 5 familias de medias y 5 de indicadores.

## Respuesta por niveles

| Nivel | Dictamen |
| --- | --- |
| Ficha técnica v2 | Publica votos, medias, ratios y porcentajes del pack `analysis_pack_v2` |
| Motor `analysis_engine_v2` | Calcula el inventario ADR-058 y lo usa para dirección, umbral y objetivos |
| Laboratorio de selección | No selecciona indicadores, no barre parámetros y no valida un pack distinto |

## Cableado

[`card_v1.py:65-67`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py) llama a `compute_analysis_votes` y `family_percent`.
[`votes_v1.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/votes_v1.py) importa y llama las funciones de [`compute.py`](../../../../packages/py/analytics/src/bolsa_analytics/indicators/compute.py).
[`technical_analysis_service.py:111-115`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py) publica con `build_technical_analysis_card`.
[`replay_technical_analysis_v2.py:99-100`](../../../../scripts/research/replay_technical_analysis_v2.py) usa el mismo motor.
La UI [`technical-analysis-card.tsx:237-238`](../../../../apps/web/src/features/trading/technical-analysis-card.tsx) muestra votos de medias e indicadores.

[`improvement_v1.py:16`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/improvement_v1.py) solo declara candidatos de umbral `(65, 35)`, `(70, 30)` y `(55, 45)`.

## Inventario medido

En la última vela del replay (2026-12-22), BBVA y SAN publican las 10 claves de medias, las 15 de indicadores y las 8 ratios. Ningún miembro declara hueco. ZigZag confirma estructura y no vota.

Ponderación observada:

| Valor | Familias de medias | Familias de indicadores | Dirección |
| --- | ---: | ---: | --- |
| BBVA | 2 / 5 = 40 % | 1 / 5 = 20 % | Bajista |
| SAN | 3 / 5 = 60 % | 2 / 5 = 40 % | Neutro |

Esos porcentajes coinciden con el recuento de familias y con `lastCard` del replay original.

BBVA 2026-12-22, cierre 21,49: umbral PSAR 21,672208; T1 Camarilla S1 21,263418. SAN queda NEUTRO, sin umbral ni objetivo.

Lookback vivo 400 vs replay 500: dirección, estado y porcentajes coinciden en la última vela. El inventario de claves también coincide.

## PIT por indicador

La sonda publica en el índice 200 (2025-10-21), muta la vela 201 (2025-10-22) y reconstruye la ficha con `daily[:201]`. En BBVA y SAN no cambian votos, ratios, umbral, objetivos ni ZigZag. El control que incluye la vela mutada sí cambia la huella.

## Goldens

[`indicator_golden.json`](../../../../packages/py/analytics/tests/fixtures/indicator_golden.json) cubre SMA, EMA, RSI, Williams %R, ADX, Aroon, PSAR, SuperTrend y Elder. Varios de esos casos usan un periodo distinto al de la ficha. PSAR 0.02/0.2 sí coincide.

Sin golden numérico: MACD, estocástico lento 14/3/5, DEMA, TEMA, Vortex, CMO, TRIX, Coppock, Repulse, ROCnROLL, ZigZag y los cuatro pivots. Los indicadores nuevos del pack solo tienen un test de existencia (`último valor no es None`) en [`test_analysis_card_v1.py:47-63`](../../../../packages/py/analytics/tests/test_analysis_card_v1.py).

Este ciclo declara esos huecos. No añade goldens ni retoca fórmulas: no apareció un error de cálculo que invalide la ficha.

## Matriz

| Verificación | Veredicto |
| --- | --- |
| Cálculo de RSI, MACD, Aroon, etc. | HALLAZGO: implementado; goldens incompletos |
| Uso por `analysis_engine_v2` | OK |
| Valores publicados | HALLAZGO: valor, voto y hueco sí; parámetros en la etiqueta; fecha en la ficha |
| Medias móviles | OK |
| Pivot Points | HALLAZGO: cálculo presente; sin test numérico |
| PIT por indicador | OK |
| Selección de indicadores | NO IMPLEMENTADO |
| Optimización | NO IMPLEMENTADO |
| Validación | PARCIAL: walk-forward solo de umbrales |
| ACK | HALLAZGO: sin identidad inmutable |
| Rollback | HALLAZGO: un solo nivel `previous` |

## Qué no se hizo

- No se retocaron umbrales, T1 ni el pack.
- No se implementó selección ni barrido de parámetros.
- No se auditó P2-A.
- No se encendió AUTO/PAPER.
- No se reescribió el expediente original de la ficha v2.

## Siguiente

P2-A, goldens del pack, identidad inmutable de ACK y el laboratorio de selección/optimización quedan para ciclos posteriores e independientes.
