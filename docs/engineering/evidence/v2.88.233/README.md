# Evidence pack — `v2.88.233-beta` / package `2.11.233-beta`

**Fecha:** 2026-12-14  
**Ámbito:** Sim Walk **S5.0** — esqueleto headless Modo B (rebind semanal stub +
feedback in-memory). Padre **S4.2** [`v2.88.232`](../v2.88.232/README.md).

## Qué cierra

1. **`run_mode_b`:** honesty `walk-forward`; Mode A intacto (`hindsight`,
   `portfolioFeedback=null`).
2. **Rebind stub semanal:** `RebindingExecutableSimSignalProvider` +
   `apply_weekly_rebind_stub` en frontera ISO; fail-closed si `asOf > D`.
3. **Feedback cerrado mínimo:** `PortfolioFeedbackState` in-memory →
   `plan_v2_tick`; artefacto con `portfolioFeedback` no null; cero writes PG.
4. **Determinismo:** `rebindDigest` en hash/extra y notas del artefacto.
5. **Producto cerrado:** `normalize` sigue rechazando `mode=B`; UI/API Mode A;
   worker Mode A; workers OFF; sin migración.

## Invariantes

- Dinero VIRTUAL · cero writes a política activa / libro durable / feedback PG.
- Rebind declarado como **STUB** (no mide calidad de selección LAB).
- Alembic head `074_dia_d_sim_runs`.
- Schema `dia-d-sim-walk-v5`.

## Gates locales (pre-sello)

```
pytest tests/test_dia_d_sim_mode_b_s50.py tests/test_dia_d_sim_walk.py
→ 33 passed

pytest test_normalize_rejects_mode_b
→ passed (API sigue Mode A only)
```

## CI del tag (certify)

Release tag CI
[run 49237380576](https://github.com/jvelasca/Bolsa_V1/actions/runs/49237380576)
(`push` `40e68618`, tag `v2.88.233-beta`): **Success**.

- Corrector incluido: BOM UTF-8 en `package.json`/scripts + ruff UP037/I001
  (`36b24ae2`). Primer intento del tag [49236387358](https://github.com/jvelasca/Bolsa_V1/actions/runs/49236387358) rojo por BOM.

## Deuda conocida (S5.1+)

- LAB real / `select_top3` / `auto_adopt` en el hook semanal.
- API+UI `mode=B` + banner walk-forward.
- Round-trip virtual → veredicto DÍA-D → `apply_feedback_signal` completo.
- decisionContrast UI, play/pausa, S6.

## Refs

- Padre S4.2 [`v2.88.232`](../v2.88.232/README.md)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- CHANGELOG `2.11.233-beta`
