# ADR-056 — Simulador DÍA-D (Sim Walk)

- **Estado:** Accepted (S0…S4.2 + S5.0 + S5.1 + **S5.2** Mode B producto + **S6** compare/promote)
- **Fecha:** 2026-12-14
- **Sellos:** `2.11.247-beta` / evidence `v2.88.247` (corrector ruff I001
  imports first-party sobre tip CPCV; padre `.246` **ROJO citado** python ruff);
  `2.11.246-beta` / evidence `v2.88.246` (corrector mypy `pool_k` +
  Mode B `LAB_SCORE_METHOD=trial_score_cpcv_v1` multi-fold ligero + docs sync;
  padre `.245` **ROJO citado** python mypy);
  `2.11.245-beta` / evidence `v2.88.245` (contract:gen + Mode B honesty roadmap:
  walk `REFERENCE_COSTS` / schema v6 / `net_reference_costs`; score holdout OOS + K penalty
  al sello; tip **ROJO citado** python mypy);
  `2.11.244-beta` / evidence `v2.88.244` (anti-spoof/`is_score` SQL; ROJO contract citado);
  `2.11.243-beta` / evidence `v2.88.243` (Mode B pool research_trials top-K + cert hardening obs 2–7);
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
     worker). Score semanal (`dia_d_sim_lab_score`):
     `LAB_SCORE_METHOD=trial_score_cpcv_v1` — media OOS de paths CPCV ligeros
     (`cpcv_groups=4`) cuando hay barras; fallback fail-closed a holdout OOS
     (25%) / IS PIT; ranking aplica **K penalty** (`0.25·log K`) si `N>1`.
     Esto **≠** LAB optimize completo (sin grid search / PBO CSCV). Con N=1
     (fallback executables) es solo filtro de elegibilidad, no competencia
     entre estrategias. Membresía del pool fija en t0 (sesgo ledger).

3. **Reloj point-in-time (S0):**
   - Decisión en `close(D)`; señales, indicadores, cupos y universo con datos
     `≤ D` (reusa `clamp_bars_as_of`).
   - Ejecución de fills en **apertura de D+1** con fricción
     `REFERENCE_COSTS` (commission + slippage + spread; alineado con score LAB).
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

7. **Contrato de métricas (S2 + S2.1 + honesty `.245`):**
   - **Métricas de run (S2):** retorno neto, max drawdown, Sharpe anualizado
     (`SHARPE_RF=0`, √252; muestra acotada por `max_trading_days`).
   - **Benchmarks:** buy & hold del universo + exceso vs B&H.
   - **Bases declaradas en artefacto:**
     - `returnBasis = net_reference_costs` — walk fills = `REFERENCE_COSTS`
       (misma fricción que score LAB).
     - `curve_basis = MTM` — curva diaria mark-to-market del libro virtual.
   - **Contraste C (opcional):** día a día vs libro real vía columnas del
     walker ADR-055 (`dia_d_walk` market/book); no muta el walker ni sustituye
     as-run.
   - **S2.1 — reparto / actividad:** turnover, hit rate, exposición media,
     concentración (HHI + maxWeight por valor y sector), histograma de vetos,
     utilización de cupos, lista de round-trips cerrados.
   - **S2.1 — decisionContrast:** diff de fills sim vs fills reales alineado
     por **día de fill** (el libro real no aporta journal `approved*`).
   - **Schema:** `SCHEMA_VERSION=dia-d-sim-walk-v6` (honesty costs; v5 =
     pre-S3/S3; v4 = S2.1; v3 = S2).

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
| S5.2+ | Pool Mode B multi-candidato (`research_trials` top-K) | Workstream A (`.243`) + anti-spoof/`is_score` SQL (`.244`) |
| Honesty | Walk `REFERENCE_COSTS` + score Mode B + `SHARPE_RF` + UI `labPoolTopK` | Sello `.245` (holdout); tip `.246` = `trial_score_cpcv_v1` |
| S6 | Comparar políticas + promote con confirmación explícita de enable | Cerrado `2.11.241` / evidence `v2.88.241` |

## Consecuencias

- Tipos S0–S3 en `dia_d_sim_walk.py` + `dia_d_sim_signal_provider.py` +
  `dia_d_sim_runs.py` + tests.
