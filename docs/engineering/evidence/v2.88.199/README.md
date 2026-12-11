# Evidence pack — `v2.88.199-beta` / package `2.11.199-beta`

## Qué sella

**Fase 0** del cableado PortfolioAutoPolicy → motor AUTO (cierre B1/B2/G1 de la
auditoría tip `2.11.198`).

## Cambios

| Ítem | Detalle |
|------|---------|
| `plan_v2_tick` | Parámetro `portfolio_policy` + `portfolio_policy_load_failed` |
| Sizing | `enabled=True` → `decision_config_with_portfolio_policy` |
| Gate | `enabled=False` → veto BUY `portfolio_auto_policy_disabled` |
| Store fail | `portfolio_auto_policy_unavailable` |
| Worker | Carga store por tick; runtime real inyecta `PostgresPortfolioAutoPolicyStore` |
| G1 | `sell_notional_min` exime stop/protection/thesis/lifecycle… |
| Diversify | `min_names_target` reordena ranking (preferencia) |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md) enmendado

## Gates

- `pytest …/test_portfolio_auto_policy_motor_wire.py` + `test_opening_portfolio_auto_policy.py`
- `pytest …/test_auto_v2_entry.py` (regresión)
- bump guard → `2.11.199-beta` (freeze `v2_87` replay `2.11.0-beta`)
