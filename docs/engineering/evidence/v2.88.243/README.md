# Evidence pack — `v2.88.243-beta` / package `2.11.243-beta`

**Fecha:** 2026-12-14  
**Ámbito:** Workstream A (pool Mode B multi-candidato) + Workstream B
(obs cert 2–7 + resume poll + E2E S6). Padre tip
[`v2.88.242`](../v2.88.242/README.md).

## Qué cierra

### Workstream A — pool Mode B real

1. Builder `dia_d_sim_lab_pool.py`: top-K `research_trials` por símbolo
   (default 5, hard max 10), conversión fail-closed → `SimLabCandidate`.
2. Worker adjunta el pool server-side cuando Mode B no trae multi-candidatos.
3. Fallback N=1 (`executables`) solo como último recurso, con honesty
   explícita de singleton / eligibility filter.
4. API: `labPoolTopK` + opcional `labCandidates` en create DTO.
5. ADR-056 + copy UI: competencia cuando N>1; score sigue ≠ CPCV/OOS.

### Workstream B — obs 2–7 + abiertos accionables

1. **Obs 2 — scoreFailures:** dedupe `(symbol, strategyDefinitionId, reason)` +
   tope `SCORE_FAILURES_MAX=100`; notas `scoreFailuresTotal` /
   `scoreFailuresTruncated`.
2. **Obs 3 — rescoring cost (NOTE ONLY):** rescore PIT por frontera ISO **sin
   caché**. Aceptable con worker OFF; medir/cachear antes de Mode B pesado.
3. **Obs 4 — policy POST:** tras `sanitize_policy_knobs`, `policy_from_dict`
   con cuenta placeholder falla cerrado en tipos/rangos.
4. **Obs 5 — worker fencing:** `set_progress` / `touch_heartbeat` → `False`
   cancela el watcher (`cancel_event`).
5. **Obs 6 — expected_attempt:** `_attempt_fencing_ok` / `complete` / `fail` /
   `mark_cancelled` exigen `int` (sin bypass `None`).
6. **Obs 7 — pre-tag typecheck:** checklist local incluye
   `pnpm --filter @bolsa/shared typecheck` y
   `pnpm --filter @bolsa/web typecheck`.
7. **Resume poll UI:** botón Reanudar resetea timestamps de poll.
8. **E2E S6:** vitest promote → `armed=false` / `enabled=false`.

## Verify-only (sin rewrite)

- **decisionContrast:** bloque UI en `SimWalkDetail` — verificado.
- **SimWalkPlayer play/pause:** `sim-walk-player-play` — verificado.

## Invariantes

- Worker Sim Walk **OFF** por defecto. Workers AUTO **OFF**.
- DINERO VIRTUAL · cero writes PG de feedback en el walk.
- Score semanal = `trial_score` PIT in-sample ≠ CPCV/OOS.
- CPCV/TradingCost/Sharpe-caps = deuda declarada (no producto este ciclo).

## Gates locales (pre-sello)

```
uv run ruff check packages/py apps/api-python --config pyproject.toml
uv run mypy … --follow-imports=silent
uv run pytest <comando job python offline del release-tag-ci>
pnpm --filter @bolsa/shared typecheck
pnpm --filter @bolsa/web typecheck
pnpm --filter @bolsa/web exec vitest run src/features/auto-sim-walk
```

## Deuda conocida (fuera / no-goal etapa)

- Cache `(binding, as_of)` de scores Mode B (perf) — Obs 3.
- CPCV/OOS como productor de calidad de selección.
- TradingCost / comisiones / edge real; Sharpe rf=0 + caps S3–S6 (contrato).
- Worker ON en prod (sigue documentado OFF).
- UI opcional: exponer `labPoolTopK` en el formulario de create.

## Refs

- Padre [`v2.88.242`](../v2.88.242/README.md)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
