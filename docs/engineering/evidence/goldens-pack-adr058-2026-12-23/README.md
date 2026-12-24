# Goldens numéricos del pack ADR-058 — 2026-12-23

**Dictamen de entrada:** [`dictamen-goldens-pack-adr058-2026-12-23.md`](../../dictamen-goldens-pack-adr058-2026-12-23.md)

**Dictamen de consistencia documental:** [`dictamen-goldens-pack-adr058-consistencia-documental-2026-12-23.md`](../../dictamen-goldens-pack-adr058-consistencia-documental-2026-12-23.md)

**Dictamen de la segunda incorporación:** [`dictamen-goldens-pack-adr058-segunda-incorporacion-2026-12-23.md`](../../dictamen-goldens-pack-adr058-segunda-incorporacion-2026-12-23.md)

**Dictamen de la tercera incorporación:** [`dictamen-goldens-pack-adr058-tercera-incorporacion-2026-12-23.md`](../../dictamen-goldens-pack-adr058-tercera-incorporacion-2026-12-23.md)

**Dictamen de la cuarta incorporación:** [`dictamen-goldens-pack-adr058-cuarta-incorporacion-2026-12-23.md`](../../dictamen-goldens-pack-adr058-cuarta-incorporacion-2026-12-23.md)

**Dictamen de la quinta incorporación:** [`dictamen-goldens-pack-adr058-quinta-incorporacion-2026-12-23.md`](../../dictamen-goldens-pack-adr058-quinta-incorporacion-2026-12-23.md)

**Dictamen de la sexta incorporación:** [`dictamen-goldens-pack-adr058-sexta-incorporacion-2026-12-23.md`](../../dictamen-goldens-pack-adr058-sexta-incorporacion-2026-12-23.md)

**Dictamen de la séptima incorporación:** [`dictamen-goldens-pack-adr058-septima-incorporacion-2026-12-23.md`](../../dictamen-goldens-pack-adr058-septima-incorporacion-2026-12-23.md)

**Dictamen de la octava incorporación:** [`dictamen-goldens-pack-adr058-octava-incorporacion-2026-12-23.md`](../../dictamen-goldens-pack-adr058-octava-incorporacion-2026-12-23.md)

**Dictamen de la novena incorporación:** [`dictamen-goldens-pack-adr058-novena-incorporacion-2026-12-23.md`](../../dictamen-goldens-pack-adr058-novena-incorporacion-2026-12-23.md)

**Dictamen de la décima incorporación:** [`dictamen-goldens-pack-adr058-decima-incorporacion-2026-12-23.md`](../../dictamen-goldens-pack-adr058-decima-incorporacion-2026-12-23.md)

**Dictamen de la undécima incorporación:** [`dictamen-goldens-pack-adr058-undecima-incorporacion-2026-12-23.md`](../../dictamen-goldens-pack-adr058-undecima-incorporacion-2026-12-23.md)

**Revisión de premisas de la ficha:** [`revision-premisas-ficha-adr058-2026-12-23`](../revision-premisas-ficha-adr058-2026-12-23/README.md)

Contraste del pack de la ficha `analysis_pack_v2` contra una referencia numérica independiente.
P0/P1 permanece cerrado. No se cambiaron umbrales 60/40, T1, pack ni AUTO. El JSON original no se reescribió (`sha256` `5acd7650ac3a473bac6a16bb7e114bbf63e2503a1f79cafc8cb2d46b397e0786`).

Artefactos de prueba:

- [`packages/py/analytics/tests/analysis_pack_v2_reference.py`](../../../../packages/py/analytics/tests/analysis_pack_v2_reference.py) — fórmulas independientes; no importa `compute.py`
- [`packages/py/analytics/tests/fixtures/analysis_pack_v2_golden.json`](../../../../packages/py/analytics/tests/fixtures/analysis_pack_v2_golden.json) — barras, convenciones y digest esperados
- [`packages/py/analytics/tests/test_analysis_pack_v2_golden.py`](../../../../packages/py/analytics/tests/test_analysis_pack_v2_golden.py) — 32 tests
- [`packages/py/analytics/tests/generate_analysis_pack_v2_golden.py`](../../../../packages/py/analytics/tests/generate_analysis_pack_v2_golden.py) — regenera el fixture desde la referencia

Los goldens de gráfico en `indicator_golden.json` siguen cubriendo paridad Py/TS con otros periodos. No cierran el pack de la ficha.

## Dictamen

El motor calcula el pack ADR-058 con los periodos de la ficha y coincide con la referencia independiente en la serie completa. No apareció una discrepancia numérica que obligue a retocar fórmulas.

Precio/media se publica y no vota. Un indicador no queda acreditado solo porque el último valor no sea `None`: cada serie declara calentamiento, nulos, primer valor definido y último valor.

Selección, optimización, P2-A y ACK inmutable siguen fuera de este ciclo.

## Cobertura

Periodos de la ficha: SMA/EMA 7/20/50/100, DEMA 21, TEMA 21, RSI 14, Stochastic 14/3/5, Williams %R 14, CMO 20, MACD 12/26/9, TRIX 15/9, ADX 14, Vortex 21, Aroon 14, SuperTrend 10/3, PSAR 0.02/0.2, Elder Ray 13, Repulse 5/40/3, Coppock, ROCnROLL 10/10, ZigZag 10 % y los cuatro pivots.

Casos: inicialización, calentamiento, datos insuficientes, periodo inválido, denominador cero, rango plano y tolerancia `1e-9`.

Batería: `python -m pytest packages/py/analytics/tests/test_analysis_pack_v2_golden.py -q` → 32 passed.

## Hallazgos de contrato

Estos huecos se declaran. No se cambió la ficha publicada.

| Elemento | Hecho medido |
| --- | --- |
| ZigZag | Un pivote solo aparece cuando el retroceso del 10 % ya ocurrió. El tramo abierto no se publica. |
| ZigZag | La referencia guarda `extremeTimestamp` y `confirmationTimestamp`. En la serie golden, el primer máximo está en `2024-01-29` y se confirma en `2024-02-07`. |
| ZigZag publicado | `zigzagConfirmed` lleva `timestamp` y `price`. Ese `timestamp` es la fecha del extremo, no la de confirmación. No hay campo `confirmationTimestamp`. |
| Pivots | Standard, Woodie, Camarilla y Fibonacci coinciden con las fórmulas independientes sobre H/L/C de la vela anterior. |
| Pivots publicados | T1/T2 publican `price`, `method` y `family`. No publican OHLC de la sesión de referencia ni el instante de disponibilidad. |

## Qué no se hizo

- No se retocaron umbrales, T1, pack, fórmulas ni AUTO.
- No se cambió el contrato publicado de ZigZag ni de pivots.
- No se abrió P2-A, laboratorio de selección ni ACK inmutable.
- No se reescribió el expediente original de la ficha v2.

## Siguiente

Cadena documental de incorporaciones de dictamen: cerrada. No procede una duodécima copia equivalente.

La siguiente entrada debe aportar evidencia nueva: selección/optimización, P2-A, identidad inmutable de ACK, o contrato temporal de ZigZag y pivots. Revisión de premisas: [`revision-premisas-ficha-adr058-2026-12-23`](../revision-premisas-ficha-adr058-2026-12-23/README.md).
