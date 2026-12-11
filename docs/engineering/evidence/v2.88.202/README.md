# Evidence pack — `v2.88.202-beta` / package `2.11.202-beta`

## Qué sella

**Correctivo de robustez** del bucle Feedback → motor (auditoría tip `2.11.201`,
hallazgos N1–N5). No abre 2b/productores ni workers ON.

## Cambios

| Ítem | Detalle |
|------|---------|
| N1 fail-closed gross | `measure_portfolio_gross`: MV ausente ⇒ `None`; autolift no descongela |
| N2 snapshot lock | `ensure_feedback_state_row` + `FOR UPDATE`; bootstrap bajo lock; API apply / worker autolift; lock hasta commit/rollback |
| N3 bootstrap paginado | `list_all_feedback_events_chronological` keyset ASC hasta agotar |
| N4 histéresis | autolift: caja ≥ reserva×1,05; gross ≤ tope×0,95 |
| N5 mutate tras persist | worker: `assign_from` solo tras commit OK; `rollback` si falla |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md) enmendado (N1–N5)

## Fuera de alcance

- N6 (commit en sesión compartida del worker)
- N7 (`state` opcional en `persist_feedback_actions`)
- Productores automáticos (2b)
- Migración 071 contra Postgres en este sello (ya idempotente en `2.11.201`)

## Gates

- `pytest …/test_portfolio_auto_feedback.py` + `test_portfolio_auto_feedback_motor_wire.py` (+ policy wire)
- application filtrado `feedback|opening|auto_v2|portfolio_decision`
- bump guard → `2.11.202-beta` (freeze `v2_87` replay `2.11.0-beta`)
- Alembic head → `071_portfolio_auto_feedback_state`
