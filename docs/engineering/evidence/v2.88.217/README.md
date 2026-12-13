# Evidence pack — `v2.88.217-beta` / package `2.11.217-beta`

> S2 follow-up (métricas / B&H / contraste C): evidence [`v2.88.218`](../v2.88.218/README.md) / package `2.11.218-beta`.

## Qué sella

1. **Sim Walk S1.1 (paridad pre-S2):** cierra huecos de S1 en `run_mode_a` —
   cupos `buy_period_budget`, SELLs vía PositionManager, régimen PIT,
   fail-closed de fills no asequibles, honestidad de artefacto
   (`SCHEMA_VERSION=dia-d-sim-walk-v2`, `truncated`, `portfolioFeedback: null`,
   índice día→barra).
2. **Límites declarados:** sin `TradingCost`/comisiones más allá de slippage
   bps; sin `SimSignalProvider` PIT de producción (protocolo + fixture);
   `portfolio_feedback=None` intencional Modo A; salidas sin gobernador
   RISK_OFF/HALTED ni trail watermark completo del worker.
3. **Hereda S1:** bucle Modo A, libro virtual, fill open D+1 + slippage,
   etiqueta `hindsight`, promote `armed=false` (sello previo
   [`v2.88.216`](../v2.88.216/README.md)).

Workers OFF. Head Alembic `073`. DINERO VIRTUAL. Sin API `/dia-d-sim` (S3).

## Cerrado vs límites conocidos

| # | Ítem | Estado en S1.1 |
|---|------|----------------|
| 1 | Cupos snapshot desde fills virtuales | **Cerrado** |
| 2 | PositionManager SELLs + stop ratchet | **Cerrado** |
| 3 | Régimen PIT (`regime` / `regime_by_symbol`) | **Cerrado** |
| 4 | Reject insufficient cash (no parcial silencioso) | **Cerrado** |
| 5 | `TradingCost` / comisiones | **Límite conocido** (solo slippage bps) |
| 6 | `SimSignalProvider` PIT producción | **Límite conocido** (protocol + test fixture) |
| 7 | Flag `truncated` en artefacto | **Cerrado** |
| 8 | Índice día→barra (O(1) lookup) | **Cerrado** |
| 9 | `portfolio_feedback=None` Modo A | **Límite conocido** (declarado en artefacto) |
| — | Exit path: RISK_OFF/HALTED / trail watermark worker | **Límite conocido** |

## Cambios

| Ítem | Detalle |
|------|---------|
| S1.1 módulo | `bolsa_application.dia_d_sim_walk` — cupos, SELL, régimen, reject cash, schema v2 |
| Smoke régimen | `portfolio_auto_policy_saved.simulate_saved_policy` sin `BULL_TREND` silencioso |
| Tests S1.1 | `test_dia_d_sim_walk.py` (cupos, stop→SELL, régimen, parcial, truncado) |
| ADR | [056-dia-d-sim-walk.md](../../../adr/056-dia-d-sim-walk.md) S1.1 done |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md) · [ADR-055](../../../adr/055-dia-d-walk-calendario-realidad-c.md) · [ADR-056](../../../adr/056-dia-d-sim-walk.md)

## Fuera de alcance

S2 métricas/contraste C, S3 API async, S4 UI, S5 Modo B, S6 compare políticas,
`TradingCost` en fills, proveedor PIT de producción, LIVE, workers ON.

## Gates

- `pytest packages/py/application/tests/test_dia_d_sim_walk.py`
- `pytest packages/py/application/tests/test_portfolio_auto_policy_saved.py`
- bump → `2.11.217-beta`

## Release tag CI

Citar el job `certify` de `release-tag-ci.yml` cuando el tag `v2.88.217-beta`
esté en verde (no hay job literal POST-TAG).
