# Evidence pack — `v2.88.246-beta` / package `2.11.246-beta`

**Fecha:** 2026-12-15  
**Ámbito:** Corrector mypy de [`v2.88.245`](../v2.88.245/README.md)
+ landing Mode B score `trial_score_cpcv_v1` (multi-fold ligero) + sync docs.  
**Padre CI:** **ROJO citado** python mypy
([run 49414044046](https://github.com/jvelasca/Bolsa_V1/actions/runs/49414044046)).

## Qué cierra

1. **mypy corrector:** narrow `pool_k: int | None` antes de
   `apply_selection_k_penalty` / `int(pool_k)` en `dia_d_sim_lab_score.py`
   (cierra `arg-type` del tip `.245`).
2. **Score Mode B CURRENT:** `LAB_SCORE_METHOD=trial_score_cpcv_v1` —
   media OOS de paths CPCV ligeros (`cpcv_groups=4`) + fallback holdout OOS /
   IS + K penalty `0.25·log(K)`; helpers CPCV en `dia_d_sim_walk` + tests.
3. **Docs sync:** evidence/entrega `.245` (honesty + ROJO citado) + tip ADR-056
   / CURRENT_SYSTEM al sello `.246`.

## Fuera de alcance / deuda residual

**OUT OF SCOPE for `.246`** (este tip no implementa motores de fricción/cupos/
cache). Stamp + next owners:
[`residual-out-of-scope.md`](./residual-out-of-scope.md).

- **TradingCost «true»** más allá de `REFERENCE_COSTS` (commission + slippage +
  spread de referencia) — no modelo venue/broker real ni coste dinámico.
  → next: workstream fricción post-`.246`.
- **Cupos S3–S6 operativos:** atribución al fill-day / `reserved≈0` sigue
  declarado (no alineado 1:1 con reserva en decisión del worker real).
  → next: paridad Sim Walk ↔ worker AUTO.
- **Worker Sim Walk ON** / cache de score **process-local** (sin invalidación
  cross-process) / workers AUTO.
  → next: worker-ON shared cache.
- **≠ LAB optimize completo:** sin grid search / PBO CSCV / purge-embargo del
  path LAB.
- LIVE / broker real.

## Invariantes

- **DINERO VIRTUAL** (PROJECT_PREMISES §7 / §7.5).
- Worker Sim Walk **OFF**. Workers AUTO **OFF**.
- `trial_score_cpcv_v1` ≠ CPCV/PBO completo del LAB optimize.
- Alembic head **`074`**.

## Refs

- Padre / ROJO citado [`v2.88.245`](../v2.88.245/README.md)
- [Residual OUT OF SCOPE](./residual-out-of-scope.md)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- [entrega auditoría](../../entrega-auditoria-externa-v2.88.246-beta-2026-12-15.md)
