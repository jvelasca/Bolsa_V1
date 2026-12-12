# Evidence pack — `v2.88.208-beta` / package `2.11.208-beta`

## Qué sella

Correctivo post-auditoría tip `2.11.205`–`2.11.207`: gates y anti
head-of-line del consumidor LAB de `pending_relab`. Workers OFF. Sin
migración (head `071_feedback_state`).

## Cambios

| Ítem | Detalle |
|------|---------|
| Q1 gates | drain solo si `enabled` + `feedbackMode=governed` |
| Q1 fase | `run_cycle_once(..., watch=False, max_phase=finalista)` |
| Q2 HoL | snapshot `pendingRelabFailures`; peek omite ids con fallos ≥ 3 |
| Q2 audit | `record_pending_relab_failure` / señal `relab_lab_failed` |
| Q5 docs | `should_emit_dia_d_*` docstring alineado con `all()` |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md)

## Fuera de alcance

- Q3 multicuenta · Q4 lock predicado · Q6 techo `risk_budget_pct`
- P2 / N6 / N7 · resto Fase 1 · Fase 3 · G1 · `InMemoryMandateMutator` PG

## Gates

- `test_portfolio_auto_feedback.py` (peek/failures/record/rehydrate)
- `test_auto_orchestrator_worker.py` (gates / FINALISTA / rotación HoL)
- bump → `2.11.208-beta`
