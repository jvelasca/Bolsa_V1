# Evidence pack — `v2.88.245-beta` / package `2.11.245-beta`

**Fecha:** 2026-12-14  
**Ámbito:** Corrector `contract:check` de [`v2.88.244`](../v2.88.244/README.md)
+ roadmap Mode B honesty (Fases 1–4).

## Qué cierra

1. **CI corrector:** regenera `openapi.json` / `schema.d.ts` tras
   `ResearchTrialSortParam=is_score` (`.244`).
2. **TradingCost unify:** walk fills = `REFERENCE_COSTS`; schema
   `dia-d-sim-walk-v6`; `returnBasis=net_reference_costs`.
3. **Score Mode B:** holdout OOS `trial_score` (fallback IS) + K penalty
   `0.25·log(K)`; cache process-local.
4. **Sharpe / S3–S6:** contrato `SHARPE_RF=0` + notas residuales cupos.
5. **UI:** `labPoolTopK` en create Mode B.

## Invariantes

- Worker Sim Walk **OFF**. Workers AUTO **OFF**.
- Holdout OOS ≠ CPCV multi-fold completo (purge/embargo/PBO = LAB optimize).
- Alembic head **`074`**.

## Refs

- Padre / ROJO citado [`v2.88.244`](../v2.88.244/README.md)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
