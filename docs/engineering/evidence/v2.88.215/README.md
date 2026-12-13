# Evidence pack — `v2.88.215-beta` / package `2.11.215-beta`

## Qué sella

1. **Promote fail-closed:** `promote_saved_policy` escribe siempre
   `enabled=False` (armar AUTO = PUT de política activa).
2. **Contrato S0 Sim Walk:** reloj point-in-time, `SimRunInputs` +
   `input_hash`, etiquetas `hindsight` / `walk-forward`, tests de
   no-lookahead y determinismo. Sin bucle diario (S1).

Workers OFF. Head Alembic `073`. DINERO VIRTUAL.

## Cambios

| Ítem | Detalle |
|------|---------|
| Promote | `portfolio_auto_policy_saved.promote_saved_policy` fuerza `enabled=False` |
| Tests promote | `test_portfolio_auto_policy_saved.py` |
| ADR | [056-dia-d-sim-walk.md](../../../adr/056-dia-d-sim-walk.md) |
| S0 módulo | `bolsa_application.dia_d_sim_walk` |
| Tests S0 | `test_dia_d_sim_walk.py` |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md) · [ADR-055](../../../adr/055-dia-d-walk-calendario-realidad-c.md) · [ADR-056](../../../adr/056-dia-d-sim-walk.md)

## Fuera de alcance

Bucle S1, métricas S2, API async S3, UI S4, Modo B S5, compare políticas S6,
LIVE, workers ON.

## Gates

- `pytest packages/py/application/tests/test_portfolio_auto_policy_saved.py`
- `pytest packages/py/application/tests/test_dia_d_sim_walk.py`
- bump → `2.11.215-beta`
