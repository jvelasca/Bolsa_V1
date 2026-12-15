# Evidence pack — `v2.88.247-beta` / package `2.11.247-beta`

**Fecha:** 2026-12-15  
**Ámbito:** corrector CI python **ruff I001** sobre
[`v2.88.246`](../v2.88.246/README.md) (Release 246 ROJO en paso Ruff —
blank-line / isort entre `bolsa_analytics` y `bolsa_application`).  
**Producto CPCV / mypy:** sin cambio de semántica; el contenido Mode B
`trial_score_cpcv_v1` sigue documentado en el pack padre `.246`.

## Qué cierra

1. **Ruff I001:** `ruff check --fix` en
   `dia_d_sim_lab_score.py`, `dia_d_sim_walk.py`,
   `test_dia_d_sim_lab_score.py` — orden/sección de imports first-party
   alineado con `uv run ruff` + `pyproject.toml` del CI.

## Fuera de alcance

- Sin cambio de score Mode B / CPCV / mypy narrowing (ya sellados en `.246`).
- Residual OUT OF SCOPE de `.246` (TradingCost «true», cupos S3–S6,
  worker-ON / cache cross-process) — ver
  [`../v2.88.246/residual-out-of-scope.md`](../v2.88.246/residual-out-of-scope.md).

## Invariantes

- Semántica `.246` intacta (mypy `pool_k` + `trial_score_cpcv_v1`).
- Worker Sim Walk **OFF**. Workers AUTO **OFF**.
- Alembic head **`074`**. DINERO VIRTUAL.

## Refs

- Padre / ROJO citado [`v2.88.246`](../v2.88.246/README.md) (CPCV + mypy)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- [entrega auditoría](../../entrega-auditoria-externa-v2.88.247-beta-2026-12-15.md)
