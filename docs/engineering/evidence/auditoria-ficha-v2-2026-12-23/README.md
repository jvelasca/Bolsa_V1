# Auditoría P0/P1 — ficha de análisis v2 — 2026-12-23

Contraste del expediente [`ficha-analisis-v2-2026-12-23`](../ficha-analisis-v2-2026-12-23/) con el código que publica, cierra y mide las fichas.
No se cambiaron umbrales 60/40, pesos, regla de T1 ni AUTO. El JSON original no se reescribió (`sha256` `5acd7650ac3a473bac6a16bb7e114bbf63e2503a1f79cafc8cb2d46b397e0786`, igual antes y después).

Artefactos de esta auditoría:

- [`contraste-replay.json`](./contraste-replay.json) — reejecución, fingerprints, look-ahead, perfil y propuestas
- [`cards-bbva-mc.json`](./cards-bbva-mc.json) / [`cards-san-mc.json`](./cards-san-mc.json) — desenlace por ficha
- [`matriz-p0-p1.json`](./matriz-p0-p1.json) — veredicto por ítem
- [`run_audit.py`](./run_audit.py) — reejecución de solo lectura hacia esta carpeta

La tasa de OBJETIVO ALCANZADO mide veracidad técnica. No es rentabilidad ni una operativa ganadora. AUTO queda fuera de este ciclo.

## Dictamen

El replay BBVA/SAN **se reproduce** con el motor actual: mismos N, hit rate, expectancy, R:R y rechazo 55/45.
La publicación del replay **no mira velas posteriores**.
Las fichas persistidas **no reescriben** la publicación al seguir el desenlace.

Eso no certifica capacidad predictiva económica. El hit rate ~90 % / ~86 % está inflado como recuento de oportunidades: casi todas las ventanas de 20 velas se solapan, T1 está muy cerca del cierre (R:R mediano 0,07 / 0,06) y 155/225 aciertos de BBVA y 159/212 de SAN ocurren en la **primera** vela posterior.

## P0

| Id | Veredicto | Evidencia |
| --- | --- | --- |
| PIT del replay | **OK** | [`replay_technical_analysis_v2.py:99-121`](../../../../scripts/research/replay_technical_analysis_v2.py) publica con `daily[:end+1]` y sigue con `daily[end+1:]`. [`card_v1.py:47-50`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py) declara que no mira velas posteriores. T1 usa pivots de la vela anterior ([`levels_v1.py:89-94`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/levels_v1.py)). SMA/EMA/SuperTrend/PSAR recorren solo el prefijo recibido. Sonda: mutar la última vela de la serie no cambia la ficha publicada en el índice 200. Recorte de vela abierta: replay omite `1d` con fecha `>= today` (`:78-79`); vivo usa `_closed_bars` ([`technical_analysis_service.py:35-45`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py)). |
| Reproducibilidad numérica | **OK** | Reejecución 2026-12-23T13:23Z: BBVA N=248, hit 90,73 %, expectancy +0,0433 R, R:R 0,1769. SAN N=247, hit 85,83 %, expectancy −0,0229 R, R:R 0,1957. Improvement `rejected_by_gate`. Contraste `match: true`. |
| Traza del expediente original | **HALLAZGO** | [`replay-bbva-san.json`](../ficha-analisis-v2-2026-12-23/replay-bbva-san.json) guarda agregados, `generatedAt` y `lastCard`. No guarda lista por ficha, huella de las 500 velas ni umbrales 60/40. Esta auditoría añade fingerprints de serie: BBVA `27ec7419…`, SAN `105c146d…`. Ventana 2025-01-09 → 2026-12-22. |
| Fichas persistidas | **OK** | [`update_follow_up`](../../../../packages/py/infrastructure/src/bolsa_infrastructure/database/repositories/technical_analysis_repository.py) solo escribe `status`, `outcome`, `news` y `updated_at`. El seguimiento lee umbral y T1 de la publicación original ([`technical_analysis_service.py:239-244`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py)). v1 sigue reglas v1 (`engine_version` de la fila). El replay de investigación **sí** recalcula con `analysis_engine_v2`; no es el historial persistido. BD local: 10 fichas (7 v1, 3 v2); ninguna cerrada todavía. Las v2 llevan `barsFingerprint`; las v1 no. |
| T1 y estados terminales | **HALLAZGO** | Motor y tests cubren INCONCLUSIVE sin `1h`, dos cierres → INVALIDADO, perforación aislada → UMBRAL PERFORADO, 20 cierres válidos → UMBRAL CONSERVADO, hueco → sigue EN CURSO. Etiquetas UI coinciden ([`technical-analysis-card.tsx:72-82`](../../../../apps/web/src/features/trading/technical-analysis-card.tsx)). La ficha muestra la evidencia del desenlace, pero no una glosa fija de que perforado ≠ invalidado ≠ conservado. OpenAPI del GET es `additionalProperties: true` ([`openapi.json:40306-40310`](../../../../apps/web/api/openapi.json)): el contrato HTTP no enumera estados. Hueco ADR vs código con `1h`: si el umbral se perfora antes que T1, ADR-058 §10 dice que esa vela cuenta como cierre adverso; [`outcome_v1.py:234`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) solo incrementa la racha si el **cierre diario** queda más allá. En este replay `hourlyBars=0`, así que no altera BBVA/SAN. No hay test de `threshold_first`. |

Lookback vivo 400 vs replay 500: en la última vela de BBVA y SAN, dirección, estado y porcentajes coinciden. Eso no demuestra igualdad en todas las fechas históricas.

## P1

### Denominadores y solape

Replay: 421 fichas publicadas por valor (índices 59…479 sobre 500 velas; las últimas 20 no cierran ventana).

