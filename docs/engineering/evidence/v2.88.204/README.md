# Evidence pack — `v2.88.204-beta` / package `2.11.204-beta`

## Qué sella

**Correctivo pre-2b** tras auditoría tip `2.11.203` (PASS M1–M4): cierra P1 y P4.
No abre productores 2b ni workers ON.

## Cambios

| Ítem | Detalle |
|------|---------|
| P1 hold manual en advisory | `manual_portfolio_*` aplica con `applied=True` en `advisory` y `governed`; muta `buy_frozen` / `manual_hold` |
| P1 rechazo en off | `noop` + `manual_ignored_feedback_off` (sin mutación; distinto de `feedback_off` genérico) |
| P4 gate PG | `test_portfolio_auto_feedback_concurrency_pg.py` en `lifecycle-pg` con `LIVE_PG_REQUIRED=1`; `--ignore` en pase offline |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md) enmendado (§3d)

## Fuera de alcance

- P2 (TTL / quién / motivo estructurado del hold)
- P3 (test head global Alembic)
- N6 / N7
- Productores automáticos (2b)

## Gates

- `pytest …/test_portfolio_auto_feedback.py` (incl. advisory/off manual)
- `pytest …/test_portfolio_auto_feedback_motor_wire.py` (advisory honra freeze)
- `pytest …/test_portfolio_auto_feedback_concurrency_pg.py` (`LIVE_PG_REQUIRED=1`)
- bump guard → `2.11.204-beta` (freeze `v2_87` replay `2.11.0-beta`)
- Alembic head → `071_feedback_state`
