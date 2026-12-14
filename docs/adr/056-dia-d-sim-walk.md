# ADR-056 — Simulador DÍA-D (Sim Walk)

- **Estado:** Accepted (S0…S4.2 + S5.0 + S5.1 + **S5.2** Mode B producto + **S6** compare/promote)
- **Fecha:** 2026-12-14
- **Sellos:** `2.11.243-beta` / evidence `v2.88.243` (Mode B pool research_trials top-K + cert hardening obs 2–7);
  `2.11.242-beta` / evidence `v2.88.242` (corrector tsc SimWalkCompare; `.241` ROJO citado);
  `2.11.241-beta` / evidence `v2.88.241` (cierre ADR-056: S5.2+S6+deuda fencing/policy);
  `2.11.240-beta` / evidence `v2.88.240` (S5.1 productor score PIT headless);
  `2.11.239-beta` / evidence `v2.88.239` (S5.1 evidencia por veredicto + skip sid vacío);
  `2.11.238-beta` / evidence `v2.88.238` (S5.1 honesty score+evidencia + Redis aclose);
  `2.11.237-beta` / evidence `v2.88.237` (corrector pytest Redis close);
  `2.11.236-beta` / evidence `v2.88.236` (corrector mypy Redis from_url; tag ROJO citado pytest);
  `2.11.235-beta` / evidence `v2.88.235` (corrector ruff F401; tag ROJO citado mypy);
  `2.11.234-beta` / evidence `v2.88.234` (S5.1 LAB PIT + closed-loop; tag ROJO citado);
  `2.11.233-beta` / evidence `v2.88.233` (S5.0 Mode B skeleton);
  `2.11.232-beta` / evidence `v2.88.232` (S4.2 freeze política al encolar);
  `2.11.231-beta` / evidence `v2.88.231` (S4.1 política servidor / poll / cancel);
  `2.11.230-beta` / evidence `v2.88.230` (S4 UI);
  `2.11.229-beta` / evidence `v2.88.229` (S3 barsSource servidor + fencing);
  `2.11.228-beta` / evidence `v2.88.228` (corrector ruff I001 harden);
  `2.11.227-beta` / evidence `v2.88.227` (S3 harden obs. 1–4);
  `2.11.223-beta` / evidence `v2.88.223` (pre-S3 + S3);
  `2.11.220-beta` / evidence `v2.88.220` (CI + sizing PIT);
  `2.11.219-beta` / evidence `v2.88.219` (S2.1);
  `2.11.218-beta` / `v2.88.218` (S2);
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
   - **Modo B** (`walk-forward`, fase S5): reselección LAB semanal con datos
     `≤ D` sobre un **pool top-K de `research_trials`** por símbolo (pack /
     worker). El score semanal es `trial_score` PIT in-sample
     (`score_sim_lab_candidates_on_pit_bars`) — **≠ CPCV/OOS**. Con N=1
     (fallback executables) es solo filtro de elegibilidad, no competencia
     entre estrategias.

3. **Reloj point-in-time (S0):**
   - Decisión en `close(D)`; señales, indicadores, cupos y universo con datos
     `≤ D` (reusa `clamp_bars_as_of`).
   - Ejecución de fills en **apertura de D+1** + slippage fijo en bps
     (modelo por liquidez = no-goal S0–S2.1).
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

7. **Contrato de métricas (S2 + S2.1):**
   - **Métricas de run (S2):** retorno neto, max drawdown, Sharpe anualizado
     (`rf=0`, √252; muestra acotada por `max_trading_days`).
   - **Benchmarks:** buy & hold del universo + exceso vs B&H.
   - **Bases declaradas en artefacto:**
     - `return_basis = gross_slippage_bps_only` — retorno neto de fricción =
       slippage fijo en bps; **sin** `TradingCost`/comisiones (límite 5).
     - `curve_basis = MTM` — curva diaria mark-to-market del libro virtual.
   - **Contraste C (opcional):** día a día vs libro real vía columnas del
     walker ADR-055 (`dia_d_walk` market/book); no muta el walker ni sustituye
     as-run.
   - **S2.1 — reparto / actividad:** turnover, hit rate, exposición media,
     concentración (HHI + maxWeight por valor y sector), histograma de vetos,
     utilización de cupos, lista de round-trips cerrados.
   - **S2.1 — decisionContrast:** diff de fills sim vs fills reales alineado
     por **día de fill** (el libro real no aporta journal `approved*`).
   - **Schema:** `SCHEMA_VERSION=dia-d-sim-walk-v5` (pre-S3/S3; v4 = S2.1; v3 = S2).

8. **Proveedor PIT (S2.1):** `FrozenExecutableSimSignalProvider` evalúa
   executables congelados Mode A con `evaluate_strategy_last_bar` sobre barras
   `≤ D`. Runner headless `v2_219_dia_d_sim_walk_s21.py` (demo / pack JSON / BD).
   Pre-S3 (`2.11.223`): `edge_basis=constant_binding` declarado; `signal_eval_stats`
   acumula motivos de skip/fallo por símbolo (fail-closed sin BUY inventado).