| Recuento | BBVA | SAN |
| --- | ---: | ---: |
| Publicadas | 421 | 421 |
| Operables al publicar | 254 | 251 |
| Cerradas operables (N del hit rate) | 248 | 247 |
| OBJETIVO ALCANZADO | 225 | 212 |
| INVALIDADO | 23 | 33 |
| UMBRAL CONSERVADO | 0 | 2 |
| UMBRAL PERFORADO | 1 | 1 |
| INCONCLUSIVE | 5 | 2 |
| NEUTRO | 105 | 106 |
| SIN OBJETIVO | 62 | 64 |
| EN CURSO | 0 | 1 |
| Hit rate | 90,73 % | 85,83 % |
| Ventanas cerradas que se solapan con otra | 247 / 248 | 246 / 247 |
| Episodios no solapados (salto ≥ 20 velas) | 21 | 21 |
| Hit rate por episodio | 76,19 % | 95,24 % |
| Alcista: N / hit | 135 / 97,04 % | 136 / 91,18 % |
| Bajista: N / hit | 113 / 83,19 % | 111 / 79,28 % |

El hit rate **sí** excluye INCONCLUSIVE y UMBRAL PERFORADO ([`outcome_v1.py:31-39, 501-507`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py)). N=248 no equivale a 248 oportunidades independientes. El intervalo de Wilson ingenuo (BBVA 86,5–93,7 %) **no** es válido bajo solape. El recorte a 21 episodios es un control conservador de independencia de diseño, no un hit rate corregido oficial.

Causa mecánica del acierto alto: T1 es el pivot más cercano. BBVA: 235/254 fichas con objetivo cercano; R:R mínimo 0,0002; 155 aciertos en la vela 1. SAN: 226/251 cercanas; 159 aciertos en la vela 1.

### Expectancy de referencia

Fórmula ([`outcome_v1.py:461-482`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py)):

- 1R = distancia cierre de publicación → umbral
- OBJETIVO ALCANZADO: `+ |T1 − entrada| / 1R`
- INVALIDADO o INCONCLUSIVE: `−1`
- UMBRAL CONSERVADO / PERFORADO: marca al cierre de la vela 20, en R
- Sin costes, spread, fill, hueco de apertura ni tamaño de posición

El scorecard **excluye** INCONCLUSIVE y PERFORADO de la media ([`outcome_v1.py:501-507`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py); test [`test_analysis_card_v1.py:248-280`](../../../../packages/py/analytics/tests/test_analysis_card_v1.py)). ADR-058 §10 pide informar el `-1R` de las inconclusas **aparte**. El expediente original no lo hace.

| Expectancy | BBVA | SAN |
| --- | ---: | ---: |
| Scorecard (solo N operable cerrado) | +0,0433 R | −0,0229 R |
| Media si se añaden inconclusas a −1R | +0,0227 R | −0,0307 R |
| Media de la ficha perforada | −0,8612 R | −0,9279 R |

SAN confirma el dictamen: hit rate 85,83 % y expectancy de referencia negativa. El R:R medio ~0,18–0,20 no sostiene una lectura de rentabilidad.

### Replay diario sin `1h`

`hourlyBars: 0` en ambos valores. Las 5 + 2 velas con T1 y umbral en el mismo rango quedan INCONCLUSIVE. Preferible a inventar el orden. El replay diario no puede certificar esas 7 fichas.

### Candidato 55/45 y ACK

Reejecución: `rejected_by_gate`, mismas métricas OOS que el baseline, `integratesAutomatically: false`. `evaluate_improvement_candidate` no escribe perfil. [`save_profile`](../../../../packages/py/infrastructure/src/bolsa_infrastructure/database/repositories/technical_analysis_repository.py) solo se llama desde `acknowledge` y `veto` ([`technical_analysis_service.py:259-296`](../../../../packages/py/application/src/bolsa_application/technical_analysis_service.py)). En BD: `analysis_engine_profile` vacía (rigen 60/40) y `analysis_improvement_proposals` vacía. El rechazo no alteró el motor activo.

**HALLAZGO de identidad:** el perfil activo es una sola fila `id='active'` con JSON `previous`. No hay `profileVersion` inmutable. Un ACK no deja un identificador de versión autorizada más allá del `proposal.id` y `decided_at`. El veto restaura `previous` y lo pone a `null`. Un solo nivel de rollback.

### Otros desvíos P1

- Calendario: [`weekday_session_dates`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py) no usa festivos BME. ADR-058 §12 pide manifiesto si está disponible. Un festivo sin barra deja la ficha en curso; no finge conservación.
- Bucle de mejora: [`improvement_v1.py:35-56`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/improvement_v1.py) publica desde el índice 60 (el replay de investigación desde 59), no pasa `as_of_bar_date`, `session_dates` ni `1h`. En BBVA a 60/40 eso mueve el recuento interno de 248 a 247. El rechazo 55/45 no depende de ese off-by-one para seguir rechazado, pero la medición de mejora no es idéntica al replay del expediente.

## Qué no se hizo

- No se retocaron umbrales ni pesos.
- No se encendió AUTO/PAPER ni se midió cartera AUTO.
- No se auditó P2 (otros activos y periodos de diseño).
- pytest de ficha: 25 passed. vitest `operativa-analisis-diario.test.tsx`: 4 passed.

## Siguiente

P2: repetir el replay en otros valores y en un tramo no usado para diseñar 60/40. Corregir, en un ciclo posterior, la traza por ficha, la glosa de estados, el `-1R` aparte, la identidad de versión del ACK y el camino `1h` umbral-primero. AUTO sigue fuera hasta un plan propio.
