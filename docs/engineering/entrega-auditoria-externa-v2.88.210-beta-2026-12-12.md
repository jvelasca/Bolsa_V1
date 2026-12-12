# Entrega para auditoría externa — `v2.88.210-beta`

> **Objeto:** tag `v2.88.210-beta` · package `2.11.210-beta`.
> **Naturaleza:** Fase 1 cupos BUY día/semana EUR.

## Checkout

```bash
git fetch --tags && git checkout v2.88.210-beta
```

## Índice

- [`evidence/v2.88.210/README.md`](./evidence/v2.88.210/README.md)
- CHANGELOG §`2.11.210-beta`
- ADR-054
- Alembic `072_buy_notional_period_caps`

## Certifica

1. Con `buyNotionalDayMax` / `WeekMax` y política `enabled`, un gasto ≥ max
   veta BUY (`portfolio_buy_day/week_budget_exceeded`); SELL/protección no.
2. `null` en ambos campos ⇒ sin gate de periodo (Δ histórico).
3. Gasto ilegible con cupos activos ⇒ `portfolio_buy_budget_unmeasured`.
4. Migración `072` añade columnas nullable; head Alembic = `072_…`.

## No certifica

Workers ON, rebalanceo target-%, Fase 3, rentabilidad, LIVE.

## Publicación

| Tag | `v2.88.210-beta` |
| Release | (pegar URL tras publicar) |