- `run_mode_a` / `run_mode_b`: libro virtual in-memory; fills en apertura D+1
  con `REFERENCE_COSTS`; `daily_curve` poblada;
  `SCHEMA_VERSION=dia-d-sim-walk-v6`; `returnBasis=net_reference_costs`;
  `should_abort` / `signal_eval_stats`.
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
  binding no rankea). Productor headless:
  `build_sim_lab_candidates_scored_on_pit_bars` (`dia_d_sim_lab_score`) —
  `LAB_SCORE_METHOD=trial_score_cpcv_v1` sobre barras PIT (`clamp_bars_as_of` +
  `_simulate_rules_strategy`/`REFERENCE_COSTS`); K penalty si pool K>1;
  fallback holdout/IS. Callers pasan el pool scored a `run_mode_b` (no
  auto-fill si `lab_candidates` vacío). Producto Mode B: el worker/pack
  construye pool top-K desde `research_trials` (`dia_d_sim_lab_pool`;
  `labPoolTopK` 1–10, default 5; membresía por `is_score` SQL as-of t0);
  fallback executables N=1 queda marcado en honesty como singleton.
  `labPoolSource` lo fija el servidor (espejo `barsSource`): cliente →
  `client_lab_candidates`; worker → `research_trials_top_k`. Pool de
  membresía fijo en t0 (sesgo ledger). `labCandidatesDigest` cubre
  `executableId` / `strategyVersion` / `paramsHash`. Feedback cerrado
  acumula evidencia walk-local por `strategy_definition_id`
  (umbral `_MIN_EVIDENCE=3`; un trip no reweight; tras `reweight_*` se
  resetea el contador de ese veredicto, no el opuesto). Sid vacío → fila
  `skipped`/`no_strategy_id` en `feedback_actions` (sin pool bajo `""`).
  Veredictos tipados `ClosedLoopVerdict = Literal["REFUTED","OOS_SUPPORTED"]`.
- Evidence [`v2.88.246`](../engineering/evidence/v2.88.246/README.md) (mypy + CPCV);
  [`v2.88.245`](../engineering/evidence/v2.88.245/README.md) (honesty);
  [`v2.88.244`](../engineering/evidence/v2.88.244/README.md) (anti-spoof);
  [`v2.88.234`](../engineering/evidence/v2.88.234/README.md) (S5.1);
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
  declarado, índice día→barra, schema v2 (S1.1); schema v3 en S2; v4 en S2.1;
  v5 pre-S3/S3; **v6** walk `REFERENCE_COSTS` (`.245`).

Cerrado en S2 (`2.11.218`) / supersede honesty (`.245`):

- **Métricas de run** (retorno neto, max DD, Sharpe ann) + B&H + exceso.
- **Contrato de bases:** `returnBasis=net_reference_costs`,
  `curve_basis=MTM` (histórico S2: `gross_slippage_bps_only` hasta tip `.244`).
- **Contraste C opcional** día a día vía columnas `dia_d_walk` (sin API/UI).

Cerrado en S2.1 (`2.11.219`):

- **`FrozenExecutableSimSignalProvider`** (límite 6 cerrado): executables
  congelados Mode A + evaluación PIT; runner headless operable.
- **Métricas de reparto/vetos/actividad** + **decisionContrast** (fill-day).
- **Notas de honestidad:** `rf=0`; cupos al día de fill + `reserved≈0`;
  stop → fill en `open(D+1)` (gap).

Límites **conocidos y declarados** (siguen abiertos):

5. ~~**Sin fricción / comisiones en fills**~~ — **cerrado en `.245`:** walk y
   score comparten `REFERENCE_COSTS` (`returnBasis=net_reference_costs`).
   **No** equivale a un `TradingCost` de broker real (ver OUT OF SCOPE `.246`).
9. **`portfolio_feedback=None` intencional** en Modo A (declarado en el
   artefacto); feedback cerrado es S5 / Modo B.
- **Salidas:** sin gobernador `RISK_OFF` / `HALTED`; sin trail watermark
  completo del worker de producción.
- **Cupos S3–S6 (contrato residual, declarado):** gasto al **día de fill**
  (no al de decisión); `reserved_buy_notional` ≈ 0 porque pending BUY se
  liquida al open D+1 antes del tick (consistente internamente; distinto del
  sistema real que reserva en la decisión).
