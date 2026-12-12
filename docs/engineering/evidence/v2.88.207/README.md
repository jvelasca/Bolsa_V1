# Evidence pack — `v2.88.207-beta` / package `2.11.207-beta`

## Qué sella

Fase 1 **micro-slice**: `PortfolioAutoPolicy.risk_budget_pct` alimenta el
`risk_budget` del snapshot del worker cuando `enabled=True`. Workers OFF. Sin
migración.

## Cambios

| Ítem | Detalle |
|------|---------|
| `risk_budget_pct_for_snapshot` | enabled → policy pct; else tunables/env |
| Worker | carga policy antes del snapshot; pasa `portfolio_policy=` |

## Fuera de alcance

Pesos por convicción · rebalanceo · optimizador ON · presupuesto día/semana · P2/N6/N7 · G1 · Fase 3

## Gates

- tests motor-wire / snapshot / worker integration (risk budget)
- bump → `2.11.207-beta`
- head Alembic → `071_feedback_state`
