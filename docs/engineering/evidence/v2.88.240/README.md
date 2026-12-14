# Evidence pack — `v2.88.240-beta` / package `2.11.240-beta`

**Fecha:** 2026-12-14  
**Ámbito:** cierra obs. 1 del PASS
[`v2.88.238`](../v2.88.238/README.md) / tip
[`v2.88.239`](../v2.88.239/README.md) (certify
[49314413235](https://github.com/jvelasca/Bolsa_V1/actions/runs/49314413235)):
productor headless de `SimLabCandidate.score` sobre barras PIT + obs.
bajas closed-loop ya en `79251503`. Corrector mypy `raw_bars: Sequence[Any]`.

## Qué cierra

1. **Productor PIT:** `build_sim_lab_candidates_scored_on_pit_bars`
   (`dia_d_sim_lab_score`) puntúa cada candidato con
   `_simulate_rules_strategy` + `REFERENCE_COSTS` sobre
   `clamp_bars_as_of(..., as_of)` (sin look-ahead). Fail-closed →
   `score=None`. `binding.edge` no rankea ni rellena.
2. **Closed-loop obs. bajas:** reset evidencia solo del veredicto
   aplicado tras reweight; lote sin sid → fila `skipped`/`no_strategy_id`;
   `ClosedLoopVerdict` tipado `Literal`; `feedbackActions` aditivo en
   resultado API.
3. **Mypy:** anotación `raw_bars: Sequence[Any]` (evita assignment
   `tuple[()]` → `Sequence`).

## Invariantes

- El builder **solo se usa en tests** hoy; `run_mode_b` no auto-rellena
  `lab_candidates`. Mode B con pool vacío sigue sin seleccionar (S5.2).
- Score = backtest in-sample hasta D (`trial_score` ≠ CPCV / OOS).
- API/UI Mode A only. Worker Sim Walk **OFF**. Workers AUTO **OFF**.
- Sin migración (head `074`). Schema `dia-d-sim-walk-v5`.
- DINERO VIRTUAL · cero writes PG de feedback/política.

## Gates locales (pre-sello)

```
uv run ruff check packages/py apps/api-python --config pyproject.toml
→ All checks passed
uv run mypy packages/py/domain/src packages/py/market/src
  packages/py/infrastructure/src packages/py/application/src
  apps/api-python/src --follow-imports=silent
→ Success: no issues found in 644 source files
uv run pytest <comando job python offline del release-tag-ci>
→ 7301 passed, 1 skipped
  (local Windows: --ignore test_vectorbt_optuna.py por WDAC/llvmlite;
   lint-imports bloqueado local por WDAC — lo certifica CI Linux)
```

## Deuda conocida (fuera de este sello)

- Cablear builder a pack/API Mode B; pool por símbolo (S5.2).
- API+UI `mode=B` + banner walk-forward (S5.2).
- Score in-sample: no presentar en UI Mode B como calidad de selección.
- `scoreFailures` en artefacto; cache `(binding, as_of)`;
  `initial_cash`/`REFERENCE_COSTS` en digest o notas.
- S6 compare/promote; cupos S3–S6; `TradingCost`; fencing
  `set_progress` / `touch_heartbeat`; sanear `policy` del POST; Sharpe rf=0.

## Refs

- Padre PASS [`v2.88.239`](../v2.88.239/README.md)
- Funcional `79251503`
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- CHANGELOG `2.11.240-beta`
