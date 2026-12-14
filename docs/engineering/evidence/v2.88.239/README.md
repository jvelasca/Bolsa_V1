# Evidence pack — `v2.88.239-beta` / package `2.11.239-beta`

**Fecha:** 2026-12-14  
**Ámbito:** cierra observaciones 2–3 (+ digest test) del PASS
[`v2.88.238`](../v2.88.238/README.md) (certify
[49278200925](https://github.com/jvelasca/Bolsa_V1/actions/runs/49278200925)).
Producto ya en `30138217`; este sello ancla bump + expediente.

## Qué cierra

1. **Evidencia por veredicto:** `_apply_closed_loop_on_sell` acumula
   `sid → {veredicto → n}`; REFUTED y OOS_SUPPORTED no se mezclan. Umbral
   `_MIN_EVIDENCE=3` exige 3 del mismo signo.
2. **sid vacío:** sin `strategy_definition_id` no se cuenta ni se emite
   señal (no pool bajo clave `""`).
3. **Test de regresión:** `test_closed_loop_evidence_is_per_verdict_not_mixed`
   (2 wins + 1 loss → noop); skip sid; digest LAB
   `score-on-pit-bars-v2` fijado.

## Invariantes

- API/UI siguen Mode A only (sin exposición Mode B).
- Worker Sim Walk **OFF**. Workers AUTO **OFF**.
- Sin migración (head `074`). Schema `dia-d-sim-walk-v5`.
- DINERO VIRTUAL · cero writes PG de feedback/política.
- Al sello: **sin productor real de `score`** (obs. 1 del PASS `.238`).
  Post-sello en árbol: builder headless
  `build_sim_lab_candidates_scored_on_pit_bars` (`trial_score` PIT ≠ CPCV);
  aún no cableado a pack/API.

## Gates locales (pre-sello)

```
uv run ruff check packages/py apps/api-python --config pyproject.toml
→ All checks passed
uv run mypy packages/py/domain/src packages/py/market/src
  packages/py/infrastructure/src packages/py/application/src
  apps/api-python/src --follow-imports=silent
→ Success: no issues found in 643 source files
uv run pytest <comando job python offline del release-tag-ci>
→ 7295 passed, 1 skipped
  (local Windows: --ignore test_vectorbt_optuna.py por WDAC/llvmlite)
```

## Deuda conocida (fuera de este sello)

- Cablear el builder PIT a pack/API Mode B; CPCV-LAB semanal completo (S5.2+).
- API+UI `mode=B` + banner walk-forward (S5.2).
- S6 compare/promote; cupos S3–S6; `TradingCost`; fencing
  `set_progress` / `touch_heartbeat`; sanear `policy` del POST.

## Refs

- Padre PASS [`v2.88.238`](../v2.88.238/README.md)
- Fix funcional `30138217`
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- CHANGELOG `2.11.239-beta`
