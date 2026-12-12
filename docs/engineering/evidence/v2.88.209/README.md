# Evidence pack — `v2.88.209-beta` / package `2.11.209-beta`

## Qué sella

Correctivo post-auditoría tip `2.11.208`: R1 (clear iff `finalista`) y R2
(reset anti HoL al re-emitir vigilancia). Workers OFF. Sin migración
(head `071_feedback_state`).

## Cambios

| Ítem | Detalle |
|------|---------|
| R1 clear | `_maybe_consume_pending_relab` solo `consume` si `status=finalista` |
| R1 soft-fail | otros status / excepción → `record_pending_relab_failure` (sin clear) |
| R2 emit | `should_emit_vigilance_degraded` True si `failures ≥ N` aunque esté pendiente |
| R2 reset | apply `vigilance_degraded` + rehydrate `relab` hacen `pop` del contador |
| R3 | rehydrate: `relab` posterior a `relab_lab_failed` deja failures=0 |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md)

## Fuera de alcance

- Q3 multicuenta · Q4 lock predicado · Q6 techo `risk_budget_pct`
- P2 / N6 / N7 · resto Fase 1 · Fase 3 · G1 · `InMemoryMandateMutator` PG

## Gates

- `test_portfolio_auto_feedback.py` (emit exhausted / reset apply / rehydrate)
- `test_auto_orchestrator_worker.py` (soft-fail no clear / exhausted re-emit)
- bump → `2.11.209-beta`
