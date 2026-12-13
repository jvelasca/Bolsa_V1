# Entrega para auditoría externa — `v2.88.213-beta`

> **Objeto:** tag `v2.88.213-beta` · package `2.11.213-beta`.
> **Naturaleza:** Fase 3 esqueleto (saved policies + promote + simulate).

## Checkout

```bash
git fetch --tags && git checkout v2.88.213-beta
```

## Índice

- [`evidence/v2.88.213/README.md`](./evidence/v2.88.213/README.md)
- CHANGELOG §`2.11.213-beta`
- ADR-054 · Alembic `073_pap_policy_saved`

## Decisiones de producto vigentes

1. Presupuesto día + semana EUR; al techo → solo no BUY.
2. Pesos = multiplicador sizing (sin target-%).
3. Simulación sobre cualquier política guardada + promover a activa.
4. Fase 1 antes que Fase 3 (cumplido en tip).

## Certifica

1. CRUD de políticas guardadas por cuenta (tabla distinta de la activa).
2. `promote` escribe la política activa y bumpa `version`.
3. `simulate` corre `plan_v2_tick` hermético; enabled vs disabled cambia
   aprobaciones; **no** muta la fila activa.

## No certifica

UI análisis, sim multi-día rica, S3–S6, rebalanceo, LIVE, workers ON.

## Publicación

| Tag | `v2.88.213-beta` |
| Release | (pegar URL tras publicar) |
