# Entrega para auditoría externa — `v2.88.211-beta`

> **Objeto:** tag `v2.88.211-beta` · package `2.11.211-beta`.
> **Naturaleza:** correctivo cupos BUY (fill qty×price + load unmeasured).

## Checkout

```bash
git fetch --tags && git checkout v2.88.211-beta
```

## Índice

- [`evidence/v2.88.211/README.md`](./evidence/v2.88.211/README.md)
- CHANGELOG §`2.11.211-beta`
- ADR-054
- **Respuesta post-PASS (4 decisiones + alcance Fase 1):**
  [`respuesta-auditor-fase1-decisiones-2026-12-13.md`](./respuesta-auditor-fase1-decisiones-2026-12-13.md)

## Certifica

1. Fill de pending BUY sin reserva suma `qty×price` al gasto del cupo
   (`period_budget_candidate_notional=None`); puede vetar por day/week.
2. Fallo de `portfolio_auto_policy.load` en el loader de cupos de
   `FillPendingOrder` / `ExecuteGatedPortfolioTrade` ⇒ snapshot
   `unmeasured` (con cupos activos, veto BUY).
3. S1/S2 tip: callers HTTP/fill pasan snapshot; techo
   `spent + candidate > max`; intra-tick descuenta aprobadas.

## No certifica

S3–S6, rebalanceo, Fase 3, rentabilidad, LIVE, workers ON.

## Publicación

| Tag | `v2.88.211-beta` |
| Release | (pegar URL tras publicar) |
