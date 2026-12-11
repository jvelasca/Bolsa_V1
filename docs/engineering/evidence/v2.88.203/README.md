# Evidence pack — `v2.88.203-beta` / package `2.11.203-beta`

## Qué sella

**Correctivo pre-2b** tras auditoría tip `2.11.202` (PASS N1–N5): cierra M1–M4.
No abre productores 2b ni workers ON.

## Cambios

| Ítem | Detalle |
|------|---------|
| M1 bootstrap sin clobber | `load_feedback_state(for_update=False)` solo lee si hay cursor; si no, delega a ruta locked (nunca `DO UPDATE`) |
| M2 lock selectivo | `_v2_maybe_auto_unfreeze_portfolio` early-return si `__portfolio__` ∉ `buy_frozen` |
| M3 hold manual | `manual_portfolio_freeze` / `unfreeze` + `manual_hold` en snapshot; autolift y unfreeze auto respetan hold |
| M4 PG dos sesiones | `test_portfolio_auto_feedback_concurrency_pg.py` (serialización FOR UPDATE + no-clobber) |
| Fix 071 varchar(32) | revision `071_feedback_state` (18 chars); el id largo reventaba `upgrade head` |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md) enmendado (M1–M4)

## Fuera de alcance

- N6 (commit en sesión compartida del worker)
- N7 (`state` opcional en `persist_feedback_actions`)
- Productores automáticos (2b)

## Gates

- `pytest …/test_portfolio_auto_feedback.py` + motor wire + worker M2
- `pytest …/test_portfolio_auto_feedback_concurrency_pg.py` (PG real; skip sin DB)
- `pytest …/test_071_feedback_state_revision.py`
- application filtrado `feedback|opening|auto_v2|portfolio`
- bump guard → `2.11.203-beta` (freeze `v2_87` replay `2.11.0-beta`)
- Alembic head → `071_feedback_state`
