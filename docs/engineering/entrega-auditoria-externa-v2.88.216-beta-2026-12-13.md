# Entrega para auditoría externa — `v2.88.216-beta`

> **Objeto:** tag `v2.88.216-beta` · package `2.11.216-beta`.
> **Naturaleza:** Sim Walk S1 (Modo A + libro virtual + fill D+1) + promote
> `armed=false`. Sin workers ON. Sin migración.

```bash
git fetch --tags && git checkout v2.88.216-beta
```

## Lectura

- [`evidence/v2.88.216/README.md`](./evidence/v2.88.216/README.md)
- CHANGELOG §`2.11.216-beta`
- [ADR-056](../adr/056-dia-d-sim-walk.md)

## Checklist del auditor (orden pedido)

1. Paridad con `plan_v2_tick`
2. No-lookahead a nivel de decisión
3. Fill en apertura D+1 (no al cierre de D)
4. Aislamiento: cero escrituras operativas
5. Hash con `code_version` inyectada

## Gates locales

```bash
pytest packages/py/application/tests/test_dia_d_sim_walk.py
pytest packages/py/application/tests/test_portfolio_auto_policy_saved.py
pnpm --filter @bolsa/web contract:check
```

| Campo | Valor |
|-------|-------|
| Tag | `v2.88.216-beta` |
| Package | `2.11.216-beta` |
| Alembic | head `073` (sin migración) |
| Release tag CI | citar job `certify` cuando esté en verde |