9. **Fases:**

| Fase | Contenido | Estado |
|------|-----------|--------|
| S0 | Reloj PIT, inputs, hash, etiqueta honestidad, tests no-lookahead | `2.11.215` |
| S1 | Bucle headless Modo A + libro virtual + fill D+1 | `2.11.216` |
| S1.1 | Paridad: cupos + SELL PositionManager + régimen PIT + fail-closed parcial + honestidad artefacto | `2.11.217` |
| S2 | Métricas, benchmarks, contraste libro real día a día | `2.11.218` |
| S2.1 | Proveedor PIT prod + métricas reparto/vetos + decision-diff + runner headless | `2.11.219` |
| S3 | Trabajo async, tabla runs, API create/get/cancel | Cerrado `2.11.229` / evidence `v2.88.229` (PASS) |
| S4 | UI lanzamiento / reproductor / detalle | `2.11.230` / evidence `v2.88.230` |
| S4.1 | Política activa en servidor, selector saved, poll cap, cancel | `2.11.231` / evidence `v2.88.231` |
| S4.2 | Congelar política activa/saved en el POST (reproducibilidad) | `2.11.232` / evidence `v2.88.232` |
| S5.0 | Modo B skeleton headless (rebind stub + feedback in-memory) | `2.11.233` / evidence `v2.88.233` |
| S5.1 | Modo B LAB PIT semanal + feedback cerrado mid-walk (headless) | `2.11.234` / evidence `v2.88.234` |
| S5.2 | API/UI `mode=B` + banner walk-forward + pack PIT | Cerrado `2.11.241` / evidence `v2.88.241` |
| S5.2+ | Pool Mode B multi-candidato (`research_trials` top-K) | Workstream A (`.243`) + anti-spoof/`is_score` SQL (post-`.243` / evidence `v2.88.244`) |
| S6 | Comparar políticas + promote con confirmación explícita de enable | Cerrado `2.11.241` / evidence `v2.88.241` |

## Consecuencias

- Tipos S0–S3 en `dia_d_sim_walk.py` + `dia_d_sim_signal_provider.py` +
  `dia_d_sim_runs.py` + tests.
- `run_mode_a`: libro virtual in-memory; fills en apertura D+1 + slippage bps;
  `daily_curve` poblada; `SCHEMA_VERSION=dia-d-sim-walk-v5`; `should_abort` /
  `signal_eval_stats`.
- S3: migración `074_dia_d_sim_runs`; API `/dia-d-sim/runs`; worker
  `DIA_D_SIM_RUN_WORKER_ENABLED` OFF por defecto; harden
  `fail_exhausted` / lease / caps / `barsSource` / `aborted` (`2.11.227`);
  servidor fija origen de barras + fencing de intento (`2.11.229`).
- Promote comunica desarme (`armed=false` + mensaje reactivar PUT).
- `simulate_saved_policy` permanece smoke de 1 tick; la UI no debe presentarlo
  como evaluación de estrategia.
- S4: UI AUTO · Sistema `?tab=sim-walk` consume `/dia-d-sim/runs`; banner
  hindsight siempre visible; reproductor sobre `dailyCurve`; worker OFF honesto.
- S4.1: el cliente no copia la política activa; el worker la resuelve; selector
  de saved + 404 en POST; polling acotado; cancel con error.
- S4.2: el POST congela knobs de la activa (o saved) en el payload; el worker
  solo actúa de respaldo para filas legacy sin `policy`.
- S5.0: `run_mode_b` headless con rebind semanal stub + `portfolioFeedback`
  in-memory; API/UI siguen Mode A; notas declaran stub (no LAB real).
- S5.1: rebind semanal LAB PIT (`dia_d_sim_lab_reselect`) + feedback cerrado
  (round-trip → `apply_feedback_signal_sync`); stub solo legacy; API/UI Mode A.
  Ranking solo por `SimLabCandidate.score` (fail-closed sin score; edge del
  binding no rankea; ≠ CPCV prod). Productor headless v1:
  `build_sim_lab_candidates_scored_on_pit_bars` (`dia_d_sim_lab_score`) —
  `trial_score` single-window sobre barras PIT (`clamp_bars_as_of` +
  `_simulate_rules_strategy`/`REFERENCE_COSTS`); callers pasan el pool
  scored a `run_mode_b` (no auto-fill si `lab_candidates` vacío). Producto
  Mode B: el worker/pack construye pool top-K desde `research_trials`
  (`dia_d_sim_lab_pool`; `labPoolTopK` 1–10, default 5; membresía por
  `is_score` SQL as-of t0); fallback executables N=1 queda marcado en
  honesty como singleton. `labPoolSource` lo fija el servidor (espejo
  `barsSource`): cliente → `client_lab_candidates`; worker →
  `research_trials_top_k`. Pool de membresía fijo en t0 (sesgo ledger;
  ≠ CPCV/OOS). `labCandidatesDigest` cubre `executableId` /
  `strategyVersion` / `paramsHash`. Feedback
  cerrado acumula evidencia walk-local por `strategy_definition_id`
  (umbral `_MIN_EVIDENCE=3`; un trip no reweight; tras `reweight_*` se
  resetea el contador de ese veredicto, no el opuesto). Sid vacío → fila
  `skipped`/`no_strategy_id` en `feedback_actions` (sin pool bajo `""`).
  Veredictos tipados `ClosedLoopVerdict = Literal["REFUTED","OOS_SUPPORTED"]`.
