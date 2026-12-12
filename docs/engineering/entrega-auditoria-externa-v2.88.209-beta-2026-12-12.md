# Entrega para auditoría externa — `v2.88.209-beta`

> **Objeto:** tag `v2.88.209-beta` · package `2.11.209-beta`.
> **Naturaleza:** correctivo R1/R2 del consumidor `pending_relab`.

## Checkout

```bash
git fetch --tags && git checkout v2.88.209-beta
```

## Índice

- [`evidence/v2.88.209/README.md`](./evidence/v2.88.209/README.md)
- CHANGELOG §`2.11.209-beta`
- ADR-054

## Certifica

1. El drain solo limpia `pending_relab` si el ciclo LAB devuelve
   `status=finalista`; soft-fails (`sin_evidencia_top3`, etc.) bumpan fallos
   y conservan el id en la cola.
2. Tras N=3 fallos, una nueva `vigilance_degraded` puede re-emitirse y
   resetea `pendingRelabFailures` (el id vuelve a ser elegible por peek).
3. Siguen vigentes los gates de `2.11.208` (`enabled`+`governed`,
   `max_phase=finalista`).

## No certifica

Workers ON, resto Fase 1, Fase 3, Q3–Q4/Q6, rentabilidad, LIVE.

## Publicación

| Tag | `v2.88.209-beta` |
| Release | (pegar URL tras publicar) |
