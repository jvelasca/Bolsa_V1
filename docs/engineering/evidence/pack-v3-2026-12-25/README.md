# Pack v3 — cierre del backlog RSI / ZigZag / pivots — 2026-12-25

Contrato versionado nuevo `analysis_pack_v3` para cerrar BK-PACK-01, BK-PACK-02
y BK-PACK-03 sin modificar `analysis_pack_v2`, `analysis_engine_v2`, la ficha
v2 ni sus goldens.

## Alcance implementado

| Ítem | Contrato v3 | Código | Prueba |
| --- | --- | --- | --- |
| BK-PACK-01 RSI en serie plana | `avg_gain == 0` y `avg_loss == 0` → `50.0` neutro; subida pura sigue `100.0` | [`pack_v3.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/pack_v3.py) `compute_rsi_v3` | `test_rsi_v3_*` |
| BK-PACK-02 ZigZag con confirmación | Publica `confirmationIndex`, `confirmationTimestamp`, `confirmationDate` y `availableAt`; el pivote no confirmado no entra en corte `as_of` | [`pack_v3.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/pack_v3.py) `compute_zigzag_v3` | `test_zigzag_v3_*` |
| BK-PACK-03 Pivots con trazabilidad | Publica OHLC de la vela de referencia, `session`, `referenceTimestamp` y `availableAt`; sin barra disponible en el corte no hay nivel | [`levels_v3.py`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/levels_v3.py) `resolve_targets_v3` | `test_pivots_v3_*` |

Referencia independiente y goldens nuevos:

- [`analysis_pack_v3_reference.py`](../../../../packages/py/analytics/tests/analysis_pack_v3_reference.py)
- [`analysis_pack_v3_golden.json`](../../../../packages/py/analytics/tests/fixtures/analysis_pack_v3_golden.json)
- [`test_analysis_pack_v3_contract.py`](../../../../packages/py/analytics/tests/test_analysis_pack_v3_contract.py)
- [`build_pack_v3_contract`](../../../../packages/py/analytics/src/bolsa_analytics/analysis/pack_v3.py)
  devuelve un bloque determinista con `pack=analysis_pack_v3`,
  `frozenV2.modified=false`, convención RSI plana, pivotes ZigZag y huecos
  declarados. No está conectado a `technical_analysis_service` ni a la ficha
  v2: su uso requiere autorización expresa del usuario.

## Verificación

Comandos ejecutados desde la raíz del repositorio:

```powershell
.\.venv\Scripts\python.exe -m pytest packages/py/analytics/tests/test_analysis_pack_v3_contract.py packages/py/analytics/tests/test_analysis_pack_v2_golden.py -q
.\.venv\Scripts\python.exe -m pytest packages/py/analytics/tests -q
```

Resultados:

- Pack v3 + goldens v2: **43 passed** (11 v3 + 32 v2).
- Suite completa de analytics: **1660 passed**, 2 warnings de `vectorbt`/`numba`
  preexistentes.
- `git diff` sobre `levels_v1.py`, `compute.py`, `test_analysis_pack_v2_golden.py`
  y `fixtures/analysis_pack_v2_golden.json`: **vacío**. v2 permanece intacto.

## Decisiones de contrato

- `RSI_FLAT_SERIES_CONVENTION_V3 = 50.0` y
  `FROZEN_V2_RSI_FLAT_SERIES_VALUE = 100.0` quedan declarados por separado.
- Un pivote ZigZag solo es visible cuando la barra de confirmación está
  disponible en el corte `as_of`; `extremeIndex`/`extremeTimestamp` conservan la
  vela del extremo y no se repintan.
- Los niveles de pivots v3 reutilizan la misma selección y jerarquía de
  `levels_v1.resolve_targets`, pero añaden trazabilidad temporal y filtrado
  `as_of` fail-closed.
- La versión v3 no altera umbrales 60/40, T1/T2, ponderaciones, estados ADR-058
  ni modos AUTO/PAPER/LIVE. `activationAllowed=false`.

## Huecos declarados

- El pack v3 no sustituye `level_v1` ni `analysis_pack_v2` en la ficha técnica.
- La promoción o cableado de v3 en publicaciones nuevas queda fuera de este
  ciclo y exige plan y autorización propios.
- El calendario de sesiones de mercado para pivots v3 usa fecha UTC y
  `availableAt` del timestamp de la vela; una integración con calendario BME
  específico queda para cuando se autorice su uso en el motor.
