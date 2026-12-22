# Acta de cierre del estudio DÍA-D SAN (2026-12-21)

> **Resultado:** Banco Santander (`SAN`) queda habilitado para el Viaje DÍA-D walk-forward desde `2021-12-21` con datos PIT oficiales y ejecución de salidas corregida. La pasada económica definitiva termina con dictamen **`REFUTED`** (`negative_net_return`), **no aprobada para operar**. La recomendación de posición abierta es virtual (`EXIT`, `virtualOnly=true`) y no modifica posiciones ni emite órdenes reales.

## 1. Objeto y premisas

Cerrar el diagnóstico y la corrección del fallo de SAN en DÍA-D (`pit_sector_missing:SAN`), reparar la ejecución de salidas parciales T1/T2 en Sim Walk, cablear las reglas de salida de la estrategia activa con `PositionManager`/`TradePlan` y cerrar la realimentación sobre una posición abierta.

Se mantienen las premisas del producto (`docs/PROJECT_PREMISES.md` §6 y §7.7; `docs/engineering/viaje-en-el-tiempo-dia-d-premisa-estudio-2026-12-19.md`):

- **P1**: operativa ganadora en timeframe diario, con evidencia de rentabilidad/expectancy.
- **P2**: entrada y salida (stop, T1/T2 y trailing) explícitas; si falta un dato se declara «Sin dato todavía».
- **P3**: estrategia e indicadores optimizados visibles y justificados.
- **P4**: evaluación DÍA-D declarado vs ejecutado vs OOS; un replay favorable no es PAPER ni dinero real.
- **Regla dura**: dinero virtual, workers AUTO/PAPER OFF, sin órdenes reales ni retrofechado de datos PIT.

## 2. Fase 1 — Datos PIT oficiales de SAN

- **Sector PIT**: CNMV, *Información económica y financiera de las entidades con valores admitidos en mercados regulados españoles. Primer semestre 2021*, p. 11, bloque `ENTIDADES FINANCIERAS` → `BANCO SANTANDER`.
  - `as_of="2021-11-11"`, `sector="Entidades Financieras"`, `source="cnmv_ifc_sector_classification"`.
  - PDF oficial con SHA-256 `2e945e435ac9a22c631e5718801f3927184b82e3d34cb31cf50a24001ecc58df`; `retrieved_at` real `2026-12-20T13:23:47Z`.
  - Evidencia: [sector-san-pit-2026-12-21](sector-san-pit-2026-12-21/) y [observacion-sector-san-pit.json](sector-san-pit-2026-12-21/observacion-sector-san-pit.json).
- **FA PIT v2**: Cuentas Anuales Consolidadas auditadas de Banco Santander (Informes 2021–2025) con fecha oficial de publicación CNMV IFA por ejercicio:
  - FY2020 `2021-02-23`; FY2021 `2022-02-25`; FY2022 `2023-02-28`; FY2023 `2024-02-19`; FY2024 `2025-02-28`; FY2025 `2026-02-25`.
  - 18 filas v2 fusionadas (6 balance, 6 income, 6 cashflow), 0 conflictos y 0 rechazos; cobertura `evaluate_fa_as_of` en 1.317 sesiones: `missing=0`, `distress=0`, `ok=1317`.
  - Evidencia: [fa-san-pit-2026-12-21/README.md](fa-san-pit-2026-12-21/README.md), [fa-san-pit-import.json](fa-san-pit-2026-12-21/fa-san-pit-import.json), [import-fa-san-applied.json](fa-san-pit-2026-12-21/import-fa-san-applied.json).
- **Preflight de calidad PIT**: [preflight-pit-san-2026-12-21.json](preflight-pit-san-2026-12-21.json) devuelve `ok=true`, `gaps=[]`, sector PIT `2021-11-11`, 40 sesiones válidas desde `2021-12-21`, ADV20 `160.371.119,87 €`.
- La UI de simulación muestra el preflight, bloquea el lanzamiento si no pasa el gate y distingue ventana solicitada vs efectiva; el error `pit_sector_missing` deja de ser un fallo opaco.

## 3. Fase 2 — Salidas one-shot T1/T2 en Sim Walk

