# Evidence pack — `v2.88.238-beta` / package `2.11.238-beta`

**Fecha:** 2026-12-14  
**Ámbito:** honesty S5.1 (hallazgos 2–3 del veredicto `.234`) + tipado Redis
canónico (`aclose`, sin `types-redis`). Padre tip docs
[`v2.88.237`](../v2.88.237/README.md) (PASS CI Redis corrector).

## Qué cierra

1. **Ranking LAB por score:** `ScoreOnPitBarsReselector` (`score-on-pit-bars-v2`)
   rankea solo por `SimLabCandidate.score`; sin score → no elegible
   (fail-closed). Eliminado fallback `binding.edge` y sesgo
   `edge × (1 + retorno barras)`. Honesty notes: `LAB PIT scores (≠ CPCV)`.
2. **Evidencia acumulada de feedback:** contador walk-local por
   `strategy_definition_id` en `_apply_closed_loop_on_sell`;
   `evidence_count=<acumulado>` (nunca literal `3`). `_MIN_EVIDENCE=3` ⇒ un
   solo round-trip **no** reweight.
3. **Redis tipado:** quita `types-redis`; restaura `aclose()` en health /
   heartbeat / `scan_job_redis`; `Redis.from_url` tipado sin dual ignore;
   sync `RedisFeatureCache.close()` intacto.

## Invariantes

- API/UI siguen Mode A only (sin exposición Mode B).
- Worker Sim Walk **OFF**. Workers AUTO **OFF**.
- Sin migración (head `074`). Schema `dia-d-sim-walk-v5`.
- DINERO VIRTUAL · cero writes PG de feedback/política.

## Gates locales (pre-sello)

```
pnpm lint:py → All checks passed
pnpm types:py → Success: no issues found in 643 source files
uv run pytest packages/py/infrastructure/tests/test_scan_job_redis.py
             packages/py/application/tests/test_dia_d_sim_mode_b_s51.py
             packages/py/application/tests/test_dia_d_sim_mode_b_s50.py
→ 17 passed
```

## Hijo

Obs. 2–3 del PASS de este sello (evidencia por veredicto; sid vacío; digest
test) → [`v2.88.239`](../v2.88.239/README.md).

## Deuda conocida (fuera de este sello)

- CPCV/LAB completo de producción por semana (S5.2+).
- API+UI `mode=B` + banner walk-forward (S5.2).
- Play/pausa, `decisionContrast` UI, cupos S3–S6, `TradingCost`, fencing
  `set_progress` / `touch_heartbeat`.
- Productor real de `SimLabCandidate.score` (sigue abierto tras `.239`).

## Refs

- Padre tip [`v2.88.237`](../v2.88.237/README.md)
- Producto S5.1 [`v2.88.234`](../v2.88.234/README.md) (hallazgos 2–3)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- CHANGELOG `2.11.238-beta`
