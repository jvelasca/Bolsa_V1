# Anexo económico del estudio DÍA-D ACS — política virtual explícita congelada (2026-12-20)

**Certificación técnica previa conservada:** `CERTIFIED` (`study_run_is_certifiable == True`)  
**Veredicto económico de esta pasada:** `INCONCLUSIVE` (`insufficient_closed_round_trips`; 0 round trips cerrados; `minClosedRoundTrips=2`)  
**Run nuevo:** `f429ecfabe014faba225c1f9e` (`status=completed`, `error=null`, 1279 sesiones reales)  
**Artefacto crudo nuevo:** `real-study-run-ACS-2026-12-20-economics.json` — SHA-256 `5470980483c14551429f20d9cfe9fc50fce4a49b6287ac8778d9ec237ea99a36` (3.819.936 bytes)

> Este anexo no modifica el certificado técnico previo ni los artefactos crudos anteriores. Se limita a documentar la pasada económica ejecutada con una política explícita congelada (`enabled=true`) en el payload del run, sin tocar la política activa de la cuenta (`enabled=false`) ni el código. `activationAllowed=false`; sin dinero real.

## 1. Contexto y motivo

El run certificado `06b2e42f219344c89ba17f613` emitió 13 señales BUY, pero heredó la política activa de la cuenta con `enabled=false`. `plan_v2_tick` bloqueó las entradas con `portfolio_auto_policy_disabled` antes de decidir cartera, de modo que el recorrido económico no pasó de la fase de señales.

En esta pasada se envió un `policy` explícito con `enabled=true` y los knobs del run certificado. La ruta y el worker congelan esa política dentro del run (`policyIdentity.knobs.enabled=true`) sin escribir en `PostgresPortfolioAutoPolicyStore`. No se cambió código, contrato, migraciones ni versión; no se activó ningún worker nuevo.

## 2. Parámetros congelados de la pasada

- **Valor:** ACS (`cmvqgdwd80007xn4gqshq1me7`, BME), modalidad B (`walk_forward`).
- **Ventana:** solicitada `2021-12-18` → `2026-12-18` (5 años); efectiva `2021-12-20` → `2026-12-18`, **1279 sesiones reales** (`usedTradingDays=requestedTradingDays=1279`, `truncated=false`).
- **Costes y capital:** `initialCapital=100000`, `slippageBps=5`, `seed=0`, `computeContrast=false`; `costModel` reportado `commissionBps=10`, `spreadBps=2`, `slippageBps=5` (idénticos al run certificado).
- **Política virtual congelada:** `enabled=true`, `feedbackMode=governed`, `riskBudgetPct=6.0`, `buyNotionalMax=5000.0`, `buyNotionalMin=100.0`, `cashReserveMin=0.0`, `maxPositionPct=20.0`, `minNamesTarget=3`, `sellNotionalMin=50.0`, `autoAdoptTopRank=1`, `maxOpenPositions=10`, `maxSingleNamePct=20.0`, `maxRiskPerTradePct=1.0`, `autoRotateOnDegrade=true`, `requireLabValidated=true`, `maxSectorExposurePct=40.0`; límites diario/semanal/bruto en `null`.
- **Política activa de la cuenta (GET antes y después):** `enabled=false`, `version=1`, `updatedAt=null`. Sin cambios.

## 3. Integridad y contrato de certificabilidad

- `schemaVersion=dia-d-sim-walk-v6`, `studyExperiment=walk_forward`, `honestyLabel=walk-forward`.
- `qualityGate.passed=true`; 2045 barras ACS (`2018-01-02`..`2026-12-18`); `barsSource=postgres:ohlcv_bars`; `labPoolSource=study_funnel_pit` (`labPoolTopK=3`, `labPoolMaxPerSymbol=3`).
- `windowFallback.limited=false`, `declaredGaps=[]`, `faVetoDays=0`.
- `bindingContext.ACS`: `sector="Construcción e inmobiliario"`, `sectorAsOf="2021-11-11"`, `sectorSource="cnmv_ifc_sector_classification"`, `sectorSourceVersion="CNMV-IFC-Primer-Semestre-2021"`.
- `strategyIdentity`: `strategyVersion=1`, `strategyDefinitionId="preset:bollinger_lower_bounce"`, `strategyPresetKey="bollinger_lower_bounce"`, `source="study_funnel_pit"`, `selectionMode="headless_funnel_as_of_d"`, `selectionAsOf="2021-12-20"`.
- `study_run_is_certifiable(result) == True`; `dailyCurve` con 1279 puntos; `inputHash=a4b3d72ccfc2eb3e8849562f8d0252656f59cb7298563b7fee1a36c1bd14186d`.
- `createdAt=2026-12-20T18:36:28.619396Z`, `startedAt=2026-12-20T18:36:28.638803Z`, `finishedAt=2026-12-20T18:36:29.074417Z`, `attempt=1`.

## 4. Cadena económica observada

