# Evidence pack — `v2.88.198-beta` / package `2.11.198-beta`

## Qué sella

Walker DÍA-D calendario **T0→D0,D1,…** con contraste **realidad C**:

1. **Planificado** — artefacto `dia-d-auto` del día (si existe).
2. **Mercado** — OHLCV 1d / buy&hold del watch desde T0.
3. **Libro AUTO** — fills/P&L durables vs contrafactual B&H desde T0.

## Superficie

| Pieza | Ruta |
|-------|------|
| Puro | `packages/py/application/.../dia_d_walk.py` |
| API | `GET /api/auto/dia-d-walk`, `GET /api/auto/dia-d-walk/step` |
| UI | Monitor AUTO `mode=walk` · `DiaDWalkPanel` |

## Premisas

- DINERO VIRTUAL · advisory · workers AUTO OFF por defecto
  ([PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md) · [ADR-055](../../../adr/055-dia-d-walk-calendario-realidad-c.md)).
- Decisión de contraste del propietario: **realidad C** (mercado + libro AUTO).
- Read-only: no escribe BD ni encola replay.
- Huecos → `available=false` / `null` + motivo; nunca `0` de relleno.

## Gates locales

- `pytest packages/py/application/tests/test_dia_d_walk.py`
- `pytest apps/api-python/tests/test_auto_dia_d_walk_route.py`
- `pnpm --filter @bolsa/web contract:gen` + `contract:check`
- bump guard → `2.11.198-beta` (freeze `v2_87` replay `2.11.0-beta`)