Cambios en `packages/py/application/src/bolsa_application/dia_d_sim_walk.py`:

- Se persiste `positions_state[symbol] = outcome.position` en cada tick de gestión, conservando MFE/MAE, `highWatermark` y las marcas `target1_achieved_at` / `target2_achieved_at`.
- El `new_stop` se aplica sobre la posición persistida, no sobre una copia efímera.
- Al liquidar un SELL se propagan `mark_target1_achieved` / `mark_target2_achieved` a `apply_position_reduce`; T1 y T2 se ejecutan una sola vez según la política de salida.
- Las posiciones residuales por debajo de `1e-4` acciones se eliminan para evitar «polvo» contable.
- Regresiones añadidas en `packages/py/application/tests/test_dia_d_sim_walk.py`.

## 4. Fase 3 — Reglas de salida de la estrategia activa

- `position_strategy[symbol]` congela el ejecutable de la estrategia que abrió la posición.
- `evaluate_strategy_exit` (en `dia_d_sim_signal_provider.py`) evalúa las reglas declarativas `exits` sobre barras PIT cerradas; una señal de salida dispara `thesis_invalid=True` y produce `thesis_invalidation`.
- Stop estructural, T1/T2 y trailing se mantienen como suelos garantistas; la rotación semanal de #1 aplica a nuevas entradas y queda registrada en el artefacto.
- Documentado en `docs/adr/056-dia-d-sim-walk.md` (enmienda 2026-12-21).
- En la pasada SAN se observan códigos de salida reales de estrategia: `target_1=4`, `target_2=3`, `structural_stop=4`, `trail=5`, `thesis_invalidation=3` sobre 13 fills SELL.

## 5. Fase 4 — Realimentación de posición abierta y DECISIÓN

- `build_open_position_recommendation` en `dia_d_study_feedback.py` genera una recomendación accionable (`HOLD`/`REDUCE`/`EXIT`/`NO_OPEN_POSITION`) a partir de la posición abierta, la estrategia #1 y el estado FA.
- Para posiciones sin stop/T1/T2 (`OPEN_UNPROTECTED`) propone una escalera de emergencia virtual: stop −5 %, T1/T2 a 1R/2R, trailing tras T1 e invalidación por regla de estrategia.
- La recomendación se proyecta en `latest_value_feedback`, en la ruta `/api/v1/dia-d-sim/value-feedback/latest` y en `latest_value_feedback` del repositorio; se muestra en `DecisionDiaDFeedbackSummary` (DECISIÓN) y `ValueDiaDFeedbackPanel` (simulador).
- Recomendación SAN verificada: posición manual abierta de 100 acciones a `10,55 €`, sin plan (`tradePlanId=manual-0db2366feb2149ad9a9a26fd7`), marca `9,431 €`; acción **`EXIT`** porque la marca ya ha perforado el stop propuesto `10,0225 €`. Escalera: stop `10,0225 €`, T1 `11,0775 €` (reducir 30 %), T2 `11,605 €` (reducir 30 % del resto), trailing `1,0×R` tras T1 e invalidación por `bollinger_upper_breakout`. Declara `mutatesPosition=false`, `createsOrders=false`, `virtualOnly=true`.
- Journal de realimentación: 4 entradas, incluida `open_position_advice` con `action=EXIT`; el resto registra `reweight_down`, `freeze_buys` y `enqueue_relab` por `dia_d_refuted`.

## 6. Fase 5 — Verificación económica e interfaz

### 6.1 Pasada económica definitiva

