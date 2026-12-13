# Evidence pack — `v2.88.218-beta` / package `2.11.218-beta`

## Qué sella

1. **Sim Walk S2 (métricas + benchmarks + contraste C opcional):** sobre
   `run_mode_a` (S1/S1.1) publica métricas de run — retorno neto, max
   drawdown, Sharpe anualizado — más buy & hold del universo y exceso vs
   B&H. Schema `SCHEMA_VERSION=dia-d-sim-walk-v3`.
2. **Contrato de bases:** `return_basis = gross_slippage_bps_only` (fricción
   = slippage fijo en bps; sin `TradingCost`/comisiones); `curve_basis = MTM`
   (curva diaria mark-to-market del libro virtual).
3. **Contraste C opcional:** día a día vs libro real vía columnas del walker
   ADR-055 (`dia_d_walk` market/book); no muta el walker ni sustituye as-run.
4. **Hereda S1.1:** cupos, SELLs PositionManager, régimen PIT, fail-closed
   cash, honestidad artefacto (`truncated`, `portfolioFeedback: null`);
   sello previo [`v2.88.217`](../v2.88.217/README.md).

Workers OFF. Head Alembic `073`. DINERO VIRTUAL. Sin API `/dia-d-sim` (S3).
Sin UI (S4).

## Cerrado vs límites conocidos

| # | Ítem | Estado en S2 |
|---|------|----------------|
| 1 | Cupos snapshot desde fills virtuales | **Cerrado** (S1.1) |
| 2 | PositionManager SELLs + stop ratchet | **Cerrado** (S1.1) |
| 3 | Régimen PIT (`regime` / `regime_by_symbol`) | **Cerrado** (S1.1) |
| 4 | Reject insufficient cash (no parcial silencioso) | **Cerrado** (S1.1) |
| 5 | `TradingCost` / comisiones | **Límite conocido** (solo slippage bps; `return_basis` lo declara) |
| 6 | `SimSignalProvider` PIT producción | **Límite conocido** (protocol + test fixture) |
| 7 | Flag `truncated` en artefacto | **Cerrado** (S1.1) |
| 8 | Índice día→barra (O(1) lookup) | **Cerrado** (S1.1) |
| 9 | `portfolio_feedback=None` Modo A | **Límite conocido** (declarado en artefacto) |
| — | Métricas + B&H + excess + bases | **Cerrado** (S2) |
| — | Contraste C opcional (`dia_d_walk` columns) | **Cerrado** (S2, opcional) |
| — | Exit path: RISK_OFF/HALTED / trail watermark worker | **Límite conocido** |

## Cambios

| Ítem | Detalle |
|------|---------|
| S2 módulo | `bolsa_application.dia_d_sim_walk` — métricas, B&H/excess, bases, contraste C opcional, schema v3 |
| Tests S2 | `test_dia_d_sim_walk.py` (métricas, B&H/excess, contraste opcional) |
| ADR | [056-dia-d-sim-walk.md](../../../adr/056-dia-d-sim-walk.md) S2 done |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md) · [ADR-055](../../../adr/055-dia-d-walk-calendario-realidad-c.md) · [ADR-056](../../../adr/056-dia-d-sim-walk.md)

## Fuera de alcance

S3 API async, S4 UI, S5 Modo B, S6 compare políticas, `TradingCost` en fills,
proveedor PIT de producción, LIVE, workers ON.

## Gates

- `pytest packages/py/application/tests/test_dia_d_sim_walk.py`
- bump → `2.11.218-beta`

## Release tag CI

Citar el job `certify` de `release-tag-ci.yml` cuando el tag `v2.88.218-beta`
esté en verde (no hay job literal POST-TAG).
