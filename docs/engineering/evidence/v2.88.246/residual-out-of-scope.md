# Residual Mode B — OUT OF SCOPE for `v2.88.246`

**Fecha:** 2026-12-15  
**Ámbito:** documentación + honesty surfaces only.  
**No** forma el cuerpo del sello `.246` (ese tip = mypy corrector +
`trial_score_cpcv_v1` / K penalty; lo sella otro agente).  
**Padre honesty:** [`../v2.88.245/README.md`](../v2.88.245/README.md) ·
[ADR-056](../../../adr/056-dia-d-sim-walk.md).

## Qué sí puede declarar `.246` (sin confundir con residual)

- Score Mode B: `LAB_SCORE_METHOD=trial_score_cpcv_v1` (CPCV mean OOS
  `cpcv_groups=4` cuando hay barras; fallback holdout OOS / IS) + selection
  **K penalty** `0.25·log(K)` si pool `N>1`.
- Walk/score fricción alineada: `REFERENCE_COSTS` · schema
  `dia-d-sim-walk-v6` · `returnBasis=net_reference_costs` (cerrado en `.245`).
- Esto **≠** LAB optimize CPCV/PBO completo (grid / PBO CSCV / purge-embargo).

## OUT OF SCOPE for `.246` (producto follow-on)

| # | Residual | Honestidad actual | Next owner |
| --- | --- | --- | --- |
| 1 | **True `TradingCost`** beyond `REFERENCE_COSTS` | `net_reference_costs` declara commission+slippage+spread de referencia; **no** modelo de broker | Workstream fricción / costs post-`.246` — no reescribir walk en el sello CPCV |
| 2 | **Cupos S3–S6 residual** / operational parity | Gasto al **día de fill**; `reserved_buy_notional≈0` (pending BUY liquida al open D+1). Distinto del worker real que reserva en la **decisión** | Workstream paridad Sim Walk ↔ worker AUTO (cupos en decide-day) |
| 3 | **Worker-ON process-local score cache** | `_LAB_SCORE_CACHE` process-local; sin invalidación cross-process. Aceptable mientras `DIA_D_SIM_RUN_WORKER_ENABLED=false` y workers AUTO OFF | Workstream worker-ON: shared/cross-process cache + invalidation |
| 4 | LAB optimize completo | Declarado no-goal ADR-056 | Fuera de Sim Walk |
| 5 | Worker Sim Walk ON / AUTO / LIVE | Gates OFF | Ops / product |

## Honesty UI / artefacto (mínimo)

Copy Mode B (`sim-walk-honesty.ts`) y notas de artefacto deben mencionar
`trial_score_cpcv_v1` + K penalty y el caveat `REFERENCE_COSTS` (no
`TradingCost` de broker), sin presentar el residual #1–#3 como cerrado.

## Refs

- [ADR-056 — Fuera de alcance `.246`](../../../adr/056-dia-d-sim-walk.md)
- [Evidence `.245` deuda](../v2.88.245/README.md)
- UI: `apps/web/src/features/auto-sim-walk/sim-walk-honesty.ts`
