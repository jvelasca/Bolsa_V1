# ADR-054 — Cartera AUTO self-feeding (virtual)

- **Estado:** Accepted (enmienda CI/sizing PIT `2.11.220` sobre S2.1 `2.11.219`, 2026-12-13)
- **Fecha:** 2026-12-11
- **Sellos:** `2.11.195`–`2.11.197` / `v2.88.197-beta` (superficie política) ·
  `2.11.199-beta` / `v2.88.199-beta` (motor lee la política) ·
  `2.11.200-beta` / `v2.88.200-beta` (motor consume feedback) ·
  `2.11.201-beta` / `v2.88.201-beta` (correctivo: unfreeze + identidad + snapshot) ·
  `2.11.202-beta` / `v2.88.202-beta` (pre-2b: N1–N5 robustez snapshot/autolift) ·
  `2.11.203-beta` / `v2.88.203-beta` (pre-2b: M1–M4 bootstrap/lock/hold/PG) ·
  `2.11.204-beta` / `v2.88.204-beta` (P1 hold manual en advisory; P4 gate PG) ·
  `2.11.205-beta` / `v2.88.205-beta` (Fase 2b: productores vigilancia / DÍA-D / self-eval) ·
  `2.11.206-beta` / `v2.88.206-beta` (consumidor LAB `pending_relab` + P3 Alembic) ·
  `2.11.207-beta` / `v2.88.207-beta` (Fase 1 micro: `risk_budget_pct` → snapshot) ·
  `2.11.208-beta` / `v2.88.208-beta` (correctivo Q1/Q2: gates + anti HoL drain) ·
  `2.11.209-beta` / `v2.88.209-beta` (correctivo R1/R2: clear iff finalista + reset HoL) ·
  `2.11.210-beta` / `v2.88.210-beta` (Fase 1: cupos BUY día/semana EUR) ·
  `2.11.211-beta` / `v2.88.211-beta` (correctivo: fill qty×price + load unmeasured) ·
  `2.11.212-beta` / `v2.88.212-beta` (Fase 1: pesos multiplicador certificados) ·
  `2.11.213-beta` / `v2.88.213-beta` (Fase 3 esqueleto: saved + promote + simulate) ·
  `2.11.214-beta` / `v2.88.214-beta` (S3–S6 contrato + pin CreatePendingOrder) ·
  `2.11.215-beta` / `v2.88.215-beta` (promote `enabled=False` + contrato S0 Sim Walk) ·
  `2.11.216-beta` / `v2.88.216-beta` (Sim Walk S1 Modo A + promote `armed=false`) ·
  `2.11.217-beta` / `v2.88.217-beta` (Sim Walk S1.1 paridad) ·
  `2.11.218-beta` / `v2.88.218-beta` (Sim Walk S2 métricas + contraste C) ·
  `2.11.219-beta` / `v2.88.219-beta` (Sim Walk S2.1 PIT + reparto + decision-diff) ·
  `2.11.220-beta` / `v2.88.220-beta` (CI corrector + sizing PIT sin lookahead)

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

### Hueco post-Fase 0 (auditoría tip `2.11.199`)

Tras cablear la política, el bucle de realimentación seguía a medias: eventos
durables en `070`, API `apply`, estado en dict **por proceso**, y el motor **no**
leía `buy_frozen` ni pesos. Misma patología «dos mitades».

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
   - `sell_notional_min` **exime** salidas de protección/cierre forzado
     (allowlist unitaria; ver nota G1).
   - `min_names_target`: preferencia de ranking (nombres nuevos primero), no veto.
   - `risk_budget_pct`: cableado al snapshot del worker en `2.11.207` cuando
     `enabled=True` (Fase 1 micro-slice).
   - `buyNotionalDayMax` / `buyNotionalWeekMax` (`2.11.210` + S1/S2 + `2.11.211`):
     cupos EUR fijos UTC día/semana ISO; techo duro
     `spent + candidate_notional > max`; al techo solo veto BUY; `null` = off;
     gasto = fills buy brutos (sin comisiones) + reservas BUY vivas; buy+sell
     el mismo día cuenta como deploy; ranking FIFO consume el cupo (sin
     reparto por pesos aún). Callers de `opening_decision` cargan el snapshot
     (HTTP buy / fill). Pending BUY **no** crea reserva → fill pasa
     `candidate_notional=None` (`qty×price`). `0.0` solo si el notional ya
     está en reservas del snapshot. Fallo de `store.load` en el loader →
     `BuyPeriodBudgetSnapshot(unmeasured=True)` (fail-closed con cupos).

