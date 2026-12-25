# Evidencia longitudinal y de generalización — 2026-12-25

**Dictamen explícito: `NO DEMOSTRADA` (MEJORA NO DEMOSTRADA).**

Este expediente no ejecuta backtests nuevos ni optimiza parámetros. Deriva de
forma determinista el dictamen de generalización desde el replay histórico de
solo lectura ya existente (`ficha-analisis-v2-2026-12-23/replay-bbva-san.json`)
y de la muestra viva de la reauditoría del mismo día.

## Fuentes

- [`replay-bbva-san.json`](../ficha-analisis-v2-2026-12-23/replay-bbva-san.json)
  — replay de 500 velas diarias cerradas por valor con `analysis_engine_v2`
  (`generatedAt=2026-12-23T13:04:08.692772+00:00`).
- [`muestra-viva-2026-12-25.json`](../reauditoria-premisas-2026-12-25/muestra-viva-2026-12-25.json)
  — sonda de solo lectura a `bolsa_v1`: `closedOperable=0`, 10 fichas abiertas o
  no operables, puerta ADR-059.2 cerrada.
- Script de derivación:
  [`derive_generalization_evidence.py`](./derive_generalization_evidence.py).
- Artefacto reproducible:
  [`dictamen-generalizacion-2026-12-25.json`](./dictamen-generalizacion-2026-12-25.json).

## Resultados por activo (N bruto y cierre)

| Valor | Barras diarias | Barras 1h | Fichas operables publicadas (N bruto) | Fichas con objetivo de cierre | Fichas cerradas operables | Objetivo alcanzado | Umbral conservado | Umbral perforado | Invalidado | Inconcluso | Hit rate técnico | Expectancy de referencia | R:R medio T1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BBVA.MC | 500 | 0 | 254 | 235 | 248 | 225 | 0 | 1 | 23 | 5 | 0.9073 | +0.0433 R | 0.1769 |
| SAN.MC | 500 | 0 | 251 | 226 | 247 | 212 | 2 | 1 | 33 | 2 | 0.8583 | −0.0229 R | 0.1957 |

No concluyentes separados del hit rate:

- BBVA: `neutral=105`, `no_target=62`, `threshold_pierced=1`, `inconclusive=5`.
- SAN: `neutral=106`, `no_target=64`, `threshold_pierced=1`, `inconclusive=2`.

La tasa de OBJETIVO ALCANZADO mide veracidad técnica, no rentabilidad. SAN es el
caso visible de acierto técnico alto con expectancy de referencia negativa.

## Criterios de generalización

| Criterio | Evidencia | Resultado |
| --- | --- | --- |
| Veracidad fuera de muestra | Baseline y candidato 55/45: `closedCards=78`, `targetHit=72`, `invalidated=6`, `hitRate=0.9231` en ambos | **No mejora** |
| Expectancy de referencia | Baseline `0.0610 R`; candidato `0.0610 R`; SAN `−0.0229 R` | **No mejora / no positiva en todos** |
| Robustez temporal (walk-forward) | `walkForward=true` en la entrada, pero razones del gate: «El walk-forward no sostiene la mejora en dos tramos»; sin métricas separadas de dos tramos en el artefacto | **No demostrada** |
| Generalización entre activos | Solo 2 valores; el candidato no se sostiene en otro valor (`instrumentCount=2`) | **No demostrada** |
| Ausencia de sobreajuste | ADR-059.2 cerrada; sin hipótesis nuevas; sin muestra cerrada viva nueva; `integratesAutomatically=false`, `promotableToGlobal=false` | **No hay candidato promocionable** |

## Evidencia longitudinal

- El replay cubre 500 velas diarias por activo y un corte out-of-sample desde
  la publicación 350, pero no contiene un tramo hold-out reservado antes del
  diseño de hipótesis ni un activo no usado en el diseño.
- No hay barras `1h` en el replay (`hourlyBars=0` en BBVA y SAN), por lo que la
  evidencia no cubre el contrato horario de `threshold_first`.
- La muestra viva del 2026-12-25 no añade observaciones cerradas:
  `closedOperable=0` frente a las 20 exigidas por la puerta ADR-059.2.
- Por todo ello no existe evidencia longitudinal nueva que permita afirmar
  mejora sostenida.

## Dictamen

**`NO DEMOSTRADA`** — no se demuestra mejora generalizada del aprendizaje ni
de la ficha. Las fases condicionadas 2 y 4 no se ejecutaron porque la Fase 1
dejó la puerta ADR-059.2 cerrada; no se formularon hipótesis ni se reservó
hold-out. Diagnosticar y documentar no es aprender.

## Invariantes

- Solo lectura sobre artefactos existentes; no se consultó la BD para este
  dictamen (la cifra viva proviene de la sonda del expediente de reauditoría).
- `activationAllowed=false`; AUTO/PAPER/LIVE **OFF**; sin órdenes.
- No se reabre ADR-058 ni se modifican 60/40, T1/T2, pack v2, goldens v2 ni
  estados.
- Cualquier nueva evidencia de mejora exige abrir antes ADR-059.2 con
  autorización expresa, hipótesis reproducibles y hold-out reservado.
