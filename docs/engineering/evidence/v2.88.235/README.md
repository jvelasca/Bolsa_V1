# Evidence pack — `v2.88.235-beta` / package `2.11.235-beta`

**Fecha:** 2026-12-14  
**Estado del tag:** **ROJO citado** — Release tag CI
[49246059269](https://github.com/jvelasca/Bolsa_V1/actions/runs/49246059269)
pasó Ruff/Import-linter y falló Mypy (`from_url` untyped en CI). Corrector:
[`v2.88.236`](../v2.88.236/README.md).

**Ámbito:** corrector del rojo de `v2.88.234-beta`
([run 49243994333](https://github.com/jvelasca/Bolsa_V1/actions/runs/49243994333)).
Producto S5.1 intacto ([`v2.88.234`](../v2.88.234/README.md)).

## Qué cierra

1. **Ruff F401:** import sin usar `PortfolioFeedbackState` en
   `test_dia_d_sim_mode_b_s51.py` (único fallo que tumba el job `python` del
   tag `.234` antes de import-linter/mypy/pytest).
2. **Mypy (no ejecutado en `.234` por Ruff):** tipado `honesty_notes` /
   `hash_extra` en `run_mode_b`; paridad stubs Redis (`from_url` tipado,
   `close()` vs `aclose()`).
3. **Higiene pre-tag:** gates locales documentados incluyen `pnpm lint:py` +
   `pnpm types:py` (regresión del checklist `.234` vs `.229`).

## Invariantes

- Semántica S5.1 sin cambio de producto.
- Sin migración (head `074`). Workers OFF. API/UI Mode A only.

## Gates locales (pre-sello)

```
pnpm lint:py
→ All checks passed

pnpm types:py
→ Success: no issues found in 643 source files

pytest test_dia_d_sim_mode_b_s51 + s50 + test_dia_d_sim_walk
     + test_normalize_rejects_mode_b
→ 42 passed
```

## Deuda conocida (fuera de este sello)

- Hallazgos 2–3 del veredicto `.234` (honestidad LAB PIT ≠ CPCV; evidencia
  acumulada en feedback) — bloqueantes antes de API/UI Mode B.
- Play/pausa, `decisionContrast`, cupos S3–S6, `TradingCost`, fencing.

## Refs

- Padre producto [`v2.88.234`](../v2.88.234/README.md) (ROJO citado)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- CHANGELOG `2.11.235-beta`