3. **Feedback → motor · Fase 2 slice A (sello `2.11.200`) + correctivo (`2.11.201`):**
   - Rehidratación determinista desde `portfolio_auto_feedback_events` (`applied=True`).
   - Snapshot compacto `071` (`portfolio_auto_feedback_state`) como hot path;
     el log `070` sigue siendo la auditoría.
   - `plan_v2_tick(..., portfolio_feedback=…)`: freeze ⇒ `portfolio_buy_frozen`;
     peso ⇒ `feedback_weight_multiplier` sobre riesgo/op (clip EUR posterior).
   - Identidad: ancla `strategy_definition_id`; OR con `strategy_version` /
     `instrument_id`; dual-write al aplicar.
   - Descongelado: `buy_unfreeze` + señales de restauración; `__portfolio__`
     se autolibera cuando caja/gross vuelven dentro de la política.
   - `feedbackMode=off` o sin estado ⇒ idéntico a Fase 0.
   - Fallo de rehidratación ⇒ `portfolio_auto_feedback_unavailable` (fail-closed).
   - Productores automáticos (vigilancia / DÍA-D → apply) diferidos en el
     sello `2.11.200` (cerrados en `2.11.205`, §3e).
   - Se adelanta respecto al bloque «sizing Fase 1» porque sin consume el
     self-feeding sigue siendo teatro.

3b. **Robustez pre-2b (sello `2.11.202`):** autolift fail-closed si gross no
    medido; mutaciones bajo `FOR UPDATE` del snapshot; bootstrap paginado;
    histéresis de liberación (reserva×1,05 / tope×0,95); estado del tick solo
    tras persist OK.

3c. **Pre-2b M1–M4 (sello `2.11.203`):** lecturas unlocked no hacen
    `ON CONFLICT DO UPDATE` (bootstrap solo bajo lock); el worker no toma
    `FOR UPDATE` si `__portfolio__` no está congelado; hold manual sticky
    (`manual_hold` / señales `manual_portfolio_*`) que el autolift no libera;
    prueba de concurrencia real con dos sesiones Postgres. Revision Alembic
    `071_feedback_state` (≤32 chars).

3d. **Correctivo P1/P4 (sello `2.11.204`):** `manual_portfolio_*` muta el
    snapshot también en `feedbackMode=advisory` (`applied=True`; el motor
    veta porque `feedback_active` ya es true). En `off` → `noop` con
    `manual_ignored_feedback_off` (sin mutación). Señales automáticas siguen
    el contrato advisory = solo registro. La suite de concurrencia PG se
    cablea en `lifecycle-pg` con `LIVE_PG_REQUIRED=1` (skip = fallo).

3e. **Fase 2b productores (sello `2.11.205`):** emisores reales →
    `apply_feedback_signal` + persist, con helper `emit_feedback_for_account`
    y predicados de transición (anti-spam).
    - **Self-eval:** `auto_simulation_worker._v2_maybe_self_eval_feedback`
      (`self_eval_negative` / `recovered`; predicados Adaptive; advisory
      anti-spam en proceso).
    - **Vigilancia:** `auto_orchestrator_worker` tras watch degraded →
      `vigilance_degraded` (`pending_relab` también en advisory;
      `rotate_mandate` solo con TOP `lab_validated`).
    - **DÍA-D:** tras write de `v2_90_dia_d_feedback`,
      `apply_dia_d_artifact_feedback` (`REFUTED` → `dia_d_refuted`,
      `OOS_SUPPORTED` → `dia_d_confirmed`; opt-out
      `--no-portfolio-feedback` / `DIA_D_PORTFOLIO_FEEDBACK=0`).
    - Consumidor LAB de `pending_relab` (`2.11.206`, gates `2.11.208`,
      R1/R2 `2.11.209`): un id/ciclo con `watch=False` +
      `max_phase=finalista` solo si `enabled`+`governed`; clear solo si
      `status=finalista` (soft-fail ⇒ bump); fallos durables
      (`pendingRelabFailures`, N=3) rotan la cola; ids agotados se
      reabren con nueva `vigilance_degraded` (reset contador). Sin
      productores cash/gross freeze (sigue el autolift). Workers OFF.