- **Stop gap:** si el low de D toca el stop, el SELL sale a `open(D+1)`, no
  al precio del stop (conservador).
- **decisionContrast:** alinea fills (ejecución), no decide-vs-decide (no hay
  journal `approved*` durable del libro real).
- **Sizing PIT:** el proveedor no declara `execution_price` (`open(D+1)`);
  `plan_v2_tick` dimensiona a `close(D)`. El fill sigue en `open(D+1)` +
  `REFERENCE_COSTS` en el bucle (cierre de lookahead de un día en la decisión;
  tip corrector `2.11.220`).
- **Edge constant (declarado):** `edge_basis=constant_binding` — el edge del
  proveedor PIT es del binding (default 0.5); no mide ranking (Modo A).
- **signal_eval_stats:** fallos/skips por símbolo visibles en el artefacto;
  fail-closed sin inventar BUY.
- **Score Mode B ≠ LAB optimize completo:** sin grid search / PBO CSCV;
  purge/embargo del path LAB optimize siguen fuera del Sim Walk score.
- **Worker Sim Walk OFF** por defecto (`DIA_D_SIM_RUN_WORKER_ENABLED`).
- **Score cache process-local:** `_LAB_SCORE_CACHE` en
  `dia_d_sim_lab_score` — sin invalidación cross-process (aceptable mientras
  workers AUTO OFF / Sim Walk worker OFF).

### Fuera de alcance del tip `.246` (deuda residual Mode B)

El tip **`.246`** sella corrector mypy + `trial_score_cpcv_v1` (+ K penalty /
holdout-IS fallback). **No** cierra producto de fricción/cupos/cache. Deuda
explícita **OUT OF SCOPE** para `.246` (solo documentación / honesty):

| Residual | Qué falta | Next owner (post-`.246`) |
| --- | --- | --- |
| **True `TradingCost`** | Más allá de `REFERENCE_COSTS` / `net_reference_costs` (schema v6 ya declara la base) | Workstream fricción/broker costs · no reescribir walk en `.246` |
| **Cupos S3–S6 residual** | Paridad operacional: gasto al día de decisión + `reserved_buy_notional` real vs fill-day / `reserved≈0` | Workstream paridad Sim Walk ↔ worker AUTO |
| **Score cache process-local** | Invalidación cross-process / shared cache cuando worker Sim Walk ON | Workstream worker-ON · gate `DIA_D_SIM_RUN_WORKER_ENABLED` |
| LAB optimize completo | Grid / PBO CSCV / purge-embargo | No-goal Sim Walk (sigue ADR) |
| Worker ON / AUTO / LIVE | Activar motores | Ops / product gate (sigue OFF) |

Detalle stampable: [`evidence/v2.88.246/residual-out-of-scope.md`](../engineering/evidence/v2.88.246/residual-out-of-scope.md).

Cerrado en S3 (`2.11.223`):

- Tabla `dia_d_sim_runs` + API create/get/list/cancel + cancel cooperativo
  entre días; worker gated OFF.

Endurecido en S3 (`2.11.227`, obs. 1–4 del veredicto `v2.88.226`):

- `fail_exhausted` antes de `claim_next` (no tumba `running` con intentos agotados).
- Latido de lease periódico (`touch_heartbeat`) independiente del progreso por día.
- Topes del POST (símbolos / barras / bytes) + `barsSource` en artefacto.
- Status final por `result.aborted` (no por `cancelRequested` suelto).
- Worker sigue OFF; sin migración nueva (head `074`).

### Enmienda 2026-12-15 — Fase 0 (diseño, no implementado)

> Referencia sellada verificada: `v2.88.247-beta`
> (`04796120dc9148faea3963c9b0f295ce0d3a6d8b`). Esta enmienda es **prospectiva**:
> no cambia el comportamiento del tag ni implementa código. El contrato de
> cartera y el diseño completo están en
> [ADR-057](./057-cartera-auto-autonoma.md) y en el
> [diseño Cartera AUTO Fase 0](../engineering/diseno-cartera-auto-fase-0-2026-12-15.md).

**Horizonte continuo de 4–5 años:**

- El run actual sigue teniendo ventana de 12 meses por defecto,
  `max_trading_days=260` y topes de 64 símbolos/800 barras por símbolo. No es
  todavía un recorrido de cuatro a cinco años validado en una sola ejecución.
