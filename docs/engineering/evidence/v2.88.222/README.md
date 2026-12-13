# Evidence pack — `v2.88.222-beta` / package `2.11.222-beta`

## Qué sella

Corrector del tip `v2.88.221` (Release tag CI: `python` rojo; certify no
agregante). Cierra 3 fallos offline + drift de esquema en lifecycle-pg.

1. **Alembic head pin:** `_EXPECTED_HEAD` → `073_pap_policy_saved`.
2. **Operability H-2:** `portfolio_feedback_weight_noop` en
   `NON_VETO_REASON_CODES` (atribución con `approved`, no veto).
3. **Opinions query:** fixture `AS_OF`/`NOW` anclados al reloj del test (evita
   `stale_top` → `review_strategy` cuando el TOP fijo queda >30d).
4. **Schema drift:** ORM alinea índice compuesto
   `ix_portfolio_auto_feedback_events_account_created` y CHECK 072
   `buy_notional_{day,week}_max`.

Workers OFF. Head Alembic `073`. Sin API S3. Sin migración nueva.

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- Padre: [`v2.88.221`](../v2.88.221/README.md) · sizing PIT [`v2.88.220`](../v2.88.220/README.md)

## Gates

- `uv run pytest` (3 tests del tip 221 rojo) → passed
- bump → `2.11.222-beta`

## Release tag CI

Citar `certify` cuando el tag `v2.88.222-beta` esté en verde.