4. **Autonomía manos libres (objetivo):** con política `enabled`, AUTO armado,
   `PAPER_D_EXECUTE=1` y kill-switch OFF, la APP compra/vende sin Confirm.
   Actor de mandato: `system_auto`. Workers siguen **OFF** por defecto.

5. **Fail-closed:** sin política enabled, sin TOP `lab_validated`, kill-switch
   o evidencia insuficiente ⇒ no adopt / no write (mandatos); sin enabled ⇒ no BUY;
   feedback ilegible ⇒ no BUY.

### Nota G1 (diferida)

Las ventas productivas AUTO/Confirm **no** pasan hoy por `opening_decision` +
`portfolio_auto_policy`, así que `sell_notional_min` no bloquea stops en vivo.
La allowlist de exención queda como deuda latente hasta cablear sells por ese
gate; no es incidente del sello `2.11.200`.

## Consecuencias

- Migraciones `069_portfolio_auto_policy`, `070_portfolio_auto_feedback`,
  `071_feedback_state` (correctivo `2.11.201`; id ≤32 en `2.11.203`),
  `072_buy_notional_period_caps` (cupos día/semana `2.11.210`).
- API: `GET/PUT /api/portfolio-auto-policy`,
  `GET/POST /api/portfolio-auto-feedback*`, `GET .../state` (`manualHold`).
- Worker real: política + snapshot feedback por tick → `plan_v2_tick`;
  autolift de freeze de cartera si límites OK y sin `manual_hold`;
  sin `FOR UPDATE` si el tick no ve portfolio congelado;
  self-eval emite freeze/unfreeze en transición; orchestrator emite
  `vigilance_degraded` si watch degraded y drena `pending_relab` (governed+
  enabled, clear iff FINALISTA, anti HoL con reset al re-degradar);
  `v2_90` puede emitir reweight tras escribir el artefacto DÍA-D.
- UI: aviso si `enabled=false`, freeze activo o feedback ilegible.
- PAPER demo debe poner `enabled=true` para que AUTO compre con la política.

### Decisiones de producto (auditoría inicial · cerradas)

1. **Presupuesto:** día + semana en **EUR fijos**; al techo → **solo no BUY**
   nuevos (sin freeze/rebalanceo por cupo).
2. **Pesos:** multiplicador de sizing en BUY nuevos (banda ~0.25–1.5 vía
   evidencia/DÍA-D); **sin** target-% ni ventas forzadas por composición.
3. **Simulación (Fase 3):** sobre **cualquier política guardada** + poder
   **promoverla a activa** sin armar AUTO (`promote` → `enabled=False`;
   activar = PUT activo). Sim multi-día = [ADR-056](./056-dia-d-sim-walk.md).
4. **Prioridad:** **Fase 1 primero** (cupos + sizing), luego Fase 3
   (sim + promover).

## Roadmap (no cerrados en el tip `2.11.219`)

| Fase | Contenido |
|------|-----------|
| 1 | ~~Presupuesto día/semana EUR~~ `2.11.210` (+ S1/S2/`2.11.211`); ~~`risk_budget_pct`~~ `2.11.207`; ~~pesos = multiplicador sizing~~ `2.11.200`+cert `2.11.212`. **Fuera de Fase 1:** rebalanceo activo / target-% / optimizador ON (flag V2.44 opcional ≠ deliverable) |
| 2b | ~~Productores automáticos~~ — cerrado en `2.11.205`; ~~consumidor LAB~~ `2.11.206` + gates/HoL `2.11.208` + R1/R2 `2.11.209` |
| 3 | ~~Biblioteca saved + promote + simulate delgada~~ `2.11.213`; ~~promote fail-closed~~ `2.11.215`; ~~S0…S3 Sim Walk~~ `2.11.215`–`229` / ADR-056; ~~S4 UI~~ `2.11.230`; queda: S5–S6 (Modo B, compare) |
| 4 | UI análisis completa |
| 5 | e2e «política cambia → se ve» + alertas de desconexión |

### Deuda residual S3–S6 (cupos BUY · contrato anclado `2.11.214`)

