# ADR-054 — Cartera AUTO self-feeding (virtual)

- **Estado:** Accepted (enmienda Fase 0 — wire-up motor, 2026-12-11)
- **Fecha:** 2026-12-11
- **Sellos:** `2.11.195`–`2.11.197` / `v2.88.197-beta` (superficie política) ·
  `2.11.199-beta` / `v2.88.199-beta` (motor lee la política)

## Contexto

El embudo LAB→FINALISTA/ACTIVE y el motor AUTO/SIM ya existían, pero la cartera
no era un producto cerrado: las prefs DemoBook vivían en `localStorage`, no había
bandas EUR duras, AUTO no auto-adopta mandatos y DÍA-D era solo advisory.

Premisa inmutable: **todo es ledger virtual / PAPER** (PROJECT_PREMISES §7 / §7.5).

### Hueco detectado (auditoría tip `2.11.198`)

Hasta `2.11.198` la política vivía en BD/UI pero el motor dimensionaba solo con
`AUTO_ENGINE_SIM_V2_*` (`decision_config`); `decision_config_with_portfolio_policy`
existía y **nadie la llamaba**. `enabled` no gobernaba entradas. `sell_notional_min`
bloqueaba también salidas de protección.

## Decisión

1. **`PortfolioAutoPolicy`** por cuenta (SoT servidor): motor `%` + bandas EUR
   (`buyNotionalMin/Max`, `sellNotionalMin`, `cashReserveMin`, `portfolioGrossMax`)
   + diversificación (`maxOpenPositions`, sector/single-name, `minNamesTarget`)
   + mandatos (`autoAdoptTopRank`, `autoRotateOnDegrade`, `requireLabValidated`)
   + `feedbackMode` ∈ {`off`,`advisory`,`governed`}.

2. **Wire-up Fase 0 (sello `2.11.199`):**
   - `plan_v2_tick(..., portfolio_policy=…)`: si `enabled=True` → sizing vía
     `decision_config_with_portfolio_policy` (clip EUR en `RiskAllocator`).
   - `enabled=False` (política presente) → veto BUY
     (`portfolio_auto_policy_disabled`); salidas/protección siguen.
   - `portfolio_policy=None` (tests / sin store) → tunables de entorno (**Δ = 0**).
   - Fallo de carga del store → `portfolio_auto_policy_unavailable` (fail-closed).
   - `sell_notional_min` **exime** salidas de protección/cierre forzado.
   - `min_names_target`: preferencia de ranking (nombres nuevos primero), no veto.
   - `risk_budget_pct`: diferido a Fase 1.

3. **Autonomía manos libres (objetivo):** con política `enabled`, AUTO armado,
   `PAPER_D_EXECUTE=1` y kill-switch OFF, la APP compra/vende sin Confirm.
   Actor de mandato: `system_auto`. Workers siguen **OFF** por defecto.

4. **Bucle gobernado (Fase 2):** vigilancia / DÍA-D / self-eval → acciones tipadas.
   **No** muta LabThresholds globales ni amplía techos EUR sin ACK. Hoy el estado
   de feedback sigue en memoria y sin productores automáticos (declarado).

5. **Fail-closed:** sin política enabled, sin TOP `lab_validated`, kill-switch
   o evidencia insuficiente ⇒ no adopt / no write (mandatos); sin enabled ⇒ no BUY.

## Consecuencias

- Migraciones `069_portfolio_auto_policy`, `070_portfolio_auto_feedback`.
- API: `GET/PUT /api/portfolio-auto-policy`,
  `GET/POST /api/portfolio-auto-feedback*`.
- Worker real: `PostgresPortfolioAutoPolicyStore` por tick → `plan_v2_tick`.
- `opening_decision` conserva vetos de caja/gross/bandas + exención G1 en ventas.
- PAPER demo debe poner `enabled=true` para que AUTO compre con la política.

## Roadmap (no en este sello)

| Fase | Contenido |
|------|-----------|
| 1 | Pesos por convicción, rebalanceo, optimizador ON, presupuesto día/semana |
| 2 | Feedback persistente + productores + motor consume freeze/weight |
| 3 | Simulador cartera multi-día + comparar políticas guardadas |
| 4 | UI análisis completa |
| 5 | e2e «política cambia → se ve» + alertas de desconexión |

## Relacionado

- Premisa monetaria: [PROJECT_PREMISES §7 / §7.5](../PROJECT_PREMISES.md).
- Walker calendario T0→Di: [ADR-055](./055-dia-d-walk-calendario-realidad-c.md).

## No-goals

- Órdenes a broker real.
- Auto-activación LIVE / workers ON por defecto.
- Mutación silenciosa de umbrales P1 del LAB.
- Cerrar Fases 1–5 en el sello `2.11.199`.
