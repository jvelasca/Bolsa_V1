# Entrega para auditoría externa — `v2.88.208-beta`

> **Objeto:** tag `v2.88.208-beta` · package `2.11.208-beta`.
> **Naturaleza:** correctivo Q1/Q2 del consumidor `pending_relab`.

## Checkout

```bash
git fetch --tags && git checkout v2.88.208-beta
```

## Índice

- [`evidence/v2.88.208/README.md`](./evidence/v2.88.208/README.md)
- CHANGELOG §`2.11.208-beta`
- ADR-054

## Certifica

1. El drain LAB no corre en `advisory` / `off` / `enabled=false` (cola intacta).
2. Con `enabled`+`governed`, un `pending_relab` → `run_cycle_once` con
   `watch=False` y `max_phase=finalista`; clear vía `relab_enqueued`.
3. Tras N=3 fallos LAB del head, el peek rota al siguiente id; el head
   permanece en el set con contador durable.

## No certifica

Workers ON, resto Fase 1, Fase 3, Q3–Q4/Q6, rentabilidad, LIVE.

## Publicación

| Tag | `v2.88.208-beta` |
| Release | (pegar URL tras publicar) |
