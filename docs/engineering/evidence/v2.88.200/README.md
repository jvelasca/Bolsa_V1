# Evidence pack — `v2.88.200-beta` / package `2.11.200-beta`

## Qué sella

**Fase 2 slice A** del bucle cartera AUTO: Feedback → motor (rehydrate + consume
`buy_frozen` / pesos). Cierra G2–G6 parciales de la auditoría tip `2.11.199`.

## Cambios

| Ítem | Detalle |
|------|---------|
| `rehydrate_feedback_state` | Fold determinista de eventos `applied=True` |
| `load_feedback_state` | Carga ASC desde BD + rehydrate |
| `plan_v2_tick` | Parámetros `portfolio_feedback` + `portfolio_feedback_load_failed` |
| Freeze | `is_buy_frozen` / `__portfolio__` → veto `portfolio_buy_frozen` |
| Pesos | `weight_for` → `feedback_weight_multiplier` en DecisionConfig |
| Fail-closed | carga fallida → `portfolio_auto_feedback_unavailable` |
| Worker | Rehidrata junto a la política por tick |
| API | Primera carga rehidrata (no dict vacío post-restart) |
| UI | Banner «AUTO sin política activa» si `enabled=false` |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md) enmendado (Fase 2 slice A)
- **G1 diferido:** ventas productivas no pasan por `opening_decision` + política;
  la allowlist de `sell_notional_min` no se toca en este sello

## Fuera de alcance

- Productores automáticos (vigilancia / DÍA-D → apply)
- Presupuesto día/semana, convicción, rebalanceo, optimizador ON
- Simulador multi-día comparar políticas

## Gates

- `pytest …/test_portfolio_auto_feedback.py` + `test_portfolio_auto_feedback_motor_wire.py`
- bump guard → `2.11.200-beta` (freeze `v2_87` replay `2.11.0-beta`)