| Id | Contrato | Estado |
|----|----------|--------|
| S3 | Ranking FIFO consume el cupo; **sin** reparto por pesos/instrumento | Intencional (pesos = sizing, no target-%) |
| S4 | Gasto = nocional **bruto** `qty×price` (sin comisiones) | Contrato |
| S5 | Calendario **UTC** día / semana ISO lun→lun | Contrato |
| S6 | `reserved_cash` = bruto; comisiones vía `TradingCost` | Contrato |
| Pin | `CreatePendingOrder` **no** crea reserva; fill usa `candidate=None` | Test ancla |

Deuda residual: productores `cash_below_reserve` / `gross_above_max` (hoy solo
autolift); P2/N6/N7. Consumidor LAB de `pending_relab` cerrado en `2.11.206`
(gates `2.11.208`, clear iff finalista + reset HoL `2.11.209`); P3 en `2.11.206`.

### Enmienda 2026-12-15 — Fase 0 (diseño, no implementado)

> Referencia sellada verificada: `v2.88.247-beta`
> (`04796120dc9148faea3963c9b0f295ce0d3a6d8b`). Esta enmienda es **prospectiva**:
> no cambia el comportamiento del tag ni implementa código. El contrato nuevo
> está en [ADR-057](./057-cartera-auto-autonoma.md) y en el
> [diseño Cartera AUTO Fase 0](../engineering/diseno-cartera-auto-fase-0-2026-12-15.md).

**Contrato superado por ADR-057 (cuando se implemente la Fase 1):**

| Contrato histórico de esta ADR | Estado tras Fase 0 |
| --- | --- |
| S3: ranking FIFO consume el cupo sin reparto por pesos/instrumento | **Superado prospectivamente**: el asignador conjunto reparte el presupuesto por pesos objetivo (la prioridad solo ordena desempates/eliminaciones cuando hay normalización PIT común; nunca se traduce en euros), con topes, correlación y posibilidad de mantener caja. Hasta implementar, el comportamiento del tag sigue siendo FIFO. |
| Decisión 2: pesos = multiplicador de sizing; sin target-% ni ventas forzadas por composición | **Ampliado prospectivamente**: se añaden `targetPositions`, `targetWeightPct`, pesos máximos y rebalanceo/discrecionalidad con histéresis y coste. El multiplicador de feedback se conserva como señal acotada, no como sustituto de la política de cartera. |
| Roadmap: rebalanceo activo / target-% fuera de Fase 1 | **Reencuadrado**: pasa a ser el objeto de Fase 1/2 de ADR-057, sin tocar el tag sellado. |
| No-goal histórico: hotfix allowlist G1 / cablear sells por `opening_decision` | **Superado prospectivamente**: Fase 1 de ADR-057 cablea todas las ventas por un gate común (protección exenta; discrecional con rango). No se ejecuta en Fase 0. |

**Precisiones verificadas que quedan registradas:**

- **G1 (ventas):** en `v2.88.247-beta` el worker AUTO de ventas no pasa por
  `opening_decision`/`portfolio_auto_policy`; `sell_notional_min` no filtra hoy
  sus ventas productivas. La allowlist de protección de `opening_permission.py`
  es deuda latente (solo se aplica si se llama a `opening_decision` con
  política). ADR-057 la convierte en regla efectiva mediante un **gate común de
  ventas** con categorías A (protección obligatoria, exenta de mínimos/máximos)
  y B (discrecional/rebalanceo, sujeta a rango), en Fase 1.
- **Campos de política ausentes en UI:** `portfolioGrossMax`,
  `maxSingleNamePct` y `requireLabValidated` existen en modelo/API pero no
  tienen control editable en `portfolio-auto-policy-panel.tsx`. ADR-057 exige
  exponerlos y mostrar la base de cálculo (`C_ref`/`D_t`).
- **Capital:** el modelo de `C_ref` fijo con reinversión híbrida opt-in por
  umbral (beneficios realizados netos, histéresis y tope) se especifica en
  ADR-057; el riesgo por operación y el presupuesto global siguen calculándose
  siempre sobre `C_ref`. El umbral es de activación del desbloqueo del beneficio
  realizado acumulado: al cruzarlo se desbloquea todo `R_t`, no solo el exceso
  (`R_t=26.000 €` con `C_ref=100.000 €` ⇒ `D_t=126.000 €` si el equity lo
  permite). `profitReinvestEnabled=false` por defecto conserva la política de
  capital fijo; los parámetros 25 % / 5 pp / 50 % quedaron aprobados el
  2026-12-15 sin que ello abra Fase 1 ni active workers ni autorice dinero real.
