# Replay de la ficha de análisis v2 — 2026-12-23

Replay de solo lectura sobre las últimas 500 velas diarias cerradas de BBVA.MC y SAN.MC.
Motor `analysis_engine_v2`. Script: `scripts/research/replay_technical_analysis_v2.py`.
Artefacto: [`replay-bbva-san.json`](./replay-bbva-san.json).

La tasa de OBJETIVO ALCANZADO mide veracidad técnica. No es rentabilidad ni una operativa ganadora.

## Resultado medido

| Valor | N cerradas | Hit rate | Expectancy de referencia | R:R medio T1 | Fichas con objetivo cercano |
| --- | ---: | ---: | ---: | ---: | ---: |
| BBVA | 248 | 90,73 % | +0,0433 R | 0,1769 | 235 / 254 |
| SAN | 247 | 85,83 % | −0,0229 R | 0,1957 | 226 / 251 |

SAN muestra el caso que el contrato quiere dejar visible: acierto técnico alto y expectancy de referencia negativa.

No había barras `1h` en BD para estos valores. Las velas con objetivo y umbral en el mismo rango quedaron `INCONCLUSIVE`.

La última ficha de BBVA (2026-12-22, cierre 21,49) queda bajista, medias 40 %, indicadores 20 %, EN CURSO.

## Verificación en vivo

Mercado → DECISIÓN, BBVA: ficha v2 EN CURSO, bajista, 40 % / 20 %, R:R 1,24, scorecard N 0, aviso «No es una orden». Dictamen **Mantener** y plan «aún sin plan armado» siguen aparte. SAN: ficha v2 NEUTRO, 60 % / 40 %, sin umbral. DÍA-D de SAN abre en dinero virtual con AUTO inactivo. Reanalizar no envía órdenes.

## Aprendizaje

Con BBVA+SAN, el candidato 55/45 reproducía las mismas métricas OOS que el baseline 60/40. Eso no es una mejora. Tras exigir mejora estricta, un candidato solo queda `awaiting_ack` si sube veracidad o expectancy de referencia sin empeorar la otra. Nada se integra sin ACK. AUTO sigue apagado.