| Etapa | Valor observado |
|---|---:|
| Señales BUY emitidas (`signalEvalStats.emittedBuys`) | 13 |
| Días con decisión de cartera (`plan_v2_tick`) | 13 |
| Decisiones totales de cartera | 13 |
| Compras aprobadas | 0 |
| Fills / fills encolados | 0 / 0 |
| Round trips cerrados | 0 |
| Posiciones abiertas finales | 0 |
| Ocurrencias `portfolio_auto_policy_disabled` | **0** (eliminado) |
| Ocurrencias `sector_unknown` (veto) | **13** |

Las 13 señales BUY se emitieron en `2022-02-22`, `2022-03-07`, `2022-05-09`, `2022-06-13`, `2022-09-26`, `2022-11-24`, `2023-05-15`, `2023-05-24`, `2023-06-22`, `2023-07-04`, `2024-01-29`, `2024-06-14` y `2024-08-07`. En cada una de esas fechas hubo exactamente 1 decisión de cartera (`decisions=1`, `daysWithDecisions=13`), con `vetoReasonCodes=["sector_unknown"]` y 0 compras aprobadas. `signalEvalStats.byReason={}`.

**Cartera y veredicto emitido por el servidor:**

- Patrimonio constante: `initialEquity=finalEquity=finalCash=100000`; `avgExposure=0`; `avgCashWeight=1.0`; `daysWithEquity=1279`; `maxDrawdownPct=0.0`.
- `netReturnPct=0.0`; `buyHoldReturnPct=299.067533`; `excessVsBuyHoldPct=-299.067533`.
- `valueVerdict.verdict="INCONCLUSIVE"`, `reason="insufficient_closed_round_trips"`, `closedRoundTrips=0`, `minClosedRoundTrips=2`, `signal=null`, `strategyVersion=1`, `strategyDefinitionId="preset:bollinger_lower_bounce"`, `proposedActions=["relab_enqueued"]`.

El veredicto `INCONCLUSIVE` es un resultado válido del contrato y no se ha alterado el run ni fabricado operaciones.

## 5. Causa exacta del fail-closed (`sector_unknown`)

La política congelada `enabled=true` resolvió por completo el bloqueo anterior: ya no aparece `portfolio_auto_policy_disabled` (0 ocurrencias) y las 13 señales entran en `plan_v2_tick` como decisiones de cartera. Sin embargo, las 13 decisiones son vetadas por la regla fail-closed `sector_unknown` porque el contexto sectorial PIT no llega a los candidatos que re-selecciona el embudo semanal:

1. `dia_d_sim_runs.py:1327-1332`: el `lab_pool` inicial recibe contexto PIT mediante `_lab_pool_with_context` (incluido `sector`/`liquidity`).
2. `dia_d_sim_runs.py:1373-1386`: `_refresh_lab_pool` devuelve `built.candidates` del embudo semanal sin volver a aplicar `_lab_pool_with_context`.
3. `dia_d_study_funnel.py:139-154`: `_candidate_from_executable` instancia `FrozenExecutableBinding(executable=..., strategy_definition_id=..., strategy_preset_key=..., strategy_version=...)` y deja `sector` y `liquidity_notional` en `None`.
4. `dia_d_sim_lab_reselect.py:206-214`: `apply_weekly_lab_rebind` reemplaza los bindings del proveedor por esos candidatos re-seleccionados.
5. `dia_d_sim_signal_provider.py:346-350`: `V2Signal.sector` se construye con `binding.sector`, que resulta `None`.
6. `trade_context.py:156-166`: `TradeContext.from_legacy` convierte `sector=None` en `sector_status=SECTOR_UNKNOWN`.
7. `portfolio_decision_engine.py:605-606`: con `PortfolioDecisionConfig.require_sector=True` (`max_sector_pct=40.0`), la entrada se rechaza con `sector_unknown`.

Por tanto, la ausencia de operaciones no es un fallo de señales ni del veredicto: es el comportamiento fail-closed del motor de cartera ante metadatos sectoriales ausentes en los candidatos semanales. El hallazgo se documenta sin cambiar código ni contrato (fuera de alcance de esta pasada).

## 6. Realimentación virtual

- `feedbackApplied=true`; entrada en `dia_d_study_feedback_journal`: **`ddj_845f4402c591e5e001977b86`**.
- `action="enqueue_relab"`, `status="applied"`, `reason="vigilance_degraded"`, `why="Veredicto inconcluso: se encola re-Lab para no dejar la operativa sin reevaluación."`, `when="2026-12-20T18:36:29Z"`.
- `before`: `status="active"`, `presetKey="price_above_sma200"`, `strategyDefinitionId="preset:price_above_sma200"`; `after`: `symbol="ACS"`, `pendingRelab=true`.
- `evidence`: `verdict="INCONCLUSIVE"`, `netReturnPct=0.0`, `usedTradingDays=1279`, `closedRoundTrips=0`, `excessVsBuyHoldPct=-299.067533`; `portfolioFeedback=[]`.
- La realimentación es estrictamente virtual: no abre posiciones reales ni arma AUTO/PAPER/SIM real.