- Evidence [`v2.88.234`](../engineering/evidence/v2.88.234/README.md) (S5.1);
  [`v2.88.233`](../engineering/evidence/v2.88.233/README.md) (S5.0);
  [`v2.88.232`](../engineering/evidence/v2.88.232/README.md) (S4.2);
  [`v2.88.231`](../engineering/evidence/v2.88.231/README.md) (S4.1);
  [`v2.88.230`](../engineering/evidence/v2.88.230/README.md) (S4 UI);
  [`v2.88.229`](../engineering/evidence/v2.88.229/README.md) (S3 post-228);
  [`v2.88.227`](../engineering/evidence/v2.88.227/README.md) (S3 harden);
  [`v2.88.223`](../engineering/evidence/v2.88.223/README.md) (S3);
  S2.1 en [`v2.88.219`](../engineering/evidence/v2.88.219/README.md).

## Límites conocidos de S1/S1.1/S2/S2.1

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
  declarado, índice día→barra, schema v2 (S1.1); schema v3 en S2; v4 en S2.1.

Cerrado en S2 (`2.11.218`):

- **Métricas de run** (retorno neto, max DD, Sharpe ann) + B&H + exceso.
- **Contrato de bases:** `return_basis=gross_slippage_bps_only`,
  `curve_basis=MTM`.
- **Contraste C opcional** día a día vía columnas `dia_d_walk` (sin API/UI).

Cerrado en S2.1 (`2.11.219`):

- **`FrozenExecutableSimSignalProvider`** (límite 6 cerrado): executables
  congelados Mode A + evaluación PIT; runner headless operable.
- **Métricas de reparto/vetos/actividad** + **decisionContrast** (fill-day).
- **Notas de honestidad:** `rf=0`; cupos al día de fill + `reserved≈0`;
  stop → fill en `open(D+1)` (gap).

Límites **conocidos y declarados** (siguen abiertos tras S2.1):

5. **Sin `TradingCost` / comisiones** más allá del slippage fijo en bps
   (modelo de fricción completo = no-goal hasta que se cablee).
9. **`portfolio_feedback=None` intencional** en Modo A (declarado en el
   artefacto); feedback cerrado es S5 / Modo B.
- **Salidas:** sin gobernador `RISK_OFF` / `HALTED`; sin trail watermark
  completo del worker de producción.
- **Atribución de cupos:** gasto al **día de fill** (no al de decisión);
  `reserved_buy_notional` ≈ 0 porque pending BUY se liquida al open D+1 antes
  del tick (consistente internamente; distinto del sistema real que reserva
  en la decisión).
- **Stop gap:** si el low de D toca el stop, el SELL sale a `open(D+1)`, no
  al precio del stop (conservador).
- **decisionContrast:** alinea fills (ejecución), no decide-vs-decide (no hay
  journal `approved*` durable del libro real).
- **Sizing PIT:** el proveedor no declara `execution_price` (`open(D+1)`);
  `plan_v2_tick` dimensiona a `close(D)`. El fill sigue en `open(D+1)` +
  slippage bps en el bucle (cierre de lookahead de un día en la decisión;
  tip corrector `2.11.220`).
- **Edge constant (declarado):** `edge_basis=constant_binding` — el edge del
  proveedor PIT es del binding (default 0.5); no mide ranking (Modo A).
- **signal_eval_stats:** fallos/skips por símbolo visibles en el artefacto;
  fail-closed sin inventar BUY.

Cerrado en S3 (`2.11.223`):

- Tabla `dia_d_sim_runs` + API create/get/list/cancel + cancel cooperativo
  entre días; worker gated OFF.

Endurecido en S3 (`2.11.227`, obs. 1–4 del veredicto `v2.88.226`):

- `fail_exhausted` antes de `claim_next` (no tumba `running` con intentos agotados).
- Latido de lease periódico (`touch_heartbeat`) independiente del progreso por día.
- Topes del POST (símbolos / barras / bytes) + `barsSource` en artefacto.
- Status final por `result.aborted` (no por `cancelRequested` suelto).
- Worker sigue OFF; sin migración nueva (head `074`).

## No-goals

- Sustituir o mutar el walker ADR-055.
- Sustituir as-run / replay durable como fuente de verdad del libro real.
- UI del Sim Walk (cerrado en S4 / `2.11.230`; no sustituye el walker ADR-055).
- Auto-activar workers / LIVE / broker real.
- Presentar Modo A como prueba de calidad de estrategias sin etiqueta
  `hindsight`.
- Implementar `TradingCost` completo en S2.1 (sigue declarado; ver límite 5).
