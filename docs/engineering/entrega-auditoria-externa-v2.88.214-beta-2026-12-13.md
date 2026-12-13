# Entrega para auditoría externa — `v2.88.214-beta`

> **Objeto:** tag `v2.88.214-beta` · package `2.11.214-beta`.
> **Naturaleza:** anclar S3–S6 + pin CreatePendingOrder sin reserva.

## Checkout

```bash
git fetch --tags && git checkout v2.88.214-beta
```

## Índice

- [`evidence/v2.88.214/README.md`](./evidence/v2.88.214/README.md)
- CHANGELOG §`2.11.214-beta`
- ADR-054 § Deuda residual S3–S6
- [`respuesta-auditor-fase1-decisiones-2026-12-13.md`](./respuesta-auditor-fase1-decisiones-2026-12-13.md)

## Certifica

1. `CreatePendingOrder` no crea reserva (constructor sin `ReservationStore`).
2. S3 FIFO / S4 bruto / S5 UTC / S6 reserved bruto documentados y pinneados
   en tests (sin cambiar la fórmula de gasto).

## No certifica

Reparto por pesos del cupo, fees en cupo, TZ de sesión, LIVE, workers ON.

## Publicación

| Tag | `v2.88.214-beta` |
| Release | (pegar URL tras publicar) |
