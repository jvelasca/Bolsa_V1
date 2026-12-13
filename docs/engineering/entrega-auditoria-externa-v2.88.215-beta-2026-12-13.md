# Entrega para auditoría externa — `v2.88.215-beta`

> **Objeto:** tag `v2.88.215-beta` · package `2.11.215-beta`.
> **Naturaleza:** promote fail-closed + contrato S0 Simulador DÍA-D (Sim Walk).

## Checkout

```bash
git fetch --tags && git checkout v2.88.215-beta
```

## Índice

- [`evidence/v2.88.215/README.md`](./evidence/v2.88.215/README.md)
- CHANGELOG §`2.11.215-beta`
- [ADR-054](../adr/054-portfolio-auto-self-feeding.md) (promote + roadmap Fase 3)
- [ADR-056](../adr/056-dia-d-sim-walk.md) (contrato S0)

## Certifica

1. `promote` con payload `enabled=true` deja la política activa en `enabled=false`.
2. S0: filtro `≤ D` ignora barras futuras; `input_hash` estable con mismas entradas.
3. Sin escritura a libro durable ni API `/dia-d-sim` en este tip.

## No certifica

Bucle multi-día (S1), calidad de estrategia, Modo B walk-forward, UI, workers ON.

## Publicación

| Tag | `v2.88.215-beta` |
| Release | (pegar URL tras publicar) |
