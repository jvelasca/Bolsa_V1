# ADR-054 — Cartera AUTO self-feeding (virtual)

- **Estado:** Accepted
- **Fecha:** 2026-12-11
- **Sellos:** `2.11.195`–`2.11.197` / `v2.88.195`–`v2.88.197-beta`

## Contexto

El embudo LAB→FINALISTA/ACTIVE y el motor AUTO/SIM ya existían, pero la cartera
no era un producto cerrado: las prefs DemoBook vivían en `localStorage`, no había
bandas EUR duras, AUTO no auto-adopta mandatos y DÍA-D era solo advisory.

Premisa inmutable: **todo es ledger virtual / PAPER** (PROJECT_PREMISES §7).

## Decisión

1. **`PortfolioAutoPolicy`** por cuenta (SoT servidor): motor `%` + bandas EUR
   (`buyNotionalMin/Max`, `sellNotionalMin`, `cashReserveMin`, `portfolioGrossMax`)
   + diversificación (`maxOpenPositions`, sector/single-name, `minNamesTarget`)
   + mandatos (`autoAdoptTopRank`, `autoRotateOnDegrade`, `requireLabValidated`)
   + `feedbackMode` ∈ {`off`,`advisory`,`governed`}.

2. **Autonomía manos libres:** con política `enabled`, AUTO armado,
   `PAPER_D_EXECUTE=1` y kill-switch OFF, la APP compra/vende sin Confirm.
   Actor de mandato: `system_auto`.

3. **Bucle gobernado:** vigilancia / DÍA-D / self-eval → acciones tipadas
   (`relab`, `rotate_mandate`, `reweight_*`, `buy_freeze`) con auditoría
   append-only. **No** muta LabThresholds globales ni amplía techos EUR sin ACK.

4. **Fail-closed:** sin política enabled, sin TOP `lab_validated`, kill-switch
   o evidencia insuficiente ⇒ no adopt / no write.

## Consecuencias

- Migraciones `069_portfolio_auto_policy`, `070_portfolio_auto_feedback`.
- API: `GET/PUT /api/portfolio-auto-policy`,
  `GET/POST /api/portfolio-auto-feedback*`.
- `RiskAllocator` aplica bandas EUR tras caps `%`.
- `opening_decision` lee `maxOpenPositions` y vetos de caja/gross/notional del servidor.
- Workers siguen **default OFF**; enable explícito en demo.

## Relacionado

- Premisa monetaria: [PROJECT_PREMISES §7 / §7.5](../PROJECT_PREMISES.md).
- Walker calendario T0→Di (contraste mercado + libro): [ADR-055](./055-dia-d-walk-calendario-realidad-c.md).

## No-goals

- Órdenes a broker real.
- Auto-activación LIVE.
- Mutación silenciosa de umbrales P1 del LAB.
