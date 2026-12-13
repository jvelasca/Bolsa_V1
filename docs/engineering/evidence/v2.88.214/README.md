# Evidence pack — `v2.88.214-beta` / package `2.11.214-beta`

## Qué sella

Ancla S3–S6 de cupos BUY como **contrato** (FIFO / bruto / UTC / reserved
bruto) y pin de `CreatePendingOrder` sin reserva. Workers OFF. Head Alembic `073`.

## Cambios

| Ítem | Detalle |
|------|---------|
| Pin | `test_create_pending_order_no_reservation.py` |
| S3–S6 | tests + ADR-054 tabla residual |
| Doc | comentario en `CreatePendingOrder` |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md)

## Fuera de alcance

Allocator por pesos del cupo · fees en spend · TZ de sesión · LIVE · workers ON

## Gates

- `test_create_pending_order_no_reservation.py`
- `test_portfolio_buy_period_budget.py` (S3/S4/S6)
- bump → `2.11.214-beta`