- El diseño de Fase 0 exige una simulación **continua**: un único `C_ref`
  (capital de referencia), un único libro virtual, caja, posiciones, reservas,
  `R_t`/`D_t` y feedback persistentes desde T0 hasta T1. La división interna en
  bloques solo sirve para ejecución y reanudación con checkpoint; **no** se
  implementará como cuatro simulaciones anuales independientes.
- Cada bloque deberá escribir un checkpoint durable e idempotente. Reanudar
  debe reproducir exactamente el estado anterior sin duplicar fills ni perder
  posiciones, caja o feedback. `inputHash` incluirá política congelada,
  capital, modo, T0/T1, universo PIT, costes, seed, versión de código y esquema,
  calendario y mercado, zona horaria, versiones de dependencias, versión de los
  modelos de indicadores, hashes de barras históricas, manifiesto de acciones
  corporativas y versiones de fuentes de datos. El snapshot de datos se conserva
  inmutable por hash para que una corrección retrospectiva del proveedor no
  altere la reproducción del resultado original.
- Las métricas se calcularán sobre el run completo; no se sumarán métricas de
  bloques independientes.

**Universo y sector point-in-time (precisión verificada):**

- `universe_point_in_time.py` es contrato y helpers (`UniverseMember`,
  `eligible_at`, ventanas, fail-closed).
- Existe `universe_point_in_time_catalog.py`, que obtiene disponibilidad real
  desde `ohlcv_bars`, pero `active_from/active_until` son aproximaciones y
  `sector_at` usa el sector actual del catálogo. Por tanto, **no está
  implementada todavía una fuente histórica completa** de alta/baja, cambios
  de ticker, absorciones y sector histórico.
- El DÍA-D de horizonte largo debe reconstruir la elegibilidad y el sector en
  cada fecha `D`, o declarar los huecos (`universePitGap`/`sectorPitGap`) y
  marcarlos como no certificables. Nunca se usará el universo actual como si
  hubiera existido siempre; si hay huecos sin resolver, no se declarará
  validado un resultado de cuatro años.
- **Gate explícito de Fase 3:** exige identificadores históricos estables de
  instrumentos, fechas verificables de alta y baja, cambios de ticker,
  absorciones y deslistados, sector histórico por fecha, tratamiento de splits y
  dividendos, y procedencia/cobertura temporal de las fuentes. Si falta alguno,
  el resultado queda como parcial o no certificable.

**Costes, corporativas y honestidad:**

- Se mantiene `REFERENCE_COSTS`/`net_reference_costs` como base declarada;
  `TradingCost` real de broker sigue fuera de alcance. Gaps, stops, splits,
  dividendos y deslistados deben aplicar una regla explícita y declarada
  (nunca desaparición silenciosa). El benchmark declara `benchmarkBasis`:
  preferentemente retorno total con dividendos; si solo hay precios, se etiqueta
  `price_return` y no se presenta como comparable con una cartera que percibe
  dividendos.
- Modo A = `hindsight`; Modo B = `walk-forward`. En Modo B el pool top-K queda
  fijado en T0 y `trial_score_cpcv_v1` no es LAB optimize completo (sin grid
  search/PBO CSCV). El Modo B solo evalúa la reselección entre candidatas
  conocidas en T0 y no puede incorporar candidatas posteriores; esa limitación
  de cobertura debe mostrarse en UI e informe como característica del
  experimento y acotar sus conclusiones. El replay favorable no es
  `PAPER_CONFIRMED` ni autoriza dinero real.

**Deuda de UI detectada en el tag (a cerrar en Fase 4):**

- El artefacto diario emite `fills`, `approvedBuys`, `approvedSells`,
  `exitReasonCodes`, `positions`, `cash`, `equity`, `regime`, `vetoReasonCodes`,
  `marks`, `queuedFills`, `decisions` y cupos opcionales.
- `sim-walk-model.ts` no parsea `exitReasonCodes`, `marks`, `queuedFills` ni
  cupos; `sim-walk-panel.tsx` no muestra `approvedSells`, `fills` ni motivos de
  salida. `sim-walk-compare.tsx` usa claves `totalReturn`/`maxDrawdown` que no
  coinciden con `netReturnPct`/`maxDrawdownPct` del backend.
- El diseño de Fase 0 exige corregir el parser/panel, mostrar el detalle de
  todas las compras y ventas, y sustituir el JSON crudo por una interpretación
  visual comprensible.

