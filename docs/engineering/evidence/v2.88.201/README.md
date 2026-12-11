# Evidence pack — `v2.88.201-beta` / package `2.11.201-beta`

## Qué sella

**Correctivo** del bucle Feedback → motor (auditoría tip `2.11.200`, H1–H7).
No abre 2b/productores ni workers ON.

## Cambios

| Ítem | Detalle |
|------|---------|
| H1 unfreeze | `buy_unfreeze` + `cash_restored` / `gross_restored` / `self_eval_recovered` / `portfolio_limits_ok`; autolift `__portfolio__` en worker |
| H2 identidad | Ancla `strategy_definition_id`; OR `strategy_version` / instrumento; dual-write |
| H3/H4 snapshot | Migración `071_portfolio_auto_feedback_state`; hot path O(1); `store.session` público |
| H5 peso noop | `portfolio_feedback_weight_noop` + log si `max_risk_per_trade_pct` es `None` |
| H6 caché API | Sin caché de proceso; lectura desde snapshot BD |
| H7 UI | Banners freeze / feedback ilegible + `GET .../state` |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md) enmendado (correctivo)

## Fuera de alcance

- Productores automáticos (2b)
- Presupuesto día/semana, rebalanceo, simulador DÍA-D
- Hotfix G1 allowlist de ventas

## Gates

- `pytest …/test_portfolio_auto_feedback.py` + `test_portfolio_auto_feedback_motor_wire.py` (+ policy wire)
- bump guard → `2.11.201-beta` (freeze `v2_87` replay `2.11.0-beta`)
- Alembic head → `071_portfolio_auto_feedback_state`
