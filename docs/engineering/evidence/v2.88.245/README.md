# Evidence pack — `v2.88.245-beta` / package `2.11.245-beta`

**Fecha:** 2026-12-14  
**Ámbito:** Corrector `contract:check` de [`v2.88.244`](../v2.88.244/README.md)
+ roadmap Mode B honesty (Fases 1–4).  
**CI tip:** **ROJO citado** python mypy
([run 49414044046](https://github.com/jvelasca/Bolsa_V1/actions/runs/49414044046))
— próximo corrector **`v2.88.246`**.

## Qué cierra

1. **CI corrector:** regenera `openapi.json` / `schema.d.ts` tras
   `ResearchTrialSortParam=is_score` (`.244`).
2. **TradingCost unify:** walk fills = `REFERENCE_COSTS`; schema
   `dia-d-sim-walk-v6`; `returnBasis=net_reference_costs`.
3. **Score Mode B (sellado):** `LAB_SCORE_METHOD=trial_score_holdout_oos_v1`
   — holdout OOS `trial_score` (fallback IS) + K penalty `0.25·log(K)`;
   cache process-local.
4. **Sharpe / S3–S6:** contrato `SHARPE_RF=0` + notas residuales cupos
   (gasto al día de fill; `reserved≈0`).
5. **UI:** `labPoolTopK` en create Mode B.

## Fuera de alcance / deuda restante

### En alcance del tip `.246` (sello esperado; no de este pack)

- **Tag CI verde:** mypy `arg-type` en `dia_d_sim_lab_score.py` (tip ROJO;
  corrector esperado `.246`).
- **`trial_score_cpcv_v1`:** landed en working tree post-245 (media OOS CPCV
  ligera `cpcv_groups=4` + fallback holdout/IS + K penalty) — **no forma
  parte del sello `.245`** hasta tip `.246` / bump. Mientras, el tip
  checkouteable declara holdout OOS.

### OUT OF SCOPE para `.246` (producto residual; honesty only)

Estos ítems **siguen abiertos tras `.246`**. No implementar motores en el
sello CPCV/mypy. Ver
[`../v2.88.246/residual-out-of-scope.md`](../v2.88.246/residual-out-of-scope.md)
+ ADR-056 §«Fuera de alcance del tip `.246`».

| Residual | Nota | Next owner |
| --- | --- | --- |
| **True `TradingCost`** | Schema v6 / `net_reference_costs` unifica walk+score con `REFERENCE_COSTS`; **no** es fricción de broker real | Workstream fricción post-`.246` |
| **Cupos S3–S6 residual** | Fill-day / `reserved≈0` declarado; ≠ reserva en decisión del worker real | Paridad operacional Sim Walk ↔ AUTO |
| **Score cache process-local** | `_LAB_SCORE_CACHE` sin invalidación cross-process (OK con workers OFF) | Worker-ON / shared cache |
| ≠ LAB optimize completo | Sin grid / PBO CSCV / purge-embargo | No-goal Sim Walk |
| Worker Sim Walk ON / AUTO / LIVE | Siguen gated OFF | Ops / product gate |

## Invariantes

- Worker Sim Walk **OFF**. Workers AUTO **OFF**.
- Holdout OOS (sello) / CPCV v1 (WT unreleased) ≠ CPCV multi-fold completo
  del LAB optimize.
- Alembic head **`074`**.

## Refs

- Padre / ROJO citado [`v2.88.244`](../v2.88.244/README.md)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- [entrega auditoría](../../entrega-auditoria-externa-v2.88.245-beta-2026-12-14.md)
