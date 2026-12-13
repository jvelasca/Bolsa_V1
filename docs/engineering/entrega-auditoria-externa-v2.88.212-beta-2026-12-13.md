# Entrega para auditoría externa — `v2.88.212-beta`

> **Objeto:** tag `v2.88.212-beta` · package `2.11.212-beta`.
> **Naturaleza:** certificar pesos Fase 1 (multiplicador) + clip rehydrate.

## Checkout

```bash
git fetch --tags && git checkout v2.88.212-beta
```

## Índice

- [`evidence/v2.88.212/README.md`](./evidence/v2.88.212/README.md)
- CHANGELOG §`2.11.212-beta`
- ADR-054
- [`respuesta-auditor-fase1-decisiones-2026-12-13.md`](./respuesta-auditor-fase1-decisiones-2026-12-13.md)

## Decisiones de producto vigentes

1. Presupuesto día + semana EUR fijos; al techo → solo no BUY nuevos.
2. Pesos = multiplicador sizing BUY (0.25–1.5); **sin** target-% / ventas forzadas.
3. Simulación Fase 3: cualquier política guardada + promover a activa.
4. Prioridad: Fase 1 (cupos + sizing) antes que Fase 3.

## Certifica

1. Peso > 1 escala notional BUY al alza (techo € holgado); peso < 1 lo reduce.
2. Applies repetidos `dia_d_*` tocan suelo 0.25 y techo 1.5.
3. Snapshot/rehydrate con multiplicador fuera de banda → clip fail-closed.
4. Roadmap Fase 1: pesos cerrados; rebalanceo/optimizador **fuera** de Fase 1.

## No certifica

Fase 3, S3–S6, rebalanceo target-%, optimizador ON, rentabilidad, LIVE, workers ON.

## Publicación

| Tag | `v2.88.212-beta` |
| Release | (pegar URL tras publicar) |
