# Evidence pack — `v2.88.236-beta` / package `2.11.236-beta`

**Fecha:** 2026-12-14  
**Estado del tag:** **ROJO citado** — Release tag CI
[49249874929](https://github.com/jvelasca/Bolsa_V1/actions/runs/49249874929)
pasó Ruff/Import-linter/Mypy y falló Pytest (`aclose` mock). Corrector:
[`v2.88.237`](../v2.88.237/README.md).

**Ámbito:** corrector del rojo de `v2.88.235-beta`
([run 49246059269](https://github.com/jvelasca/Bolsa_V1/actions/runs/49246059269)).
Ruff del `.235` ya verde; falla Mypy CI en `from_url`.

## Qué cierra

1. **Mypy CI↔local:** `redis.from_url` / `aioredis.from_url` — en CI
   (`types-redis`) es `no-untyped-call`; en local tipado ⇒ ignore muerto.
   Restore `# type: ignore[no-untyped-call,unused-ignore]` en
   `scan_job_redis.py` y `redis_feature_cache.py`.
2. Hereda del `.235`: F401 S5.1, tipado `honesty_notes`, `close()` vs
   `aclose()`.

## Invariantes

- Semántica S5.1 sin cambio de producto.
- Sin migración (head `074`). Workers OFF. API/UI Mode A only.

## Gates locales (pre-sello)

```
pnpm lint:py
→ All checks passed

pnpm types:py
→ Success: no issues found in 643 source files
```

## Refs

- Padre corrector [`v2.88.235`](../v2.88.235/README.md) (ROJO citado)
- Producto S5.1 [`v2.88.234`](../v2.88.234/README.md) (ROJO citado)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- CHANGELOG `2.11.236-beta`
