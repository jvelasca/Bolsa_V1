# Evidence pack — `v2.88.213-beta` / package `2.11.213-beta`

## Qué sella

Fase 3 esqueleto: políticas AUTO guardadas + promote a activa + simulate
hermético (sin mutar activa). Migración `073_pap_policy_saved`. Workers OFF.

## Cambios

| Ítem | Detalle |
|------|---------|
| Store | `portfolio_auto_policy_saved` + InMemory/Postgres |
| API | CRUD `/saved`, `promote`, `simulate` |
| Sim | `plan_v2_tick` + `InMemoryPortfolioAutoPolicyStore` |
| Tests | promote bump version; enabled vs disabled; active intacta |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md) decisión 3

## Fuera de alcance

UI compare · sim multi-día rica · feedback sim→activa · S3–S6 · LIVE · workers ON

## Gates

- `test_portfolio_auto_policy_saved.py`
- bump → `2.11.213-beta` · Alembic head `073`
