# Evidence pack — `v2.88.216-beta` / package `2.11.216-beta`

> S1.1 follow-up (límites de paridad cerrados): evidence [`v2.88.217`](../v2.88.217/README.md) / package `2.11.217-beta`.

## Qué sella

1. **Sim Walk S1 (Modo A):** `run_mode_a` — bucle headless, libro virtual,
   fill en apertura D+1 + slippage, `daily_curve` poblada, etiqueta
   `hindsight`. Paridad con `plan_v2_tick` / `build_worker_snapshot`.
2. **Contrato endurecido:** `SCHEMA_VERSION=dia-d-sim-walk-v1`,
   `code_version` inyectable en `input_hash`, universo sort/dedupe,
   `validate_sim_run_inputs`.
3. **Promote aviso de desarme:** respuesta aditiva `armed=false` + mensaje
   («debes volver a activar con PUT»). Fail-closed `enabled=False` intacto.

Workers OFF. Head Alembic `073`. DINERO VIRTUAL. Sin API `/dia-d-sim` (S3).

## Cambios

| Ítem | Detalle |
|------|---------|
| S1 módulo | `bolsa_application.dia_d_sim_walk` — `VirtualBook`, `run_mode_a`, … |
| Tests S1 | `test_dia_d_sim_walk.py` (paridad, no-lookahead decisión, fill D+1, aislamiento, hash) |
| Promote | `PromoteResult` + `PromoteSavedPolicyDto` (`armed`, `message`) |
| Contrato HTTP | OpenAPI / `schema.d.ts` regenerados (promote aditivo) |
| ADR | [056-dia-d-sim-walk.md](../../../adr/056-dia-d-sim-walk.md) S1 done |

## Premisas

- DINERO VIRTUAL · workers OFF · [PROJECT_PREMISES §7.5](../../../PROJECT_PREMISES.md)
- [ADR-054](../../../adr/054-portfolio-auto-self-feeding.md) · [ADR-055](../../../adr/055-dia-d-walk-calendario-realidad-c.md) · [ADR-056](../../../adr/056-dia-d-sim-walk.md)

## Fuera de alcance

S2 métricas/contraste C, S3 API async, S4 UI, S5 Modo B, S6 compare políticas,
LIVE, workers ON.

## Gates

- `pytest packages/py/application/tests/test_dia_d_sim_walk.py`
- `pytest packages/py/application/tests/test_portfolio_auto_policy_saved.py`
- `pnpm --filter @bolsa/web contract:check` (tras `contract:gen`)
- bump → `2.11.216-beta`

## Release tag CI

Citar el job `certify` de `release-tag-ci.yml` cuando el tag `v2.88.216-beta`
esté en verde (no hay job literal POST-TAG).
