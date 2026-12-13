# Evidence pack — `v2.88.221-beta` / package `2.11.221-beta`

## Qué sella

Corrector del tip `v2.88.220` (CI casi verde: `dr-verify`/`lifecycle-pg`/`frontend`
OK; `python` mypy + `playwright mock` rojos).

1. **mypy:** narrowing Mapping/`None` en walk/verification/feedback; `date` en
   `resolve_as_of`; casts lifecycle / sector / sample gates.
2. **mock E2E:** floor ancho cockpit tablet ≥220 (medido ~225); estrellas
   estudio diario `★★★★☆` (vocabulario compartido).

Workers OFF. Head Alembic `073`. Sin API S3.

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- Padre: [`v2.88.220`](../v2.88.220/README.md) · S2.1 [`v2.88.219`](../v2.88.219/README.md)

## Gates

- `uv run mypy packages/py/... apps/api-python/src --follow-imports=silent`
- bump → `2.11.221-beta`

## Release tag CI

Citar `certify` cuando el tag `v2.88.221-beta` esté en verde.