## No-goals

- Sustituir o mutar el walker ADR-055.
- Sustituir as-run / replay durable como fuente de verdad del libro real.
- UI del Sim Walk (cerrado en S4 / `2.11.230`; no sustituye el walker ADR-055).
- Auto-activar workers / LIVE / broker real.
- Presentar Modo A como prueba de calidad de estrategias sin etiqueta
  `hindsight`.
- Presentar `trial_score_cpcv_v1` del Sim Walk como CPCV/PBO completo del LAB
  optimize.
- Presentar el replay de los modos A/B como `PAPER_CONFIRMED` o como autorización
  de dinero real.

## Precisión de seguridad — cierre UI DÍA-D por valor (2026-12-17)

- El cierre de la UI y el flujo DÍA-D por valor (`/auto/simular-valor`) no cambia
  el estado de autorización de AUTO ni la autorización de operativa real.
- `DIA_D_SIM_RUN_WORKER_ENABLED=true` solo habilita el worker de simulación
  DÍA-D por valor: es un control independiente de `AUTO_SIMULATION_WORKER_ENABLED`
  y de los workers PAPER (`PAPER_D_EXECUTE`), que siguen apagados por defecto.
- `activationAllowed=false` se mantiene para la operativa real. Un replay
  favorable no es `PAPER_CONFIRMED` ni autoriza dinero real.
- Las verificaciones (Vitest, Pytest, E2E mock) son comprobaciones locales, no
  verificación independiente del repositorio ni certificación de CI remoto.

## Enmienda 2026-12-19 — viaje de estudio por valor

El producto `/auto/simular-valor` deja de presentarse como un replay de 12 meses /
260 días. El estudio largo usa horizonte 1 año / 5 años / máximo certificado,
gate de calidad, contrafactual sin recorte por fecha de trial, walk-forward con
embudo reconstruido ≤ D, veto FA as-of D y realimentación automática con diario.
Premisa: [viaje DÍA-D](../engineering/viaje-en-el-tiempo-dia-d-premisa-estudio-2026-12-19.md)
· [PROJECT_PREMISES §7.7](../PROJECT_PREMISES.md). Mode B CPCV-lite **no** se
presenta como Lab completo.

## Enmienda 2026-12-21 — salidas one-shot T1/T2 y salida de estrategia congelada

Corrección SAN DÍA-D (bug económico de ventas parciales repetidas) y cableado
de la regla de salida de la estrategia activa:

- **Estado de posición persistido cada tick:** tras `plan_v2_position_outcome`
  se guarda `outcome.position` en `positions_state` antes de aplicar el
  `new_stop`; así se conservan MFE/MAE, `highWatermark`, `target1_achieved_at`
  y `target2_achieved_at`, y `ExitPlan` no vuelve a disparar T1/T2 por precio
  por encima del objetivo.
- **Fill SELL coherente con el libro virtual:** se concilia la cantidad vendida
  con `apply_position_reduce` pasando `mark_target1_achieved` /
  `mark_target2_achieved` según `target_1`/`target_2` en
  `exitReasonCodes`; residuos ≤ `1e-4` se liquidan y se eliminan de posición y
  de `positions_state`. T1/T2 se ejecutan una sola vez según `ExitPolicy`
  (`moderate` 30%/30 % del resto; `conservative` 50 %/100 % del resto), con
  stop estructural y trailing como suelo garantista.
- **Salida de la estrategia que abrió la posición:** el proveedor congela el
  `executable` de la estrategia en la entrada (`position_strategy` por
  símbolo). Mientras la posición sigue viva se evalúa su regla `exits` sobre
  barras PIT cerradas (`evaluate_strategy_exit`) y, si dispara evento `exit`,
  se pasa `thesis_invalid=True` a `plan_v2_position_outcome`; el motivo primario
  resultante es `thesis_invalidation` (venta total), sin desactivar
  stop/T1/T2/trailing. Sin barras suficientes o error ⇒ fail-closed (`False`).
- **Trailing:** `compute_trail_stop` + `is_trail_armed` alimentan
  `trail_hint`/`trail_stop` de `plan_v2_position_outcome`, de modo que el
  `PROTECT` propone el stop ratchet en `current_stop` (paridad con
  `auto_investment_system`).
