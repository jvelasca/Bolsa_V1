# ADR-056 — Simulador DÍA-D (Sim Walk)

- **Estado:** Accepted (S0 + S1 + S1.1 + S2 métricas)
- **Fecha:** 2026-12-13
- **Sellos:** `2.11.218-beta` / evidence `v2.88.218` (S2);
  `2.11.217-beta` / `v2.88.217` (S1.1);
  `2.11.216-beta` / `v2.88.216` (S1); S0 en `2.11.215` / `v2.88.215`
- **Depende de:** [ADR-054](./054-portfolio-auto-self-feeding.md),
  [ADR-055](./055-dia-d-walk-calendario-realidad-c.md),
  [PROJECT_PREMISES §7 / §7.5](../PROJECT_PREMISES.md),
  frontera `closed_bars.clamp_bars_as_of`

## Contexto

El walker ADR-055 es **observacional**: planificado vs mercado vs libro AUTO real.
`simulate_saved_policy` (`2.11.213`) es un único `plan_v2_tick` sintético (smoke).
Falta un simulador que, desde T0, haga avanzar el motor AUTO día a día con datos
point-in-time, un libro virtual y contraste con la realidad C.

## Decisión

1. **Nombre:** Simulador DÍA-D (**Sim Walk**). Módulo
   `bolsa_application.dia_d_sim_walk`. **No** extiende `dia_d_walk` (ADR-055
   no-goal: no sustituir replay del motor).

2. **Modos y honestidad:**
   - **Modo A** (`hindsight`): política y conjunto de estrategias congelados.
     Sirve para estresar cupos/pesos/vetos; no mide calidad de selección.
   - **Modo B** (`walk-forward`, fase S5): reselección LAB con datos `≤ D`
     (frecuencia semanal). Único modo que mide el proceso AUTO sin sesgo de
     selección.

3. **Reloj point-in-time (S0):**
   - Decisión en `close(D)`; señales, indicadores, cupos y universo con datos
     `≤ D` (reusa `clamp_bars_as_of`).
   - Ejecución de fills en **apertura de D+1** + slippage fijo en bps
     (modelo por liquidez = no-goal S0–S2).
   - Determinismo: sin `now()`/`random` sin semilla; cada run lleva
     `input_hash` (política canónica, modo, T0/T1, universo, capital, costes,
     seed, versión de esquema).

4. **Aislamiento:** stores in-memory / tabla de runs propia (S3). **Cero**
   escritura a política activa ni libro durable. `promote` sigue fail-closed
   (`enabled=False`, tip `2.11.215`).

5. **Motor:** reutilizar `plan_v2_tick` / `build_worker_snapshot` (paridad =
   criterio S1). Contraste C vía walker ADR-055 solo como vista.

6. **Defaults de producto:**
   - Ventana por defecto: 12 meses; tope ~260 días bursátiles por run.
   - Capital inicial **fijo** para comparar políticas; equity real en T0 solo
     para contraste C.
   - Dinero **VIRTUAL** (PROJECT_PREMISES §7).

7. **Contrato de métricas (S2):**
   - **Métricas de run:** retorno neto, max drawdown, Sharpe anualizado.
   - **Benchmarks:** buy & hold del universo + exceso vs B&H.
   - **Bases declaradas en artefacto:**
     - `return_basis = gross_slippage_bps_only` — retorno neto de fricción =
       slippage fijo en bps; **sin** `TradingCost`/comisiones (límites 5–6).
     - `curve_basis = MTM` — curva diaria mark-to-market del libro virtual.
   - **Contraste C (opcional):** día a día vs libro real vía columnas del
     walker ADR-055 (`dia_d_walk` market/book); no muta el walker ni sustituye
     as-run.
   - **Schema:** `SCHEMA_VERSION=dia-d-sim-walk-v3`.

8. **Fases:**