- **Asignador y caja:** el asignador conjunto determinista versionado sustituye
  FIFO, con orden canónico independiente del orden de entrada, sin comparar
  scores de estrategias distintas sin normalización PIT común: la prioridad
  numérica solo ordena si todas las candidatas elegibles comparten el mismo
  contrato de normalización pre-registrado
  (`normalizationId`/`normalizationVersion`/`specHash`; no basta igual rango)
  con clave `(-prioridad, strategyKey, strategyVersion,
  instrumentId, signalId)`; si alguna candidata carece de ese contrato, la
  prioridad se excluye de todo el orden, también dentro de una misma estrategia,
  y se usa la clave estable sin prioridad con `priority_not_normalized`;
  incluye prueba de plan idéntico ante distinto orden, de escalas incompatibles
  `0..1` frente a `0..100`, de igual rango con distinto `specHash` y de una
  candidata sin normalización que deshabilita la prioridad global. Las ventas
  previstas para D+1 no financian compras de esa apertura hasta fill confirmado
  y caja disponible. La exposición efectiva incluye reservas de compra vivas y
  el riesgo disponible descuenta el riesgo reservado; las reducciones y
  eliminaciones por límites siguen la regla determinista del diseño §7.2.7.
- **Correlación:** límite de correlación positiva (`0.80` aprobado, 60 sesiones
  PIT, mínimo 40 retornos coincidentes, veto `correlation_unmeasured`) más control
  de concentración por grupos correlacionados formados por componentes conexas
  transitivas (una conexión indirecta A-B-C integra A y C en el mismo grupo
  aunque su par directo no alcance `0.60`); aprobado el 2026-12-15.
- **Veredicto de cartera:** criterios numéricos y definiciones operativas
  aprobados en el diseño §10.4 (operaciones cerradas computables como mínimo
  de actividad, épocas cerradas no solapadas pre-ancladas como unidad primaria
  de inferencia, independencia como propiedad de diseño verificable más control
  de dependencia residual multi-retardo `rho_neto`/`rho_exceso` y
  `n_eff >= 12` con bootstrap circular por bloques sobre las `M` posiciones
  planificadas, consistencia del 60 %, drawdown porcentual pico-a-valle y
  precedencia del veredicto), separados de §10.3 (estados semánticos). La regla
  de decisión exige percentil 5 del IC bootstrap `> 0` en retorno neto y exceso
  por época, ventana OOS de 12 épocas y confirmación PAPER de 12 épocas
  semanales; en Modo B la reselección solo puede cambiar estrategia en límites
  de época planificada usando datos `<= D`. La aprobación del contrato no
  habilita por sí sola la promoción gobernada ni autoriza dinero real.
- **Rotación de mandatos:** los callers de producción usan
  `InMemoryMandateMutator`; la persistencia durable queda pendiente en el
  circuito de aprendizaje gobernado de ADR-057.

## Relacionado

- Premisa monetaria: [PROJECT_PREMISES §7 / §7.5](../PROJECT_PREMISES.md).
- Walker calendario T0→Di: [ADR-055](./055-dia-d-walk-calendario-realidad-c.md).
- Simulador DÍA-D (Sim Walk): [ADR-056](./056-dia-d-sim-walk.md).
- Cartera AUTO autónoma (Fase 0): [ADR-057](./057-cartera-auto-autonoma.md)
  · [diseño Fase 0](../engineering/diseno-cartera-auto-fase-0-2026-12-15.md).

## No-goals

- Órdenes a broker real.
- Auto-activación LIVE / workers ON por defecto.
- `promote` que copie `enabled=True` del payload guardado (cerrado en `2.11.215`).
- Mutación silenciosa de umbrales P1 del LAB.
- Cerrar Fases 1 / 3–5 en el sello `2.11.205` (2b sí cerrado).
- Hotfix allowlist G1 / cablear sells por `opening_decision`.
- Drain LAB de `pending_relab` fuera de `enabled`+`governed`, o workers ON
  por defecto.
