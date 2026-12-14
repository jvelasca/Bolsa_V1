# Evidence pack — `v2.88.241-beta` / package `2.11.241-beta`

**Fecha:** 2026-12-14  
**Ámbito:** cierre ADR-056 (S5.2 Mode B producto + S6 compare/promote +
deuda fencing/policy/honesty). Padre PASS
[`v2.88.240`](../v2.88.240/README.md) (certify
[49323724066](https://github.com/jvelasca/Bolsa_V1/actions/runs/49323724066)).

## Qué cierra

1. **S5.2 Mode B:** `normalize` acepta A/B; pack/worker
   `execute_sim_walk_pack` → `run_mode_b` con pool desde executables,
   `rescore_on_rebind`, `scoreFailures`, notes cash/REFERENCE_COSTS ≠ CPCV.
   UI selector A/B + banner walk-forward + copy score ≠ OOS.
2. **S6:** compare side-by-side (solo lectura); promote saved→activa con
   doble confirmación; promote sigue `armed=false` / `enabled=false`.
3. **Deuda:** fencing `set_progress`/`touch_heartbeat` con
   `expected_attempt`; `sanitize_policy_knobs` en POST; UI
   decisionContrast + play/pause; honesty Sharpe rf=0 /
   `returnBasis=gross_slippage_bps_only` (TradingCost = no-goal etapa).

## Invariantes

- Worker Sim Walk **OFF** por defecto. Workers AUTO **OFF**.
- Sin migración (head `074`). Schema `dia-d-sim-walk-v5`.
- DINERO VIRTUAL · cero writes PG de feedback en el walk.
- Score LAB = trial_score in-sample PIT (≠ CPCV prod).
- Cupos ADR-054 contractuales: fuera de este sello (nota).

## Gates locales (pre-sello)

```
uv run ruff check packages/py apps/api-python --config pyproject.toml
→ All checks passed
uv run mypy … --follow-imports=silent
→ Success: no issues found in 644 source files
uv run pytest <comando job python offline del release-tag-ci>
→ 7310 passed, 1 skipped
  (Windows: --ignore test_vectorbt_optuna.py)
pnpm --filter @bolsa/web exec vitest run src/features/auto-sim-walk
→ 14 passed
```

## Deuda conocida (fuera / no-goal etapa)

- CPCV/LAB semanal de producción (sustituir trial_score).
- `TradingCost` completo en métricas sim (return_basis declarado).
- Cupos ADR-054 FIFO/`TradingCost` reservation.
- Cache `(binding, as_of)` de scores (perf).
- Worker ON en prod (sigue documentado OFF).

## Refs

- Padre PASS [`v2.88.240`](../v2.88.240/README.md)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- CHANGELOG `2.11.241-beta`
