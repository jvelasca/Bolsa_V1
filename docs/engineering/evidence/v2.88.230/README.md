# Evidence pack — `v2.88.230-beta` / package `2.11.230-beta`

**Fecha:** 2026-12-13  
**Ámbito:** Sim Walk **S4** — UI de lanzamiento, lista/progreso, reproductor día a
día y detalle. Padre **PASS** [`v2.88.229`](../v2.88.229/README.md).

## Qué cierra

1. **Lanzamiento:** formulario Modo A fijo → `POST /api/dia-d-sim/runs` (política
   activa o `savedPolicyId`). No envía `barsSource` ni `barsBySymbol`.
2. **Lista + poll:** `GET /api/dia-d-sim/runs`; progreso solo de `progress`
   (`usedTradingDays` / `requestedTradingDays` / `day`).
3. **Reproductor:** recorre `result.dailyCurve[]` sin interpolar días.
4. **Detalle:** métricas/notas/`honestyLabel`; hueco = «Sin dato todavía», no cero.
5. **Honestidad:** banner **Modo A = retrospectiva (hindsight)** + dinero virtual
   siempre visible (vacío, queued, completed).
6. **Worker OFF:** copy explícito si el run queda `queued`.

Colocación: AUTO · Sistema `?tab=sim-walk` · `?run=<id>`.

## Invariantes

- Dinero VIRTUAL · cero writes a política activa / libro durable.
- Workers AUTO OFF · Sim Walk worker **OFF**.
- Alembic head `074_dia_d_sim_runs` (**sin** migración nueva).
- Modo A only · no `simulate_saved_policy`.
- Schema `dia-d-sim-walk-v5`.

## Gates locales (pre-sello)

```
pnpm --filter @bolsa/web exec vitest run src/features/auto-sim-walk src/features/auto/auto-sistema-page.test.tsx
→ 17 passed
```

## CI del tag (certify)

Release tag CI
[run 49144819441](https://github.com/jvelasca/Bolsa_V1/actions/runs/49144819441)
(`push` `788f601`, tag `v2.88.230-beta`): **Success** (~15m 2s).

- **frontend** typecheck/lint/test/build + `contract:check`: PASS (incluye tests
  Sim Walk S4).
- **certify** (aggregate + artifact): PASS.

Veredicto de código + certify: **PASS** (cierra el provisional del auditor).

## Deuda conocida (no bloquea 230)

- Worker no se enciende (opt-in local `.env`).
- Fencing de `set_progress` / `touch_heartbeat`; `expected_attempt` opcional.
- `edge` constante, sin `TradingCost`.
- S5 Modo B · S6 compare.

## Refs

- [Entrega auditoría](../../entrega-auditoria-externa-v2.88.230-beta-2026-12-13.md)
- Padre PASS [`v2.88.229`](../v2.88.229/README.md)
- [ADR-056](../../../adr/056-dia-d-sim-walk.md)
- CHANGELOG `2.11.230-beta`
