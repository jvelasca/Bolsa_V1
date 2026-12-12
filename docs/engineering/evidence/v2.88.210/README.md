# Evidence pack — `v2.88.210-beta` / package `2.11.210-beta`

## Qué sella

Fase 1: cupos BUY día/semana en EUR fijos sobre `PortfolioAutoPolicy`.
Workers OFF. Migración `072_buy_notional_period_caps`.

## Cambios

| Ítem | Detalle |
|------|---------|
| Campos | `buyNotionalDayMax` / `buyNotionalWeekMax` (`null` = off) |
| Migración | `072` columnas nullable + CHECK `IS NULL OR > 0` |
| Gate | `plan_v2_tick` + `opening_decision` veto BUY; techo `spent+notional > max` |
| Gasto | fills `sim_fill_finance_context` (UTC día / ISO week) + reservas BUY |
| Callers | worker → `plan_v2_tick`; `execute_gated` / `fill_pending` cargan snapshot |
| Intra-tick | compras ya aprobadas del tick se descuentan del remanente |
| Codes | `portfolio_buy_day_budget_exceeded`, `…_week_…`, `…_unmeasured` |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md)

## Fuera de alcance

Rebalanceo target-% · optimizador ON · Fase 3 sim+promover · P2/N6/N7 · G1

## Gates

- `test_portfolio_buy_period_budget.py`
- `test_portfolio_auto_policy_motor_wire.py` (day budget / unmeasured)
- `test_opening_portfolio_auto_policy.py`
- Alembic head `072` + len≤32
- bump → `2.11.210-beta`
