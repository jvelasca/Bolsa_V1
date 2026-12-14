# Evidence pack — `v2.88.237-beta` / package `2.11.237-beta`

**Fecha:** 2026-12-14  
**Ámbito:** corrector del rojo de `v2.88.236-beta`
([run 49249874929](https://github.com/jvelasca/Bolsa_V1/actions/runs/49249874929)).
Ruff/Import-linter/Mypy del `.236` ya verdes; falla Pytest.

## Qué cierra

1. **`test_scan_job_redis_push_and_pop`:** mock `aclose` → `close` alineado con
   el cambio de producción (paridad stubs Redis / mypy).

## Invariantes

- Semántica S5.1 intacta. Sin migración (head `074`). Workers OFF. Mode A only.

## Gates locales (pre-sello)

```
pnpm lint:py → All checks passed
pnpm types:py → Success: no issues found in 643 source files
uv run pytest packages/py/infrastructure/tests/test_scan_job_redis.py → 2 passed
```

## Sucesor

Honesty S5.1 + Redis canónico: [`v2.88.238`](../v2.88.238/README.md).

## Refs

- Padre [`v2.88.236`](../v2.88.236/README.md) (ROJO citado)
- CHANGELOG `2.11.237-beta` · [ADR-056](../../../adr/056-dia-d-sim-walk.md)