| Fase | Contenido | Estado |
|------|-----------|--------|
| S0 | Reloj PIT, inputs, hash, etiqueta honestidad, tests no-lookahead | `2.11.215` |
| S1 | Bucle headless Modo A + libro virtual + fill D+1 | `2.11.216` |
| S1.1 | Paridad: cupos + SELL PositionManager + régimen PIT + fail-closed parcial + honestidad artefacto | `2.11.217` |
| S2 | Métricas, benchmarks, contraste libro real día a día | Este tip (`2.11.218`) |
| S3 | Trabajo async, tabla runs, API create/get/cancel | Pendiente |
| S4 | UI lanzamiento / reproductor / detalle | Pendiente (Fase 4 ADR-054) |
| S5 | Modo B walk-forward + feedback cerrado | Pendiente |
| S6 | Comparar políticas + promote con confirmación explícita de enable | Pendiente |

## Consecuencias

- Tipos S0/S1/S1.1/S2 en `dia_d_sim_walk.py` + tests `test_dia_d_sim_walk.py`
  (paridad `plan_v2_tick`, no-lookahead a decisión, fill open D+1, aislamiento,
  `code_version` en hash; S1.1: cupos, SELL, régimen, reject cash, `truncated`;
  S2: métricas + B&H/excess + contraste C opcional, schema v3).
- `run_mode_a`: libro virtual in-memory; fills en apertura D+1 + slippage bps;
  `daily_curve` poblada; `SCHEMA_VERSION=dia-d-sim-walk-v3` (S2).
- Promote comunica desarme (`armed=false` + mensaje reactivar PUT).
- `simulate_saved_policy` permanece smoke de 1 tick; la UI no debe presentarlo
  como evaluación de estrategia.
- Evidence [`v2.88.218`](../engineering/evidence/v2.88.218/README.md) (S2);
  S1.1 en [`v2.88.217`](../engineering/evidence/v2.88.217/README.md);
  S1 en [`v2.88.216`](../engineering/evidence/v2.88.216/README.md).

## Límites conocidos de S1/S1.1/S2

Cerrados en S1.1 (`2.11.217`):

- **Cupos:** snapshot `buy_period_budget` desde fills BUY virtuales + pending
  reserved (fin del veto `unmeasured` silencioso).
- **PositionManager SELLs:** nacimiento de `PositionState` al fill BUY; salidas
  vía `plan_v2_position_outcome` / package; fill SELL en D+1 + ratchet de stop.
- **Régimen PIT:** `classify_market_regime` sobre barras `≤ D` +
  `regime_by_symbol`; sin default silencioso `BULL_TREND`.
- **Fail-closed parcial:** `apply_buy` rechaza órdenes no asequibles
  (`skipped_insufficient_cash`); no reduce qty en silencio.
- **Honestidad artefacto:** flag `truncated`, `portfolioFeedback: null`
  declarado, índice día→barra, schema v2 (S1.1); schema v3 en S2.

Cerrado en S2 (`2.11.218`):

- **Métricas de run** (retorno neto, max DD, Sharpe ann) + B&H + exceso.
- **Contrato de bases:** `return_basis=gross_slippage_bps_only`,
  `curve_basis=MTM`.
- **Contraste C opcional** día a día vía columnas `dia_d_walk` (sin API/UI).

Límites **conocidos y declarados** (no cerrados en S2; siguen abiertos):

5. **Sin `TradingCost` / comisiones** más allá del slippage fijo en bps
   (modelo de fricción completo = no-goal hasta que se cablee).
6. **Sin `SimSignalProvider` PIT de producción** — solo protocolo + fixture
   de test; un proveedor real point-in-time queda fuera de S2.
9. **`portfolio_feedback=None` intencional** en Modo A (declarado en el
   artefacto); feedback cerrado es S5 / Modo B.
- **Salidas:** sin gobernador `RISK_OFF` / `HALTED`; sin trail watermark
  completo del worker de producción.

## No-goals

- Sustituir o mutar el walker ADR-055.
- Sustituir as-run / replay durable como fuente de verdad del libro real.
- API `/dia-d-sim` o UI en S0–S2 (entran en S3–S4).
- Auto-activar workers / LIVE / broker real.
- Presentar Modo A como prueba de calidad de estrategias sin etiqueta
  `hindsight`.
- Implementar `TradingCost` completo o proveedor de señales PIT de producción
  en S2 (solo declarados; ver límites 5–6).
