# Evidence pack — `v2.88.220-beta` / package `2.11.220-beta`

## Qué sella

Sello **corrector pre-S3** tras el PASS de producto de Sim Walk S2.1
(`v2.88.219`) con CI del tag en rojo.

1. **Frontend typecheck:** `use-dia-d-walk.ts` usa `effectiveAccountId`
   (no `accountId`) de `useActiveAccount()`.
2. **Ruff I001:** imports ordenados (`ruff check --fix`).
3. **lifecycle-pg / head pins:** guards Alembic `068_strategy_verifications`
   → `073_pap_policy_saved` en tests PG de roundtrip.
4. **PAP Δ=0:** `_v2_load_portfolio_policy` trata `is_default=True` (sin fila)
   como ausencia de política — no veta BUY; fila explícita `enabled=False`
   (promote) sí.
5. **dr-verify:** CI instala `postgresql-client-16` alineado con
   `postgres:16-alpine` (evita `SET transaction_timeout` de cliente 18).
6. **Sim Walk lookahead cerrado:** `FrozenExecutableSimSignalProvider` deja
   `execution_price=None`; sizing a `close(D)`; fill sigue en `open(D+1)` +
   slippage bps en el bucle. Test de no-lookahead + nota de honestidad /
   ADR-056.

Workers OFF. Head Alembic `073`. DINERO VIRTUAL. Sin API `/dia-d-sim` (S3).

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md) · padre S2.1 [`v2.88.219`](../v2.88.219/README.md)

## Fuera de alcance

S3 API async, S4 UI, S5 Modo B, S6, `TradingCost`, obs. edge constante /
paridad `assume_long`, LIVE.

## Gates

- `pytest packages/py/application/tests/test_dia_d_sim_signal_provider.py`
  (+ walk / metrics)
- bump → `2.11.220-beta`
- `window:freeze` OK tras re-ancla

## Release tag CI

Citar el job `certify` de `release-tag-ci.yml` cuando el tag `v2.88.220-beta`
esté en verde.
