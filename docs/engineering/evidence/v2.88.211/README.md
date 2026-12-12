# Evidence pack — `v2.88.211-beta` / package `2.11.211-beta`

## Qué sella

Correctivo cupos BUY: fill pending sin reserva usa `qty×price` como
candidato; fallo de `store.load` en el loader → `unmeasured`. Incluye tip
S1/S2 (cableado snapshot + techo duro). Workers OFF. Head Alembic `072`.

## Cambios

| Ítem | Detalle |
|------|---------|
| Fill candidate | `None` ⇒ `qty×price` (pending BUY no crea reserva) |
| Load fail | `BuyPeriodBudgetSnapshot(unmeasured=True)` en fill + execute_gated |
| S1/S2 tip | callers `opening_decision` + `spent+candidate > max` + intra-tick |
| ADR-054 | 4 decisiones de producto + semántica fill corregida |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md)

## Fuera de alcance

S3–S6 (reparto/comisiones/TZ/reserved_cash) · rebalanceo · Fase 3 · P2/N6/N7/G1

## Gates

- `test_fill_pending_order.py` (candidate None, day veto, load unmeasured)
- `test_execute_gated_portfolio_trade.py` (load fail unmeasured)
- `test_opening_portfolio_auto_policy.py` / `test_portfolio_buy_period_budget.py`
- bump → `2.11.211-beta`
