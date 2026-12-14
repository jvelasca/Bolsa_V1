# Evidence pack — `v2.88.244-beta` / package `2.11.244-beta`

**Fecha:** 2026-12-14  
**Ámbito:** Cierre observaciones del review provisional de `v2.88.243-beta`
(lab pool Mode B). Padre tip PASS [`v2.88.243`](../v2.88.243/README.md)
(certify [49353403496](https://github.com/jvelasca/Bolsa_V1/actions/runs/49353403496)).

## Qué cierra

1. **Obs 1 — `labPoolSource` forgeable:** espejo `barsSource` (2.11.229).
   Normalize rechaza/estampa `client_lab_candidates`; `research_trials_top_k`
   solo vía `execution_lab_pool_source` / worker. Skip multi-client fuerza CLIENT.
2. **Obs 2 — Top-K por `is_score`:** `list_trials(sort="is_score")` + NULLS LAST;
   worker/builder pasan `sort="is_score"`; buffer `top_k*3`.
3. **Obs 3 — Sesgo de selección:** notas server + copy UI (membresía ledger ≠
   CPCV/OOS selection quality).
4. **Obs 4 — Pool fijo a t0:** documentado (server notes + UI body B).
5. **Obs 5 — Código duplicado:** `resolve_mode_b_lab_pool` una sola rama.
6. **Obs 6 — Fallback sin competencia:** result `labPoolSource` + banner UI.
7. **Obs 7 — Rendimiento (NOTE ONLY):** consulta secuencial + rescoring sin
   caché. Aceptable con worker OFF.
8. **Obs 8 — Digest:** `canonical` cubre `executableId`, `strategyVersion` y
   `paramsHash` (subset estable del executable).

## Fuera de alcance (roadmap post-244)

- Unificar TradingCost / comisiones entre walk y score LAB.
- CPCV/OOS como score Mode B + penalización por K.
- Sharpe rf + caps S3–S6 residual.
- UI `labPoolTopK` + cache rescoring (si worker ON).

## Invariantes

- Worker Sim Walk **OFF** por defecto. Workers AUTO **OFF**.
- DINERO VIRTUAL · cero writes PG de feedback en el walk.
- Score semanal = `trial_score` PIT in-sample ≠ CPCV/OOS (hasta Fase 2).
- Alembic head **`074_dia_d_sim_runs`**.

## Gates locales (pre-sello)

```
uv run ruff check packages/py apps/api-python --config pyproject.toml
uv run pytest packages/py/application/tests/test_dia_d_sim_lab_pool.py \
  packages/py/application/tests/test_dia_d_sim_mode_b_s51.py \
  apps/api-python/tests/test_dia_d_sim_run_worker.py \
  apps/api-python/tests/test_dia_d_bump_guard.py -q
pnpm --filter @bolsa/web exec vitest run src/features/auto-sim-walk
pnpm window:freeze
```

## Refs

- Padre [`v2.88.243`](../v2.88.243/README.md)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- Anti-spoof barsSource: [`v2.88.229`](../v2.88.229/README.md)
- [entrega auditoría](../../entrega-auditoria-externa-v2.88.244-beta-2026-12-14.md)