## 7. Comparación con el run certificado `06b2e42f219344c89ba17f613`

| Métrica | Run previo certificado | Run económico nuevo |
|---|---:|---:|
| Política congelada | heredada de la activa (`enabled=false`) | explícita en payload (`enabled=true`) |
| Ventana / sesiones / costes | 1279 / `slippageBps=5` | 1279 / `slippageBps=5` (idénticos) |
| Señales BUY emitidas | 13 | 13 |
| Decisiones de cartera | 0 | **13** |
| Bloqueo dominante | `portfolio_auto_policy_disabled` | `sector_unknown` |
| Compras aprobadas / fills / round trips cerrados | 0 / 0 / 0 | 0 / 0 / 0 |
| `netReturnPct` / `buyHoldReturnPct` / exceso | 0.0 / 299.067533 / -299.067533 | 0.0 / 299.067533 / -299.067533 |
| `valueVerdict` | `INCONCLUSIVE` | `INCONCLUSIVE` |
| Certificable (`study_run_is_certifiable`) | `True` | `True` |
| Feedback virtual | `ddj_791f5688fdff26b3e0ae7da3` (`enqueue_relab`, `applied`) | `ddj_845f4402c591e5e001977b86` (`enqueue_relab`, `applied`) |

**Evidencias previas conservadas sin modificar:**

- `real-study-run-ACS-2026-12-20-post-imports.json` — SHA-256 `580bc7a8c102a20f117d44e70d772d02b276f7eb1334ddb868422ed8567535af`.
- `real-study-run-ACS-2026-12-20.json` — SHA-256 `8b1a1a6da0055b38eadd0c3f403bea7d6cac0003c4895b593587bbe88ce2dcd2`.
- `certificado-estudio-dia-d-2026-12-20.md` — SHA-256 `fc99eee3691b4c414aacc3ba56d34a9d6ce378f3a9b14f89e526a6b39236dccc`.
- `certificado-estudio-dia-d-2026-12-20.json` — SHA-256 `a2fb950ed5a38a9734ceb1c30acbe5518d6ebb871aa6eb15ce8afa703463ce1c`.
- `preflight-pit-acs-2026-12-20-post-imports.json` — SHA-256 `389f4a11717eef0196d3b9c1837d617ee1f55b0703d906ece8fd4a8af34404c7`.
- `sector-acs-pit-2026-12-20/observacion-sector-acs-pit.json` — SHA-256 `bb294c315fd100f576c6fd4fe951a1b6bd9098cf6faeb171a8db0fdd0dd36204`.
- `fa-acs-pit-2026-12-20/import-fa-acs-applied.json` — SHA-256 `e8bc365b9a5de2cef87fa613e490859a81c1fe4167b904dcbab3540b8c59835e`.

## 8. Trazabilidad de la ejecución

- **Primer intento por API local:** `POST /api/dia-d-sim/runs` encoló el run `614c829665d74272aed7d9fed` con `policy.enabled=true` y `valueSymbol=ACS`, sin tocar la política activa. El proceso dev API de larga duración (iniciado el 2026-12-19 en `a58de0f4`, con módulos previos al commit `fc19c885`) lo reclamó y falló al arrancar por `ImportError: cannot import name 'preset_catalog_version'`; el run quedó `failed` sin efectos sobre la política activa.
- **Ejecución válida con código del HEAD actual:** se ejecutó una pasada one-shot con el mismo patrón del run certificado `06b2e42f219344c89ba17f613`: `EnqueueDiaDSimRun` + reclamo atómico en la misma transacción, `run_dia_d_sim_run`, fencing y feedback dentro de la transacción. Script fuera del repo: `agent-tools/run_acs_study_economics_fresh.py` (ignorado). No se activó ni dejó ningún worker nuevo; no se modificó ningún daemon.
- **Verificación por API:** `GET /api/dia-d-sim/runs/f429ecfabe014faba225c1f9e` devolvió `status=completed`, `error=null`, `policyIdentity.knobs.enabled=true`, `bindingContext.ACS.sectorAsOf=2021-11-11`, con la misma ventana y costes que el run certificado.

## 9. Salvaguardas verificadas

- Política activa de la cuenta: `enabled=false`, `version=1`, `updatedAt=null` antes y después; sin mutación.
- `activationAllowed=false`; `autoPaperSimRealWorkers=off`; sin dinero real; solo dinero virtual.
- Sin cambios de código, migraciones, versión ni Gate 0; `dia_d_sim_pit_audit.py` intacto.
- `main` intacta en `04796120dc9148faea3963c9b0f295ce0d3a6d8b`; PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) abierta y sin fusionar; `HEAD` de código en ejecución `f40ad29b687bc7c472827080c4b079b3bedc9ec7` (solo se añaden artefactos/anexo documentales en esta pasada).
- Evidencias previas inmutables y con sus hashes originales (§7).