- **Rotación semanal:** la reselección de #1 en Modo B aplica **solo a nuevas
  entradas**; una posición abierta conserva la estrategia y regla de salida con
  las que nació hasta cerrarla. Cada cambio de binding se registra en
  `SimRunArtifact.rotation_events` (serializado como `rotationEvents`), con
  `appliesTo=new_entries_only` y `openPositionsRetainEntryStrategy=true`.
- **Honestidad:** sigue siendo dinero virtual, workers AUTO/PAPER OFF; los
  motivos de salida pueden incluir `trail` como motivo secundario cuando el
  trailing está armado (la precedencia `EXIT_REASON_PRECEDENCE` fija el primario:
  stop > tesis > T1 > T2 > trail).

## Enmienda 2026-12-21 — realimentación sobre posición abierta y escalera en DECISIÓN

- **Recomendación explícita `HOLD`/`REDUCE`/`EXIT`/`NO_OPEN_POSITION`:** para un
  run certificable, `persist_study_feedback_after_run` lee la posición abierta
  real (sin mutarla) y construye `openPositionRecommendation` con la estrategia
  #1 del estudio, el estado FA y la posición (`PositionState`/`TradePlan`). Se
  añade al resultado del run y como asiento `open_position_advice` (estado
  `proposed`) en el diario durable.
- **Posición sin plan (`OPEN_UNPROTECTED`):** si faltan `currentStop`/T1/T2 se
  declara la advertencia y se propone una escalera de emergencia virtual (stop
  −5 % y T1/T2 a 1R/2R sobre ese riesgo, trailing tras T1 y salida por
  invalidación de tesis). La recomendación es solo journalizada: no modifica la
  posición ni crea órdenes.
- **DECISIÓN y simulador:** `DecisionDiaDFeedbackSummary` y
  `ValueDiaDFeedbackPanel` muestran la acción recomendada, el motivo, la
  advertencia de protección ausente y los niveles/escalera; el candado virtual
  (`activationAllowed=false`) permanece visible.

## Enmienda 2026-12-21 — aislamiento del feedback del estudio y preflight fail-closed

- **Aislamiento H1:** el feedback que persiste `persist_study_feedback_after_run`
  construye la señal con `strategy_definition_id=None`, de modo que
  `portfolio_auto_feedback` escribe freeze/peso/pendingRelab por
  `instrument_id` y no por `strategyDefinitionId`. El comportamiento global del
  motor para los demás productores no cambia. Los eventos legados del estudio
  con alcance por preset (`strategyDefinitionId` no vacío y `detail` con prefijo
  `dia_d_study:`) de un instrumento/cuenta pueden retirarse con el CLI
  `apps/api-python/scripts/dia_d_bbva_feedback_cleanup.py`. El dry-run es por
  defecto y usa conexión de solo lectura; `--apply` exige transacción escribible
  (`SHOW transaction_read_only`), bloquea el snapshot con
  `load_feedback_state(..., for_update=True)`, borra solo los IDs seleccionados,
  repliega el snapshot completo de la cuenta y reconcilia tras el commit (IDs
  borrados ausentes, preservados presentes, cero residuos objetivo, snapshot igual
  al refold y cursor correcto). Los eventos nuevos del estudio ya aislados por
  instrumento (`strategyDefinitionId` nulo), los de otros instrumentos/productores
  que compartan preset y el diario `dia_d_study_feedback_journal` no se tocan; los
  presets compartidos pueden seguir presentes en el estado global por esos eventos
  válidos de otros instrumentos. La integración PostgreSQL real sobre BD scratch
  cubre dry-run sin escritura, apply selectivo, reconciliación e idempotencia y se
  ejecuta en el job `dia-d-feedback-pg` de Python CI.
- **Preflight H2 fail-closed:** la UI de `/auto/simular-valor` solo habilita el
  lanzamiento con `preflightQ.isSuccess && preflight !== null && preflight.ok === true`
  (loading, `null`, error y `ok=false` bloquean). `POST /api/v1/dia-d-sim/runs`
  aplica la comprobación equivalente para runs con `valueSymbol` reutilizando
  `collect_pit_preflight_report` y responde `409 pit_preflight_blocked` antes de
  encolar si el PIT no es certificable.
- El paquete BBVA ya publicado no se regenera ni modifica; la evidencia
  histórica conserva sus SHA-256.
