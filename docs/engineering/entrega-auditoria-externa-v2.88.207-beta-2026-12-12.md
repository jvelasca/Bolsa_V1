# Entrega para auditoría externa — `v2.88.207-beta`

> **Objeto:** tag `v2.88.207-beta` · package `2.11.207-beta`.
> **Naturaleza:** Fase 1 micro-slice — `risk_budget_pct` desde política.

## Checkout

```bash
git fetch --tags && git checkout v2.88.207-beta
```

## Índice

- [`evidence/v2.88.207/README.md`](./evidence/v2.88.207/README.md)
- CHANGELOG §`2.11.207-beta`
- ADR-054

## Certifica

Con política `enabled` y `riskBudgetPct=X`, el snapshot usa `equity * X/100`.
Sin política o disabled ⇒ comportamiento histórico (env/tunables).

## No certifica

Resto de Fase 1, Fase 3, workers ON, rentabilidad, LIVE.

## Publicación

| Tag | `v2.88.207-beta` |
| Release | https://github.com/jvelasca/Bolsa_V1/releases/tag/v2.88.207-beta |
