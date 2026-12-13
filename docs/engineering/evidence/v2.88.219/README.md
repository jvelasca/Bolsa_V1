# Evidence pack — `v2.88.219-beta` / package `2.11.219-beta`

## Qué sella

1. **Sim Walk S2.1 (PIT + reparto + decision-diff):** cierra el límite 6 del
   ADR-056 con `FrozenExecutableSimSignalProvider` (executables congelados
   Mode A + `evaluate_strategy_last_bar` sobre barras `≤ D`). Schema
   `SCHEMA_VERSION=dia-d-sim-walk-v4`.
2. **Métricas de reparto/actividad:** turnover, hit rate, exposición /
   cash weight, concentración (HHI + maxWeight valor/sector), histograma de
   vetos, utilización de cupos, round-trips cerrados. Huecos → `None` /
   `available=false`.
3. **decisionContrast:** diff día a día de fills sim vs fills reales
   alineado por **día de fill** (no decide-vs-decide).
4. **Honestidad:** `rf=0` en Sharpe; cupos al día de fill + `reserved≈0`;
   stop → fill en `open(D+1)` (gap).
5. **Runner headless:** `apps/api-python/scripts/v2_219_dia_d_sim_walk_s21.py`
   (`--demo` / `--input-json` / `--account-id`).
6. **Hereda S2:** métricas retorno/DD/Sharpe + B&H + contraste C equity;
   sello previo [`v2.88.218`](../v2.88.218/README.md).

Workers OFF. Head Alembic `073`. DINERO VIRTUAL. Sin API `/dia-d-sim` (S3).
Sin UI (S4).

## Cerrado vs límites conocidos

| # | Ítem | Estado en S2.1 |
|---|------|----------------|
| 1–4, 7–8 | Paridad S1.1 | **Cerrado** (S1.1) |
| 5 | `TradingCost` / comisiones | **Límite conocido** (solo slippage bps) |
| 6 | `SimSignalProvider` PIT producción | **Cerrado** (S2.1) |
| 9 | `portfolio_feedback=None` Modo A | **Límite conocido** (S5 / Mode B) |
| — | Métricas S2 + B&H + contraste C | **Cerrado** (S2) |
| — | Reparto / vetos / round-trips / decisionContrast | **Cerrado** (S2.1) |
| — | Exit path: RISK_OFF/HALTED / trail watermark | **Límite conocido** |

## Cambios

| Ítem | Detalle |
|------|---------|
| Proveedor PIT | `bolsa_application.dia_d_sim_signal_provider` |
| Métricas S2.1 | `dia_d_sim_walk_metrics` — allocation + decisionContrast; schema v4 |
| Runner | `v2_219_dia_d_sim_walk_s21.py` |
| Tests | `test_dia_d_sim_signal_provider.py` + extensión metrics/walk |
| ADR | [056-dia-d-sim-walk.md](../../../adr/056-dia-d-sim-walk.md) S2.1 done |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md) · [ADR-055](../../../adr/055-dia-d-walk-calendario-realidad-c.md) · [ADR-056](../../../adr/056-dia-d-sim-walk.md)

## Fuera de alcance

S3 API async, S4 UI, S5 Modo B, S6 compare políticas, `TradingCost` en fills,
LIVE, workers ON.

## Gates

- `pytest packages/py/application/tests/test_dia_d_sim_walk.py packages/py/application/tests/test_dia_d_sim_walk_metrics.py packages/py/application/tests/test_dia_d_sim_signal_provider.py`
- bump → `2.11.219-beta`

## Release tag CI

Citar el job `certify` de `release-tag-ci.yml` cuando el tag `v2.88.219-beta`
esté en verde (no hay job literal POST-TAG).
