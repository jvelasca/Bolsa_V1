# Evidence pack — `v2.88.212-beta` / package `2.11.212-beta`

## Qué sella

Certificación Fase 1 **pesos = multiplicador de sizing** (banda 0.25–1.5):
clip en snapshot/rehydrate/consume; tests weight-up + suelo/techo.
Retira rebalanceo activo / optimizador del roadmap Fase 1. Workers OFF.
Head Alembic `072`.

## Cambios

| Ítem | Detalle |
|------|---------|
| Clip | `clip_feedback_weight` en `from_snapshot`, rehydrate, `weight_for`, decide |
| Tests | weight-up notional; floor/ceiling applies; snapshot envenenado |
| ADR-054 | Fase 1 pesos cerrados; sin rebalanceo/optimizador como deliverable |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md) decisiones 1–4

## Fuera de alcance

Rebalanceo target-% · optimizador ON · Fase 3 · S3–S6 · P2/N6/N7/G1 · LIVE

## Gates

- `test_portfolio_auto_feedback_motor_wire.py` (weight up/down + clip snapshot)
- `test_portfolio_auto_feedback.py` (floor/ceiling + rehydrate clip)
- bump → `2.11.212-beta`