- **Run:** `20e7643b5785456fa786ce2c8`, `status=completed`, `qualityGate.passed=true` (`venue=BME`, 1.421 barras, `gaps=[]`, ratio ajuste 1.0).
- **Artefacto crudo:** [real-study-run-SAN-2026-12-21-economics.json](real-study-run-SAN-2026-12-21-economics.json), 4.042.485 bytes; SHA-256 `9ea5770b504e90bf6d6e39e1b9e27bb92c29116b00e15b0cf62b5db9cf19f766` en checkout Windows.
- **Ventana:** solicitada `2021-12-21 → 2026-12-21`, efectiva `2021-12-21 → 2026-12-21`, 1.279 sesiones; sin fallback (`limited=false`).
- **Embudo/rotaciones:** 48 eventos de rotación semanal; FA con 0 días de veto; `barsSource=postgres:ohlcv_bars`; estrategia #1 inicial `preset:bollinger_upper_breakout`.
- **Ejecución:** 20 fills (`7 BUY`, `13 SELL`) sin ventas parciales repetidas; 13 lotes cerrados; libro final vacío (`positions={}`, `queuedFills=[]`), sin polvo residual.
- **Métricas:** `netReturnPct=-0.035984`, `buyHoldReturnPct=269.192458`, exceso `-269.228442` p.p.; `maxDrawdownPct=1.117397`; `sharpeRatio=-0.01412`; `hitRate=0.615385`; costes de referencia con comisión 10 bps + slippage 5 bps + spread 2 bps.
- **Dictamen:** **`REFUTED`**, motivo `negative_net_return`, 13 lotes cerrados (mínimo 2), acciones propuestas `dia_d_refuted` y `relab_enqueued`.
- **Primera pasada exploratoria:** `75da5cf7c3d34e0089a5e9283` quedó `INCONCLUSIVE` (`insufficient_closed_round_trips`, sin fills); se conserva como [real-study-run-SAN-2026-12-21.json](real-study-run-SAN-2026-12-21.json). La pasada definitiva es la de `20e7643b5785456fa786ce2c8`.
- **Lanzamiento desde UI:** run `c5ed85ac3b18495aadbe5f824`, `status=completed`, 1.279 sesiones, mismo `netReturnPct=-0.035984`, `REFUTED` y 13 fills SELL.

### 6.2 Evidencia de interfaz (Playwright)

- [san-ui-decision-feedback-2026-12-21.png](san-ui-decision-feedback-2026-12-21.png): panel DECISIÓN (`/trading?symbol=SAN`, sección «Seguimiento del día») con veredicto, estratos de realimentación y tarjeta de posición abierta con estado `OPEN_UNPROTECTED`, niveles y escalera virtual de 5 pasos.
- [san-ui-simulator-preflight-2026-12-21.png](san-ui-simulator-preflight-2026-12-21.png): preflight de calidad PIT de SAN en `/auto/simular-valor?symbol=SAN`.
- [san-ui-simulator-running-2026-12-21.png](san-ui-simulator-running-2026-12-21.png): ejecución en curso con progreso y etiqueta walk-forward.
- [san-ui-simulator-summary-2026-12-21.png](san-ui-simulator-summary-2026-12-21.png): resumen final del viaje.
- [san-ui-simulator-feedback-2026-12-21.png](san-ui-simulator-feedback-2026-12-21.png): panel de realimentación del simulador con recomendación de posición abierta y escalera virtual.

### 6.3 Pruebas y estática

- `pytest`: **157** pruebas superadas (incluye regresiones de Sim Walk, signal provider, feedback, ruta de realimentación y contrato de la API).
- `vitest`: **84** pruebas superadas (incluye DECISIÓN, feedback del simulador, modelo walk-forward, preflight y componentes de auto-simulación).
- `ruff check`, `mypy` y `tsc --noEmit`: **0 errores**.

## 7. Salvaguardas y conclusión

- Dinero virtual; sin órdenes reales ni mutación de posiciones desde la recomendación (`mutatesPosition=false`, `createsOrders=false`); workers AUTO/PAPER permanecen apagados.
- Sin retrofechado: el sector usa la fecha oficial de publicación CNMV `2021-11-11` y el FA usa `availableAt` oficial por ejercicio; `retrieved_at` conserva la fecha real de captura.
- El fallo que impedía simular SAN desde `2021-12-21` está corregido y verificado en API y UI.
- La operativa simulada de SAN en este experimento queda **económicamente refutada** por retorno neto negativo y muy inferior a comprar y mantener; no hay base para activar operativa real con estos parámetros.
- La realimentación del viaje deja la advertencia de protección ausente y una escalera de salida virtual accionable para la posición abierta existente; cualquier decisión de ejecución real queda fuera de este cierre virtual.
