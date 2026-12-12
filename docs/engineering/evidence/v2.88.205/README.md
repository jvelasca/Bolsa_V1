# Evidence pack — `v2.88.205-beta` / package `2.11.205-beta`

## Qué sella

**Fase 2b** (ADR-054): productores automáticos vigilancia / DÍA-D / self-eval →
`apply_feedback_signal` + persist (`070`/`071`). No activa workers ON. Sin
migración (head `071_feedback_state`).

## Cambios

| Ítem | Detalle |
|------|---------|
| Kernel 2b | `emit_feedback_for_account`, predicados de transición, mapper DÍA-D, `apply_dia_d_artifact_feedback` |
| Self-eval | `_v2_maybe_self_eval_feedback` en `auto_simulation_worker` (Adaptive pause/reactivate) |
| Vigilancia | `_maybe_emit_vigilance_degraded` en `auto_orchestrator_worker` (`pending_relab` + TOP opcional) |
| DÍA-D | post-write `v2_90` → reweight; opt-out `--no-portfolio-feedback` / `DIA_D_PORTFOLIO_FEEDBACK=0` |
| Idempotencia | `pending_relab` también en advisory; weights/freeze gates; advisory self-eval set en proceso |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md) enmendado (§3e)

## Fuera de alcance

- P2 (TTL / quién / motivo estructurado del hold)
- P3 (test head global Alembic)
- N6 / N7
- Fase 1 (presupuesto / pesos / rebalanceo)
- Fase 3 (simulador multi-día)
- Consumidor LAB de `pending_relab`
- Productores cash/gross freeze (sigue autolift)
- G1 allowlist stops

## Gates (medidos pre-tag 2026-12-12)

- `test_portfolio_auto_feedback.py` + worker_m2 + v2_90 seam + orchestrator_worker + bump_guard → **147 passed**
- `test_portfolio_auto_feedback_motor_wire.py` → **9 passed**
- Total focalizado → **156 passed**
- bump guard → `2.11.205-beta` (freeze `v2_87` replay `2.11.0-beta`)
- Alembic head → `071_feedback_state`
- contrato HTTP: sin cambio esperado
