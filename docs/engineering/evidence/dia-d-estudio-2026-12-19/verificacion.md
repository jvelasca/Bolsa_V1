# Verificación DÍA-D estudio por valor — 2026-12-19

Pasada local sobre el árbol de trabajo. Cifras medidas en esta corrida; no es un sello de versión. Worker SIM, PAPER y AUTO real permanecen apagados. `activationAllowed=false`. Cartera AUTO 4–5 años sigue fuera de alcance.

## Cierre documental del estudio DÍA-D ACS (2026-12-21)

Cierre del estudio virtual de ACS como **`REFUTED`** (`lags_buy_and_hold`) para este experimento, no aprobado para operar. PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) permanece `OPEN` y sin fusionar como evidencia histórica; `main` intacta en `04796120dc9148faea3963c9b0f295ce0d3a6d8b`.

- **Acta:** [acta-cierre-estudio-dia-d-acs-2026-12-21.md](acta-cierre-estudio-dia-d-acs-2026-12-21.md).
- **Evidencia de referencia:** [anexo-economico-estudio-dia-d-acs-2026-12-20.md](anexo-economico-estudio-dia-d-acs-2026-12-20.md) §10 y §10.4.1; run `d70befca33c34fd9993edd731` (`completed`, `qualityGate.passed=true`, `netReturnPct=0,392792` frente a `buyHoldReturnPct=299,067533`, `avgExposure=0,001233`); 265 de 530 entradas de `studyFunnelHistory` con `bindingContextApplied=true` y digest `511d6a67…650e04`.
- **Salvaguardas:** política activa `enabled=false` (`version=1`, `updatedAt=null`), `activationAllowed=false`, AUTO/PAPER/SIM real apagados, sin workers nuevos, solo dinero virtual; sin motivo técnico para activar workers ni fusionar automáticamente el PR.
- **Trazabilidad remota del cierre:** acta y esta sección publicadas en el commit documental `72e05de42738c77b926a01ea6c3785170a93fc44` (`feat/dia-d-por-valor-simulador`), CI 5/5 en `success`: Python CI ([50759952164](https://github.com/jvelasca/Bolsa_V1/actions/runs/50759952164)), Frontend CI ([50759952194](https://github.com/jvelasca/Bolsa_V1/actions/runs/50759952194)), Optimize lab ([50759952115](https://github.com/jvelasca/Bolsa_V1/actions/runs/50759952115)), Fase 2 scientific ([50759952181](https://github.com/jvelasca/Bolsa_V1/actions/runs/50759952181)) y Gitleaks ([50759952160](https://github.com/jvelasca/Bolsa_V1/actions/runs/50759952160)). Comentario de cierre en PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133): [issuecomment-7906293257](https://github.com/jvelasca/Bolsa_V1/pull/133#issuecomment-7906293257); el PR permanece `OPEN` y sin fusionar, con `main` intacta en `04796120dc9148faea3963c9b0f295ce0d3a6d8b`.

## Conciliación de auditoría ESTUDIO DÍA-D BME 33 (2026-12-21)

Cierre documental de las dos diferencias señaladas por auditoría sobre el acta [acta-cierre-estudio-dia-d-bme-33-2026-12-21.md](acta-cierre-estudio-dia-d-bme-33-2026-12-21.md) §8, con preflight y cobertura FA regenerados. Sin cambios de dictamen económico ni de gobernanza: `REFUTED` se mantiene, `activationAllowed=false`, dinero virtual y workers AUTO/PAPER/SIM real apagados.

- **1.278 vs 1.279 sesiones:** no es warmup; la diferencia es la sesión `2026-12-21`. El calendario BME da 1.278 sesiones en `2021-12-21 → 2026-12-18` y 1.279 en `2021-12-21 → 2026-12-21`. La cobertura anterior enumeraba solo barras OHLCV y terminaba en `2026-12-18`; los smokes posteriores (`ITX`, `BBVA`) reportan `1.279` sesiones y `qualityGate.lastBar=2026-12-21`. La cobertura regenerada evalúa el calendario BME completo con `sessionsChecked=1279` en los 33 tickers, `missingTotal=0`, `distressTotal=0`; 31 tickers aún no tienen barra OHLCV el `2026-12-21` y se evalúan con `close_price=None`.
- **35 listos vs 33 importaciones:** `35 = 33 del lote BME + ACS + SAN`; ambos tenían PIT previo (`ACS` 2026-12-20 y `SAN` 2026-12-21). Los 35 son BME y figuran en `summary.readySymbols` del preflight regenerado, con evidencia sectorial y FA por ticker en la tabla del acta §8.2. Los 45 no-BME siguen bloqueados fail-closed.
- **Artefactos regenerados:** `preflight-estudio-2026-12-21.json` SHA-256 `b080def93ea3defc5a039f8ccce83c4dd9f05332ccb9b8349d846a49744e6604` en checkout Windows (80 total · 35 ready · 45 blocked; `faAvailableAtSources`, `faOfficialAvailableAtRows` y `faCapturedAt` por fila); `fa-estudio-bme-pit-2026-12-21/cobertura-fa-estudio-bme-2026-12-21.json` SHA-256 `53b53a3b96457f1e5364403a29d3522569ef328b940bac65970e6b2139676b60` en checkout Windows (`sessionBasis="bme_calendar"`, `calendarSessions=1279`).
- **Salvaguardas:** `REFUTED` no se presenta como éxito de estrategia ni certificación independiente; sin cambio de dictamen económico, sin promoción de estrategias, sin órdenes reales y con `activationAllowed=false`; el SHA final y el CI remoto quedan pendientes de publicación/verificación externa.

## Preservación del contexto PIT en el rebind semanal (Modo B) y nueva pasada económica ACS (2026-12-20)

Pasada posterior que corrige la pérdida de contexto PIT durante la reselección semanal del embudo headless de Modo B y reejecuta el estudio walk-forward de ACS con la misma política virtual congelada (`enabled=true`). No se relajó ningún control fail-closed (`require_sector`, `require_liquidity`, `require_complete_measurement`) ni se activó AUTO/PAPER/SIM real.

- **Corrección de código:** en `packages/py/application/src/bolsa_application/dia_d_sim_runs.py`, `_refresh_lab_pool` vuelve a aplicar `_lab_pool_with_context(built.candidates, binding_context=binding_context_map, as_of=as_of, allow_sector_as_of_fallback=allow_sector_as_of_fallback)` con el `bindingContext` congelado y el `t0` del run. Cada refresco conserva `sector` y `liquidity_notional` PIT en los candidatos re-seleccionados y los sella en `studyFunnel`/`studyFunnelHistory` con `bindingContextApplied=true` y `bindingContextDigest`. Si falta contexto para un símbolo refrescado, el run falla cerrado con `BindingContextIncompleteError`.
- **Pruebas de regresión nuevas:** `test_mode_b_study_funnel_refresh_preserves_pit_context_and_fills` y `test_mode_b_study_funnel_refresh_fails_closed_without_pit_context` en `test_dia_d_sim_runs.py`; `test_apply_weekly_lab_rebind_preserves_pit_context_metadata` en `test_dia_d_sim_mode_b_s51.py`.
- **Validación local:** `pytest` dirigido sobre `test_dia_d_sim_runs.py`, `test_dia_d_sim_mode_b_s51.py`, `test_dia_d_study_funnel.py` y `test_portfolio_decision_engine.py`: **89 passed**; `apps/api-python/tests/test_dia_d_sim_value_run.py`: **15 passed**; `ruff` sobre los ficheros modificados: **All checks passed**.
- **Run nuevo:** `d70befca33c34fd9993edd731`, `status=completed`, `error=null`, `attempt=1`; `studyExperiment=walk_forward`; `usedTradingDays=requestedTradingDays=1279`; `dailyCurve` de 1279 puntos; `qualityGate.passed=true` (2045 barras ACS, `2018-12-21`..`2026-12-18`); `windowFallback.limited=false`; `declaredGaps=[]`; `faVetoDays=0`; `policyIdentity.knobs.enabled=true`; `study_run_is_certifiable(result) == True` (**`CERTIFIED`**); `inputHash=a4b3d72ccfc2eb3e8849562f8d0252656f59cb7298563b7fee1a36c1bd14186d`.
- **Artefacto crudo nuevo:** `real-study-run-ACS-2026-12-20-economics-pit-rebind.json` (4.013.171 bytes), SHA-256 `d6af362a3eb00662d80876a1f7bb7a7f32256a690ec18e026529e7c331177ebf`. Los artefactos previos siguen intactos: `real-study-run-ACS-2026-12-20-economics.json` SHA-256 `5470980483c14551429f20d9cfe9fc50fce4a49b6287ac8778d9ec237ea99a36`; `real-study-run-ACS-2026-12-20-post-imports.json` SHA-256 `580bc7a8c102a20f117d44e70d772d02b276f7eb1334ddb868422ed8567535af`.
- **Contexto PIT tras el rebind:** `studyFunnelHistory` contiene 530 entradas (265 refrescos con detalle de embudo y 265 resúmenes); las 265 entradas de detalle tienen `bindingContextApplied=true` y el mismo `bindingContextDigest=511d6a671f5a29cebb1acfc380e25015df60b78fe01a950a053cf03fbe650e04`. `bindingContext.ACS` conserva `sector="Construcción e inmobiliario"`, `sectorAsOf=2021-11-11`, `sectorSource=cnmv_ifc_sector_classification`, `sectorSourceVersion=CNMV-IFC-Primer-Semestre-2021` y liquidez PIT (`liquidityAsOf=2021-12-20`, `liquidityNotional=19326623.291355`). En el JSON del resultado: `sector_unknown=0`, `liquidity_unknown=0`, `portfolio_auto_policy_disabled=0`.
- **Cadena económica:** 13 señales BUY emitidas (`signalEvalStats.emittedBuys=13`, `byReason={}`) → 10 decisiones de cartera registradas → **4 compras aprobadas** (`2022-05-09`, `2022-11-24`, `2023-05-15`, `2024-08-07`) → **4 fills BUY y 79 fills SELL (83 fills, todos `filled`)** → **79 round trips cerrados**; vetos legítimos restantes `vetoHistogram={"regime_invalid":3,"instrument_already_open":3}`. Patrimonio final `100392.791682`; `netReturnPct=0.392792`, `buyHoldReturnPct=299.067533`, `excessVsBuyHoldPct=-298.674742`; `maxDrawdownPct=0.084142`; `avgExposure=0.001233`; `hitRate=0.936709`; `sharpeRatio=0.71106`.
- **Dictamen económico:** **`REFUTED`** (`reason=lags_buy_and_hold`, `signal=dia_d_refuted`, `closedRoundTrips=79`, `minClosedRoundTrips=2`, `strategyDefinitionId=preset:bollinger_lower_bounce`, `strategyVersion=1`). Ya no es `INCONCLUSIVE`: hubo 79 cierres FIFO y el retorno neto quedó muy por debajo de comprar y mantener. Dictamen técnico `CERTIFIED`; `activationAllowed=false`; AUTO/PAPER/SIM real apagados; solo dinero virtual.
- **Conciliación independiente de fills, ciclos y costes:** 83 fills `filled` (4 BUY + 79 SELL, ACS); `fillPrice = open ± 6 pb` (5 pb slippage + 1 pb medio spread), comisión 10 pb exactos y `cashDelta` conciliado en los 83 fills; fricción total 64,5385 (comisiones 40,3365 + slippage/spread 24,2019) sobre nocional 40.336,5. Las 79 ventas son salidas parciales geométricas de solo 4 posiciones (4 ciclos completos: 3 netos positivos y 1 negativo por `structural_stop`; PnL neto de episodios +101,0870 / -48,7115 / +84,8812 / +255,5265 más 0,008505 residual = 392,791682 → `netReturnPct=0,392792`). `closedRoundTrips=79` son cierres FIFO por fill parcial con `pnlPct` bruto e `hitRate=0,936709` = 74/79 parciales positivos; el mínimo `minClosedRoundTrips=2` se cumple igualmente con 4 ciclos completos, por lo que `REFUTED` es robusto.
- **Realimentación virtual:** `feedbackApplied=true`; `feedbackJournalRecorded=true`; 3 asientos `status=applied` con `reason=dia_d_refuted`: `ddj_054ed10ddfe8d44d216e1c8b` (`reweight_down`, ACS ×0.85), `ddj_4308f1867065d77334f299ea` (`freeze_buys`, ACS `buysFrozen=true`) y `ddj_2b32bfa0c97b108c9afb15a2` (`enqueue_relab`, `pendingRelab=true`); `dictamenReview.invalidatedAsOf=2026-12-20`. No abre posiciones reales ni activa trabajadores.
- **Salvaguardas verificadas:** la política activa de la cuenta sigue `enabled=false`, `version=1`, `updatedAt=null`, `isDefault=true` (`GET /api/portfolio-auto-policy`); la ejecución fue one-shot sin iniciar workers; sin migración, bump ni cambios en Gate 0.
- **Trazabilidad remota (pasada PIT rebind):** publicados en `feat/dia-d-por-valor-simulador` el commit de código `e7f4a8abbf95bdc0af5c4bc8f72408a4726dc3c6` y el de evidencia `cda0c1ac1b6f919c8d70a90034fc183ff9bb16ce`; PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) sigue `OPEN` y `MERGEABLE` sin fusionar (`headRefOid=cda0c1ac1b6f919c8d70a90034fc183ff9bb16ce`, base `main=04796120dc9148faea3963c9b0f295ce0d3a6d8b`). Descarga directa desde el HEAD remoto verificada: `dia_d_sim_runs.py` (68.232 bytes, SHA-256 `e2c26292c790db1bf0d1af1218ded54af3eaa1c74a4633551705e7abb815fb17`) contiene `_lab_pool_with_context` en `_refresh_lab_pool` y el sellado `bindingContextApplied`; el anexo (21.078 bytes, SHA-256 `c7d7a2317dce22da4f426a6cfda4ac90d31c30eb9819be7d5cbfc91c979abded`) contiene la §10 y la §10.4.1; el artefacto crudo remoto (LF, 3.885.203 bytes, SHA-256 `f3f9ca4b813cb4ba98bb65d217c9b7d0ed93e2b7ad3c4d3c9b1fb77e883ce48f`; LF→CRLF reproduce `d6af362a…`) parsea con `id=d70befca33c34fd9993edd731`, `status=completed`, `valueVerdict.verdict=REFUTED`, `netReturnPct=0,392792` y `buyHoldReturnPct=299,067533`. CI del HEAD `cda0c1ac` (5/5 workflows en `success`): Python CI ([50681600260](https://github.com/jvelasca/Bolsa_V1/actions/runs/50681600260)), Frontend CI ([50681600352](https://github.com/jvelasca/Bolsa_V1/actions/runs/50681600352), intento 2 tras fallo flaky del test frontend ajeno `dia-d-auto-run.test.tsx > declara el fallo de transporte sin confundirlo con «sin artefacto»`, reejecutado sobre el mismo SHA), Optimize lab ([50681600277](https://github.com/jvelasca/Bolsa_V1/actions/runs/50681600277)), Fase 2 scientific ([50681600289](https://github.com/jvelasca/Bolsa_V1/actions/runs/50681600289)) y Gitleaks ([50681600290](https://github.com/jvelasca/Bolsa_V1/actions/runs/50681600290)).
- **Anexo económico actualizado:** [anexo-economico-estudio-dia-d-acs-2026-12-20.md](anexo-economico-estudio-dia-d-acs-2026-12-20.md) (§10 documenta esta pasada corregida y conserva la pasada previa con su veredicto `INCONCLUSIVE`).

## Simulación económica virtual del estudio ACS con política congelada (2026-12-20)

Nueva pasada walk-forward del estudio DÍA-D por valor **ACS** (`cmvqgdwd80007xn4gqshq1me7`, modalidad B, ventana `2021-12-18`..`2026-12-18`, 1279 sesiones reales) con un `policy` explícito congelado en el payload (`enabled=true`, knobs del run certificado) y los mismos costes (`initialCapital=100000`, `slippageBps=5`). Sin cambios de código, contrato, migraciones, versión ni Gate 0; la política activa de la cuenta permaneció en `enabled=false` (`version=1`, `updatedAt=null`) antes y después; AUTO/PAPER/SIM real apagados y sin dinero real.

- **Run nuevo:** `f429ecfabe014faba225c1f9e`, `status=completed`, `error=null`, `attempt=1`; `studyExperiment=walk_forward`; `usedTradingDays=requestedTradingDays=1279`; `dailyCurve` de 1279 puntos; `qualityGate.passed=true` (2045 barras ACS, `2018-01-02`..`2026-12-18`); `windowFallback.limited=false`; `declaredGaps=[]`; `faVetoDays=0`; `bindingContext.ACS.sectorAsOf=2021-11-11`; `policyIdentity.knobs.enabled=true`; `study_run_is_certifiable(result) == True` (`CERTIFIED`). `inputHash=a4b3d72ccfc2eb3e8849562f8d0252656f59cb7298563b7fee1a36c1bd14186d`.
- **Artefacto crudo nuevo:** `real-study-run-ACS-2026-12-20-economics.json` (3.819.936 bytes), SHA-256 `5470980483c14551429f20d9cfe9fc50fce4a49b6287ac8778d9ec237ea99a36`. El artefacto previo `real-study-run-ACS-2026-12-20-post-imports.json` (run `06b2e42f219344c89ba17f613`) y su hash `580bc7a8c102a20f117d44e70d772d02b276f7eb1334ddb868422ed8567535af` siguen intactos.
- **Cadena económica:** 13 señales BUY emitidas (`signalEvalStats.emittedBuys=13`, `byReason={}`) → **13 decisiones de cartera** (1 en cada uno de los 13 días: `2022-02-22`, `2022-03-07`, `2022-05-09`, `2022-06-13`, `2022-09-26`, `2022-11-24`, `2023-05-15`, `2023-05-24`, `2023-06-22`, `2023-07-04`, `2024-01-29`, `2024-06-14`, `2024-08-07`) → **0 compras aprobadas** → **0 fills / 0 fills encolados** → **0 round trips cerrados** → **0 posiciones abiertas**. `portfolio_auto_policy_disabled` desaparece por completo (0 ocurrencias); las 13 decisiones se vetan con `sector_unknown` (`vetoHistogram={"sector_unknown":13}`).
- **Cartera y veredicto:** patrimonio constante 100.000 (`avgExposure=0`, `avgCashWeight=1.0`, `maxDrawdownPct=0.0`, 1279 días con equity); `netReturnPct=0.0`, `buyHoldReturnPct=299.067533`, `excessVsBuyHoldPct=-299.067533`; `valueVerdict=INCONCLUSIVE` (`insufficient_closed_round_trips`, `minClosedRoundTrips=2`, `closedRoundTrips=0`, `signal=null`, `proposedActions=["relab_enqueued"]`). Veredicto válido del servidor; no se alteró el run ni se fabricaron datos.
- **Causa exacta fail-closed (`sector_unknown`):** el contexto PIT se aplica al `lab_pool` inicial (`dia_d_sim_runs.py:1327-1332`), pero `_refresh_lab_pool` (`dia_d_sim_runs.py:1373-1386`) devuelve los candidatos del embudo semanal sin volver a aplicar `_lab_pool_with_context`. `_candidate_from_executable` (`dia_d_study_funnel.py:139-154`) construye `FrozenExecutableBinding` con `sector=None`/`liquidity_notional=None`; `apply_weekly_lab_rebind` (`dia_d_sim_lab_reselect.py:206-214`) reemplaza los bindings; `V2Signal.sector` queda `None` (`dia_d_sim_signal_provider.py:346-350`); `TradeContext.from_legacy` lo convierte en `SECTOR_UNKNOWN` (`trade_context.py:156-166`); con `require_sector=True` (`max_sector_pct=40.0`), `portfolio_decision_engine.py:605-606` veta con `sector_unknown`. No se cambió código ni contrato; el hallazgo queda documentado para una pasada posterior.
- **Realimentación virtual:** `feedbackApplied=true`; entrada `ddj_845f4402c591e5e001977b86` en `dia_d_study_feedback_journal` (`action=enqueue_relab`, `status=applied`, `reason=vigilance_degraded`, `when=2026-12-20T18:36:29Z`, `before={"status":"active","presetKey":"price_above_sma200"}`, `after={"symbol":"ACS","pendingRelab":true}`, `portfolioFeedback=[]`). No abre posiciones reales ni arma AUTO/PAPER/SIM real.
- **Comparación con el run certificado:** mismo resultado económico que `06b2e42f219344c89ba17f613` (13 BUY, 0 compras, 0 fills, 0 round trips, `netReturnPct=0.0`, `buyHoldReturnPct=299.067533`, `INCONCLUSIVE`, `CERTIFIED`), pero con el bloqueo desplazado desde `portfolio_auto_policy_disabled` (13 señales detenidas antes de cartera, 0 decisiones) a `sector_unknown` (13 decisiones de cartera vetadas).
- **Trazabilidad de ejecución:** el primer `POST /api/dia-d-sim/runs` encoló el run `614c829665d74272aed7d9fed` con `policy.enabled=true`; el proceso dev API de larga duración (iniciado el 2026-12-19 con módulos previos a `fc19c885`) lo reclamó y falló al arrancar por `ImportError: cannot import name 'preset_catalog_version'`, sin tocar la política activa. La pasada válida se ejecutó con código del HEAD actual mediante el patrón one-shot del run certificado (`EnqueueDiaDSimRun` + reclamo atómico, `run_dia_d_sim_run`, fencing y feedback en la misma transacción; script ignorado `agent-tools/run_acs_study_economics_fresh.py`), sin activar ni dejar workers nuevos. Verificado por `GET /api/dia-d-sim/runs/f429ecfabe014faba225c1f9e` (`completed`, `error=null`, política congelada `enabled=true`).
- **Anexo nuevo:** [anexo-economico-estudio-dia-d-acs-2026-12-20.md](anexo-economico-estudio-dia-d-acs-2026-12-20.md) y [anexo-economico-estudio-dia-d-acs-2026-12-20.json](anexo-economico-estudio-dia-d-acs-2026-12-20.json). Conserva sin modificar el certificado técnico previo (`certificado-estudio-dia-d-2026-12-20.md`, SHA-256 `fc99eee3691b4c414aacc3ba56d34a9d6ce378f3a9b14f89e526a6b39236dccc`; JSON SHA-256 `a2fb950ed5a38a9734ceb1c30acbe5518d6ebb871aa6eb15ce8afa703463ce1c`) y todas las evidencias PIT previas con sus hashes.

## Corrección documental del certificado ACS (2026-12-20): UTF-8 y señales BUY bloqueadas

Corrección del hallazgo documental P2 y precisión de alcance económico sobre el certificado del estudio ACS. No se repitió el run, no se tocaron las evidencias crudas ni los hashes, y no cambiaron los veredictos.

- **Codificación del certificado Markdown:** `certificado-estudio-dia-d-2026-12-20.md` estaba en UTF-16LE sin BOM (`23 00 20 00...`, 26.610 bytes). Se convirtió a UTF-8 sin BOM (15.914 bytes, 0 bytes NUL), conservando el contenido y añadiendo el apartado de alcance económico. El blob resultante es texto UTF-8 legible; el diff contra el blob anterior se muestra binario solo porque el original contenía bytes NUL de UTF-16LE.
- **Señales BUY bloqueadas:** la evidencia cruda del run `06b2e42f219344c89ba17f613` registra `result.inputs.policy.enabled=false`, `result.policyIdentity.knobs.enabled=false` y `result.signalEvalStats.emittedBuys=13`; las 1.279 entradas de `dailyCurve` suman `decisions=0`, `approvedBuys=0` y `fills=0`. En `plan_v2_tick` (`packages/py/application/src/bolsa_application/auto_v2_entry.py`) la política deshabilitada bloquea nuevas entradas con `portfolio_auto_policy_disabled` y hace `continue` antes de generar la decisión de cartera. Cadena: 13 BUY emitidas → 0 decisiones de cartera → 0 compras aprobadas → 0 fills → 0 round trips cerrados. El resultado no demuestra ausencia de señales; no hubo simulación económica con operaciones ejecutadas.
- **Certificado actualizado:** [certificado-estudio-dia-d-2026-12-20.md](certificado-estudio-dia-d-2026-12-20.md) añade el alcance económico también en la cabecera, la regla de `maxTradingDays` (260 → 1279 por auto-expansión explícita del worker, sin truncado) y la distinción de `feedbackApplied=true` como acción virtual aplicada (`enqueue_relab`, `pendingRelab=true`), no como posición ni autorización AUTO/PAPER. [certificado-estudio-dia-d-2026-12-20.json](certificado-estudio-dia-d-2026-12-20.json) añade `realStudyRun.entryPolicyDiagnostics`, `valueVerdict.scopeNote` y la precisión en `verdictNote`; conserva `verdict=CERTIFIED`, `valueVerdict=INCONCLUSIVE`, `feedbackJournal` y `safeguards` sin cambios.
- **Validación local:** Markdown decodifica como UTF-8 estricto sin BOM ni NUL; JSON parsea correctamente; las cifras del diagnóstico coinciden con el artefacto crudo; `real-study-run-ACS-2026-12-20-post-imports.json` y el resto de evidencias crudas permanecen sin modificar (SHA-256 `580bc7a8c102a20f117d44e70d772d02b276f7eb1334ddb868422ed8567535af`).
- **Salvaguardas:** PR #133 abierta y sin fusionar; `main` intacta en `04796120`; AUTO/PAPER/SIM real apagados; `activationAllowed=false`; solo dinero virtual; sin migración, bump ni cambios en Gate 0.
- **Trazabilidad remota:** commit documental `4af068dc339b4b6e45e741ded6c278385877b6d1` publicado en `feat/dia-d-por-valor-simulador`; PR #133 sigue `OPEN` sin fusionar (`headRefOid=4af068dc339b4b6e45e741ded6c278385877b6d1`, base `main=04796120dc9148faea3963c9b0f295ce0d3a6d8b`). El fichero Markdown remoto se descarga como texto UTF-8 legible (15.797 caracteres). CI del HEAD (5/5 workflows de PR en `success`): Python CI ([50655588697](https://github.com/jvelasca/Bolsa_V1/actions/runs/50655588697)), Frontend CI ([50655588751](https://github.com/jvelasca/Bolsa_V1/actions/runs/50655588751)), Optimize lab ([50655588761](https://github.com/jvelasca/Bolsa_V1/actions/runs/50655588761)), Fase 2 scientific ([50655588724](https://github.com/jvelasca/Bolsa_V1/actions/runs/50655588724)) y Gitleaks ([50655588788](https://github.com/jvelasca/Bolsa_V1/actions/runs/50655588788)).

## Desbloqueo PIT del estudio ACS post-imports (2026-12-20)

Segunda pasada del estudio DÍA-D largo por valor **ACS** (`cmvqgdwd80007xn4gqshq1me7`, walk-forward B, ventana `2021-12-18`..`2026-12-18`) sobre PostgreSQL local `bolsa_v1`, tras aplicar la política de evidencia PIT registrada en `docs/engineering/decision-politica-evidencia-pit-estudio-2026-12-20.md` (ancla en fecha de fuente oficial; recepción real de 2026 sin retrofechar; Gate 0 sin reabrir ni modificar).

- **Sector PIT importado:** CNMV, *Información económica y financiera... Primer semestre 2021*, p. 10 (`CONSTRUCCIÓN E INMOBILIARIO` incluye ACS), `as_of=2021-11-11`, `retrieved_at=2026-12-20T13:23:47Z`, `source=cnmv_ifc_sector_classification`, `source_version=CNMV-IFC-Primer-Semestre-2021`. Original `CNMV_IFC_1Semestre2021.pdf` SHA-256 `2e945e435ac9a22c631e5718801f3927184b82e3d34cb31cf50a24001ecc58df`. Dry-run y aplicación: `ok=true`, `inserted=1`, sin conflictos ni rechazos. Paquete: `sector-acs-pit-2026-12-20/`.
- **Vintages FA PIT importados:** CNMV IFA, Cuentas Anuales Consolidadas auditadas ACS FY2020–FY2025 (registros 18826, 19280, 19704, 20133, 20537, 20952), 18 filas `fa_statement_pack_v2` (6 ejercicios × balance/resultados/flujos) con `availableAt` oficial `2021-04-05`, `2022-03-31`, `2023-03-29`, `2024-04-04`, `2025-04-02`, `2026-03-31` y `availableAtSource=cnmv_ifa_official_publication`; `rowsAdded=18`, `conflicts=0`, `discarded=0`, `rejected=0`; pack fusionado SHA-256 `2b8e6cf22971effd5e7a04b62fa27b5ac9af45973f4b47b4f5fcb4fb7aed7f32`. Cobertura offline: 1279/1279 sesiones `fa_ok`, 0 `missing`, 0 `distress`. Paquete: `fa-acs-pit-2026-12-20/`.
- **Importador nuevo:** `packages/py/application/src/bolsa_application/dia_d_fa_pit_import.py` + CLI `apps/api-python/scripts/dia_d_fa_pit_import.py` (dry-run/aplicación, fail-closed, `merge_statement_packs`, informe con hashes/descartes/conflictos). Tests: `test_dia_d_fa_pit_import.py` y `test_dia_d_fa_pit_import_script.py`.
- **Preflight PIT:** `preflight-pit-acs-2026-12-20-post-imports.json`, exit **0**, `ok=true`, `gaps=[]`, sector `Construcción e inmobiliario` (`sectorAsOf=2021-11-11`), 766 barras, 765 sesiones válidas, liquidez 18.828.773,14 EUR as-of `2021-12-17`. SHA-256 `389f4a11717eef0196d3b9c1837d617ee1f55b0703d906ece8fd4a8af34404c7`.
- **Run real final:** `06b2e42f219344c89ba17f613`, `status=completed`, `error=null`, `attempt=1`, `inputHash=b1478925de4751dadded0f652bef0f63dfdfb04c36eea0253dd94b711b0cc1f4`; `studyExperiment=walk_forward`; `usedTradingDays=requestedTradingDays=1279`; `dailyCurve` de 1279 puntos; `qualityGate.passed=true`; `windowFallback.limited=false`; `declaredGaps=[]`; `faVetoDays=0`; `bindingContext.ACS.sectorAsOf=2021-11-11`. Artefacto: `real-study-run-ACS-2026-12-20-post-imports.json` (SHA-256 `580bc7a8c102a20f117d44e70d772d02b276f7eb1334ddb868422ed8567535af`).
- **Certificabilidad:** `study_run_is_certifiable(result) == True` → **`CERTIFIED`** bajo el contrato del estudio. `strategyVersion="1"` queda declarado en la identidad del funnel/worker (sin hueco `strategy_version_not_declared`).
- **Veredicto de valor:** **`INCONCLUSIVE`** (`insufficient_closed_round_trips`: 0 round trips cerrados frente a `minClosedRoundTrips=2`; `netReturnPct=0.0`, `buyHoldReturnPct=299.067533`, `avgExposure=0.0`). No hay evidencia de rentabilidad; el resultado certifica la ejecución honesta del walk-forward.
- **Realimentación virtual:** `feedbackApplied=true`; asiento `ddj_791f5688cf340d49d82dd891` en `dia_d_study_feedback_journal` (`action=enqueue_relab`, `status=applied`, `reason=vigilance_degraded`, `after={"symbol":"ACS","pendingRelab":true}`). Se corrigió el upsert de `instrument_strategy_tops` con `commit=False` para respetar el savepoint del feedback. No se abrió ninguna posición real.
- **Certificado actualizado:** [certificado-estudio-dia-d-2026-12-20.md](certificado-estudio-dia-d-2026-12-20.md) y [certificado-estudio-dia-d-2026-12-20.json](certificado-estudio-dia-d-2026-12-20.json) (el apartado histórico `NOT_CERTIFIED` de más abajo corresponde al intento previo `a25523e9cfb4433dbcbbe4ec0`).
- **Verificación local:** 102 passed (9 ficheros focalizados, incluye `test_fundamentals_as_of.py`), 84 passed (8 ficheros DÍA-D), `ruff` All checks passed, `mypy` Success en 451 ficheros fuente (application, infrastructure, market). Código: commit `fc19c88567b3b077cd9d09a11443aca0d7476f04`.
- **Salvaguardas:** PR #133 abierta y sin fusionar; `main` intacta; AUTO/PAPER/SIM real apagados; `activationAllowed=false`; dinero virtual; sin migración ni bump; Gate 0 sin cambios.
- **CI remoto en verde:**
  - Código `fc19c885`: Python CI ([push 50634715074](https://github.com/jvelasca/Bolsa_V1/actions/runs/50634715074), [PR 50634721253](https://github.com/jvelasca/Bolsa_V1/actions/runs/50634721253)), Frontend CI ([50634721174](https://github.com/jvelasca/Bolsa_V1/actions/runs/50634721174)), Optimize lab ([push 50634714986](https://github.com/jvelasca/Bolsa_V1/actions/runs/50634714986), [PR 50634721277](https://github.com/jvelasca/Bolsa_V1/actions/runs/50634721277)), Fase 2 scientific ([push 50634715075](https://github.com/jvelasca/Bolsa_V1/actions/runs/50634715075), [PR 50634721123](https://github.com/jvelasca/Bolsa_V1/actions/runs/50634721123)) y Gitleaks ([50634721163](https://github.com/jvelasca/Bolsa_V1/actions/runs/50634721163)).
  - Documental `8bc1a0a1`: Python CI ([50634875099](https://github.com/jvelasca/Bolsa_V1/actions/runs/50634875099)), Frontend CI ([50634875075](https://github.com/jvelasca/Bolsa_V1/actions/runs/50634875075)), Optimize lab ([50634875105](https://github.com/jvelasca/Bolsa_V1/actions/runs/50634875105)), Fase 2 scientific ([50634875056](https://github.com/jvelasca/Bolsa_V1/actions/runs/50634875056)) y Gitleaks ([50634875096](https://github.com/jvelasca/Bolsa_V1/actions/runs/50634875096)).

## Remediación auditoría DÍA-D por valor (2026-12-20)

Pasada local de cierre sobre `feat/dia-d-por-valor-simulador` tras corregir los bloqueos de la auditoría (FA PIT con vintage verificable, contrato positivo de certificabilidad, fencing/transacción/idempotencia del feedback, evidencia real, versionado PIT del embudo, trazabilidad del backfill y script de limpieza atómico). Worker SIM, PAPER y AUTO real permanecen apagados.

### Cambios de cierre de CI

- **FA PIT en fixtures PG:** los sembradores de instrumentos de los E2E PG (`test_auto_v2_durable_pg`, `test_a11_discovery_to_auto_sim_pg`, `test_auto_v74_producer_pg_e2e`, `test_strategy_lifecycle_pg` y `support/auto_chain_e2e`) incluyen un `statementPack` sano con `availableAt` publicado (helper `tests/support/fa_pit.py`) para certificar la cadena real sin relajar el fail-closed.
- **Gate FA en camino legacy:** `AutoSimulationWorker.auto_turn` carga `_v2_load_fa_gates()` también con `AUTO_ENGINE_SIM_V2=0` y fuente FA inyectada por `AutoSimRuntime`; antes el mapa quedaba vacío y todo BUY se vetaba como `fa_pit_missing` falsamente. El gate sigue fallando cerrado con packs legacy o sin vintage.
- **Cabecera Alembic 083:** constantes de cabeza de los tests PG alineadas con `083_dd_study_fb_uniq` (migración de idempotencia `(run_id, action)` del diario de feedback).
- **Calendarios A-07:** `test_market_calendar_venues.py` alineado con la cobertura provisionada real `2019-01-01..2027-12-31` de todos los manifiestos.
- **Frontend:** `estudio-daily-ops-panel.test.tsx` espera el respaldo real de 5 años (`2021-12-19` con hoy `2026-12-19`) y el comentario del panel ya no declara 30 días.

### Batería real de esta pasada

| Suite | Comando / alcance | Resultado |
| --- | --- | --- |
| Frontend Vitest | `pnpm --filter @bolsa/web test` | **3.202 passed** (425 ficheros) |
| Frontend ESLint / Typecheck / Build | `pnpm --filter @bolsa/web lint`, `typecheck`, `build` | OK (0 errores; build Vite completo) |
| Python Ruff | `uv run ruff check packages/py apps/api-python --config pyproject.toml` | All checks passed |
| Python Import-linter | `lint-imports --config packages/py/.importlinter` | 4 contracts kept, 0 broken |
| Python Mypy | `uv run mypy ... --follow-imports=silent` | Success: no issues in 670 source files |
| Python offline (CI `quality`) | suites de `packages/py/*` + `apps/api-python/tests` con los mismos `--ignore` del workflow y PG sin credenciales válidas | **7.764 passed, 107 skipped** |
| `auto-v2-durable-pg` lote principal | 25 ficheros del workflow | **139 passed** |
| `auto-v2-durable-pg` C-4 + ruta real | `test_auto_v88_161_c4_ambiguous_cost_pg`, `test_auto_real_route_producer_pg` | **10 passed** |
| `auto-v2-durable-pg` cadena diaria | `test_auto_daily_chain_full_real_e2e_pg` | **1 passed** |
| `lifecycle-pg` A12 | ficheros del paso A12 del workflow | **64 passed** |
| `paper-forward-pg` + migraciones 083/041/067 + concurrencia + workspace | `test_a13_paper_forward_pg`, `test_083_study_feedback_journal_pg`, `test_061`, `test_investor_profile_delete_race`, `test_041`, `test_067`, `test_scratch_database_helper`, `test_portfolio_auto_feedback_concurrency`, `test_workspace_persistence` | **39 passed** |
| `grammar-discovery-pg` | `test_a14_grammar_discovery_pg`, `test_discovery_evidence_snapshot_pg` | **21 passed** |

Nota local: en Windows, la directiva de Control de Aplicaciones bloquea la DLL nativa de `numba` y no permite recolectar `packages/py/analytics/tests/test_vectorbt_optuna.py`; se excluyó solo ese fichero de la corrida offline local. En CI Linux el step ejecuta la suite completa sin esa restricción. Las suites PG corrieron contra el PostgreSQL local migrado a `head` (incluida 083).

### Cierre auditoría PR #133 — vintages PIT y disponibilidad anterior (2026-12-20)

Registro documental del cierre de los hallazgos de la auditoría de la PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) sobre `feat/dia-d-por-valor-simulador`. Sin bump, sin migración y sin cambio de gobernanza (worker SIM/PAPER/AUTO real apagados; `activationAllowed=false`).

| Hallazgo | Commit | Estado |
| --- | --- | --- |
| P1 backdating de vintages | `d54c7c3f` | Cerrado: cada fila conserva su propia disponibilidad; nunca se sobrescriben valores de un vintage antiguo manteniendo su fecha. |
| P2 filas legacy sin disponibilidad | `f272d732` | Cerrado: `merge_statement_packs` solo deduplica contra filas existentes con disponibilidad verificable; una fila legacy sin `availableAt` no impide incorporar el vintage v2 posterior. |
| P2 disponibilidad entrante anterior | `7f31cb7b` | Cerrado: `_availability_instant` normaliza `availableAt` a instante UTC (fecha `YYYY-MM-DD` = medianoche UTC; timestamps con o sin zona) y la deduplicación exige que la fila existente tenga disponibilidad verificable igual o anterior a la entrante. Si la entrante acredita disponibilidad anterior se conserva como vintage adicional sin modificar la existente. |

- **Test de regresión nuevo:** `test_merge_preserves_incoming_earlier_availability_vintage` en `packages/py/market/tests/test_fundamentals_as_of.py`. Fila existente `2023-12-31` disponible `2024-05-15T09:30:00+00:00` (180) frente a fila entrante idéntica con publicación `2024-05-01` (180): el merge conserva ambas, la reconstrucción con D = `2024-05-10` usa el vintage del 1 de mayo (`totalAssets=180`) y D = `2024-05-20` sigue siendo reconstruible.
- **Se mantiene el fail-closed:** sin disponibilidad verificable no se usa la fila ni se retrofecha la captura (`fa_pit_missing`); no hay lookahead. Se elimina únicamente la omisión PIT de un vintage entrante con evidencia temporal anterior.

#### Batería de esta pasada

| Comprobación | Comando / alcance | Resultado |
| --- | --- | --- |
| Tests focalizados | `uv run pytest packages/py/market/tests/test_fundamentals_as_of.py -q` | **15 passed** |
| Tests paquete market | `uv run pytest packages/py/market/tests -q` | **192 passed** |
| CI remoto `7f31cb7b` (código certificado) | Python CI (push y PR), Frontend CI, Optimize lab, Fase 2 scientific y Gitleaks | **todo `success`** |

Runs de Actions observados para `7f31cb7b3bbe69d91167af55ececd9fd09de2a0f`:

| Workflow | Run | Estado |
| --- | --- | --- |
| Python CI (`pull_request`) | [50619902069](https://github.com/jvelasca/Bolsa_V1/actions/runs/50619902069) | success |
| Python CI (`push`) | [50619897956](https://github.com/jvelasca/Bolsa_V1/actions/runs/50619897956) | success |
| Frontend CI | [50619902032](https://github.com/jvelasca/Bolsa_V1/actions/runs/50619902032) | success |
| Optimize lab | [50619902058](https://github.com/jvelasca/Bolsa_V1/actions/runs/50619902058) | success |
| Fase 2 scientific | [50619902136](https://github.com/jvelasca/Bolsa_V1/actions/runs/50619902136) | success |
| Gitleaks | [50619902213](https://github.com/jvelasca/Bolsa_V1/actions/runs/50619902213) | success |

La verificación primaria de CI corresponde al SHA de código `7f31cb7b`. El commit documental posterior `ad15e1a8` también disparó CI por el evento `pull_request` y quedó en verde:

| Workflow | Run | Estado |
| --- | --- | --- |
| Python CI | [50620704840](https://github.com/jvelasca/Bolsa_V1/actions/runs/50620704840) | success |
| Frontend CI | [50620704770](https://github.com/jvelasca/Bolsa_V1/actions/runs/50620704770) | success |
| Optimize lab | [50620704767](https://github.com/jvelasca/Bolsa_V1/actions/runs/50620704767) | success |
| Fase 2 scientific | [50620704831](https://github.com/jvelasca/Bolsa_V1/actions/runs/50620704831) | success |
| Gitleaks | [50620704786](https://github.com/jvelasca/Bolsa_V1/actions/runs/50620704786) | success |

PR #133 permanece abierto y sin fusionar; esta revisión no certifica el estudio DÍA-D ni autoriza activar AUTO/PAPER ni operar con dinero real.

### Cierre P2 vintages PIT cronológicos y corte D fin de jornada UTC (2026-12-20)

Corrección del P2 residual de la auditoría de la PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) en `packages/py/market/src/bolsa_market/fundamentals_as_of.py` (commit de código `c79dd5e5`):

- **Contrato temporal acordado:** el parámetro `as_of` es un día **D** con **corte fin de jornada UTC**: se incluyen filas cuyo instante UTC de `availableAt` sea estrictamente anterior a las `00:00 UTC` del día siguiente a D (incluidos offsets que caen dentro del día UTC de D).
- **Ranking cronológico UTC:** `filter_statement_rows` normaliza `availableAt` con `_availability_instant` y ordena vintages por `(available_instant, index)`, nunca por texto ISO (evita invertir vintages con offsets distintos). Ante instantes UTC idénticos el desempate es determinista: gana la última fila del pack.
- **Fail-closed:** filas con `availableAt` ausente o no interpretable se excluyen; el filtro de `endDate` por fecha contra D se mantiene.
- **`statementAvailableAt`:** `build_fundamentals_as_of_from_pack` lo calcula como máximo por instante UTC, no por comparación alfabética de cadenas. Docstrings del módulo y funciones actualizados con la semántica.
- **Tests de regresión nuevos:** `test_filter_orders_vintages_by_utc_instant_not_text`, `test_filter_cutoff_is_end_of_day_utc` y `test_filter_deterministic_tie_break_same_instant`.

| Comprobación | Comando / alcance | Resultado |
| --- | --- | --- |
| Tests focalizados | `uv run pytest packages/py/market/tests/test_fundamentals_as_of.py -q` | **18 passed** |
| Tests paquete market | `uv run pytest packages/py/market/tests -q` | **195 passed** |
| Tests DÍA-D estudio / value run | `test_dia_d_study_fa`, `test_dia_d_study_walk_fa`, `test_dia_d_study_feedback`, `test_dia_d_study_funnel`, `test_dia_d_study_quality`, `test_dia_d_sim_value_run` | **72 passed** |
| Ruff | `uv run ruff check ... --config pyproject.toml` | All checks passed |
| Mypy (market) | `uv run python -m mypy packages/py/market/src --follow-imports=silent` | Success: no issues in 36 source files |

CI remoto del SHA de código `c79dd5e5f1d14f0bb1e3f9c64fbacc862bbe38c2` (todo `success`):

| Workflow | Evento | Run | Estado |
| --- | --- | --- | --- |
| Python CI | `pull_request` | [50623435934](https://github.com/jvelasca/Bolsa_V1/actions/runs/50623435934) | success |
| Python CI | `push` | [50623429584](https://github.com/jvelasca/Bolsa_V1/actions/runs/50623429584) | success |
| Frontend CI | `pull_request` | [50623435976](https://github.com/jvelasca/Bolsa_V1/actions/runs/50623435976) | success |
| Optimize lab | `pull_request` | [50623435964](https://github.com/jvelasca/Bolsa_V1/actions/runs/50623435964) | success |
| Fase 2 scientific | `pull_request` | [50623435968](https://github.com/jvelasca/Bolsa_V1/actions/runs/50623435968) | success |
| Gitleaks | `pull_request` | [50623436007](https://github.com/jvelasca/Bolsa_V1/actions/runs/50623436007) | success |

Commit documental del certificado `ef3356d205ea1de3bfdd524a64978290e29c6a22` (`docs(dia-d): certificado del estudio ACS y cierre P2 de vintages PIT`), CI por `pull_request` también en verde:

| Workflow | Run | Estado |
| --- | --- | --- |
| Python CI | [50624045595](https://github.com/jvelasca/Bolsa_V1/actions/runs/50624045595) | success |
| Frontend CI | [50624045557](https://github.com/jvelasca/Bolsa_V1/actions/runs/50624045557) | success |
| Optimize lab | [50624045549](https://github.com/jvelasca/Bolsa_V1/actions/runs/50624045549) | success |
| Fase 2 scientific | [50624045648](https://github.com/jvelasca/Bolsa_V1/actions/runs/50624045648) | success |
| Gitleaks | [50624045603](https://github.com/jvelasca/Bolsa_V1/actions/runs/50624045603) | success |

#### Certificado del estudio DÍA-D largo real (ACS, 5 años, walk-forward)

- Preflight PIT de solo lectura: exit **2**, `ok=false`, hueco `sector_missing`; ACS con 766 barras (765 sesiones válidas) y liquidez 18.828.773,14 EUR as-of 2021-12-17. Evidencia: `preflight-pit-acs-2026-12-20.json`.
- Run real encolado en la API local y procesado contra PostgreSQL local `bolsa_v1` (`valueSymbol=ACS`, `mode=B`, `t0=2021-12-18`, `t1=2026-12-18`): `runId=a25523e9cfb4433dbcbbe4ec0`, `status=failed`, `error=pit_sector_missing:ACS`, `attempt=1`, `result={}`, `progress={}`, `inputHash=null`. Evidencia: `real-study-run-ACS-2026-12-20.json`.
- **Veredicto: `NOT_CERTIFIED`.** `study_run_is_certifiable` devuelve `false`; `feedbackApplied=false` y 0 filas en `dia_d_study_feedback_journal` para el run. Causas reales: `instrument_sector_observations` tiene 0 filas (Gate 0 sectorial ausente, sin fallback posible) y los packs FA de ACS/SAN son `fa_statement_pack_v1` sin `availableAt` (bloquearían la reconstrucción FA as-of). No se fabricaron ni retrofecharon datos.
- Certificado completo: [certificado-estudio-dia-d-2026-12-20.md](certificado-estudio-dia-d-2026-12-20.md) y [certificado-estudio-dia-d-2026-12-20.json](certificado-estudio-dia-d-2026-12-20.json).
- Salvaguardas: PR #133 sin fusionar, `main` intacta, AUTO/PAPER/SIM real apagados, `activationAllowed=false`, dinero virtual, sin operaciones reales.

## Acceso DÍA-D desde Mercado, progreso visible y limpieza UI (2026-12-19, sin sello ni bump)

Alcance de esta pasada: solo UI/accesibilidad y un ajuste CSS de layout; sin cambios de motor, contrato, backend ni persistencia. Worker SIM, PAPER y AUTO real siguen apagados; `activationAllowed=false`.

- **Acceso directo en Mercado:** `ChartDiaDLink` en la barra del gráfico (`data-testid="chart-dia-d-link"`) junto al valor activo, con icono `History`, etiqueta `DÍA-D`, `title`/`aria-label` explícitos y destino `valueDiaDSimHref({ symbol, instrumentId, from: "mercado" })`. `ValueDiaDSimOrigin` admite `mercado` y la página muestra `desde Mercado`.
- **Layout de la barra del gráfico:** al verificar en navegador se detectó que, en paneles de 32–48rem, `.chart-toolbar-chart-data` quedaba con `flex-basis: 0` y ancho 0px porque el salto de rail ocupaba toda la fila; las zonas se solapaban y el enlace DÍA-D no era clicable. Se corrigió en `index.css` dando a la fila de datos `flex: 1 1 100%` en ese contenedor. Verificado que el enlace es visible, clicable y sin desbordamiento horizontal a 1440 y 519 px.
- **Progreso DÍA-D:** `ValueDiaDRunProgress` usa `role="status"`, `aria-live="polite"`, `aria-busy`, icono `Clock` y tiempo transcurrido calculado solo con `startedAt` (running) o `createdAt` (queued); si falta la fecha no se inventa tiempo. Barra determinada solo con `usedTradingDays`/`requestedTradingDays` reales (`aria-valuenow` y ancho reales). En `running` sin avance declarado pinta barra indeterminada animada con `aria-valuetext="Sin dato de avance todavía"` y sin `aria-valuenow` falso. En `queued` usa estado ámbar estático, sin animación de avance, y conserva el aviso del worker apagado. Cancelar y el aviso de poll pausado/Reanudar viven en la misma tarjeta.
- **Banner de sesión:** reloj junto a la fase cuando hay run activo; barra indeterminada solo si `running` sin cursor real; con cursor mantiene el porcentaje y `aria-valuenow` existentes.
- **Limpieza visual:** el picker se pliega a una fila compacta con `Valor en estudio` y botón `Cambiar valor` cuando ya hay símbolo (se conservan sus testids al desplegarlo). Mientras hay un run activo la tarjeta de progreso se muestra antes de la configuración y el formulario queda plegado con `Ver configuración`. La explicación del fallback sectorial y los textos de alcance/POST/rango quedan en `<details>` (`Detalles del fallback sectorial`, `Alcance y límites`) conservando todos los `data-testid`.

### Batería de esta pasada

| Comprobación | Comando / alcance | Resultado |
| --- | --- | --- |
| Typecheck web | `pnpm --filter @bolsa/web exec tsc -b` | OK |
| Vitest focalizado | `chart-dia-d-link`, `auto-nav`, `auto-simular-valor-page`, `value-dia-d-simulator`, `value-dia-d-banner` | **54 passed** (5 ficheros) |
| Vitest afectado | `src/features/auto`, `src/features/auto-sim-walk`, `src/features/charts` | **859 passed**, 1 fallo previo ajeno: `estudio-daily-ops-panel.test.tsx` espera hoy−30d (`2026-11-19`) frente al respaldo de 5 años (`2021-12-19`); no toca los ficheros modificados |
| ESLint ficheros tocados | enlace, barra, nav, página, simulador, banner y tests | 0 errores |

### Navegador real (stack local, API en `:3002`)

- `/trading` a 1440×900 y 519×800: enlace DÍA-D visible y clicable (`href=/auto/simular-valor?symbol=SAN&instrumentId=…&from=mercado`), sin `overflowX`; clic real navega a `/auto/simular-valor?...&from=mercado`.
- `/auto/simular-valor?symbol=SAN&from=mercado`: fila compacta «Valor en estudio: SAN · Banco Santander · desde Mercado», `Cambiar valor`, picker desplegable, formulario visible sin run activo y `<details>` cerrados. Sin `overflowX` a 1440 y 519.
- Mock de red para estados activos (sin lanzar runs reales): `running` con `2/10` → barra al 20% (ancho real 209/1046 px), `aria-valuenow=20`, reloj `En curso · 01:41`, configuración plegada y `Ver configuración` funcional. `running` sin avance → `data-indeterminate=true`, `aria-valuenow` ausente, `animation-name: dia-d-indeterminate` (1.4s), sin reloj inventado, banner también indeterminado. `queued` → estado ámbar sin animación, `En cola · 01:12`, `aria-valuenow=0`, aviso de worker visible, banner en cola sin animación. Sin `overflowX` a 519.
- Consola: sin errores de runtime nuevos de estos componentes (los errores registrados son de red/API ya existentes en local).

Capturas nuevas en esta carpeta: `06-mercado-dia-d-1440.png`, `07-mercado-dia-d-519.png`, `08-simular-valor-limpio-1440.png`, `09-simular-valor-limpio-519.png`, `10-progreso-running-1440.png`, `11-progreso-indeterminado-1440.png`, `12-progreso-queued-1440.png`, `13-progreso-queued-519.png`.

## Distinciones del dictamen

| Área del auditor | Qué debe quedar visible | Tests que lo cubren | Resultado |
| --- | --- | --- | --- |
| Walk-forward ≠ contrafactual | Resumen, métricas y JSON llevan `studyExperiment` y etiqueta humana. Si falta el dato, hueco; no se inventa hindsight. | `sim-walk-model.test.ts` (`etiqueta walk-forward y contrafactual sin mezclarlos`); Vitest simulador (`el contrafactual etiqueta métricas…`); `test_dia_d_sim_value_run.py` (`mode A` → `counterfactual`, `mode B` → `walk_forward`); E2E mock picker + CARTERA; E2E gráfico picker/horizontes/etiquetas | PASS |
| Run parcial no realimenta | Backend aborta en `study_run_is_certifiable`. Sin asientos ni `apply_feedback_signal`. UI: «solo informe». | `test_persist_partial_run_does_not_apply_feedback`; Vitest panel y simulador parcial; E2E mock «run parcial no escribe diario» | PASS |
| Realimentación virtual ≠ AUTO real | Worker SIM off por defecto; copy y panel declaran dinero virtual y `activationAllowed=false`. | `test_worker_stays_off_by_default`; E2E CARTERA y parcial; panel Vitest | PASS |
| Calidad fail-closed | Gate de calidad bloquea el estudio largo. | `test_dia_d_study_quality.py`; `test_resolve_pack_value_quality_gate_blocks_long_study` | PASS |
| FA as-of D | Pack posterior a D = missing; distress bloquea compra; con posición, reduce. | `test_dia_d_study_fa.py`; `test_dia_d_study_walk_fa.py` | PASS |
| Embudo walk-forward | TOP-3 as-of sin barras futuras; mínimo 60 barras PIT. | `test_dia_d_study_funnel.py` | PASS |
| Contrafactual no recorta por trial | Horizonte largo usa mercado certificado. | `test_resolve_pack_long_value_range_uses_certified_market_not_trial_date` | PASS |
| Selector compacto | Buscador + listbox; sin muro de chips; símbolo manual. | Vitest `auto-simular-valor-page.test.tsx`; E2E mock y gráfico picker | PASS |

## Endurecimiento tras dictamen (2026-12-19)

Revisión local de las dos garantías señaladas; se cerraron dos huecos que contradecían el dictamen:

- **`studyExperiment` sin inferencia:** `studyExperimentLabel` ya no cae a `honestyLabel`; si falta o es inválido devuelve `Sin dato todavía`. El banner de resultado terminal tampoco infiere desde el modo elegido en UI. El resultado backend declara `studyExperiment: null` fuera del estudio por valor y lo copia en `metrics.studyExperiment` para el estudio por valor. La exportación y la evidencia de sesión (`DiaDSessionEvidenceV1Dto`) conservan el valor declarado o `null`; el modo de evidencia ya no se deriva del modo de UI.
- **Realimentación fail-closed:** `study_run_is_certifiable` exige `studyExperiment` válido (`walk_forward` o `counterfactual`). `persist_study_feedback_after_run` rechaza ausencia (`study_experiment_missing`) y discrepancia con el resultado (`study_experiment_mismatch`), declara el hueco en `declaredGaps` y no escribe diario ni aplica señal. El worker ya no rellena `experiment` con `"walk_forward"`: pasa únicamente el declarado por el resultado.
- Tests nuevos: `test_missing_study_experiment_is_not_certifiable`, `test_persist_missing_study_experiment_declares_gap_and_skips`, `test_persist_experiment_mismatch_fails_closed`, `test_process_next_passes_declared_experiment_without_inference` (parametrizado), `no infiere el experimento desde honestyLabel si falta studyExperiment`, `sin studyExperiment declara hueco aunque haya honestyLabel o modo A`, `guardar evidencia conserva studyExperiment en modo y métricas` y asserts de `metrics.studyExperiment` en value run.

## Batería ejecutada (2026-12-19)

| Suite | Comando / alcance | Resultado |
| --- | --- | --- |
| Python DÍA-D | calidad, FA, embudo, feedback, walk FA, `test_dia_d_sim_walk.py`, `test_dia_d_sim_runs.py`, worker, value run | **140 passed** |
| Vitest | modelo/simulador/feedback/honesty/panel/picker | **66 passed** (7 ficheros) |
| Playwright mock + gráficos | `E2E_RUN=1` · `gp-e2e-value-dia-d-sim` | **8 passed** (pasada previa; no re-ejecutado aquí por falta de navegador) |
| Typecheck web | `pnpm --filter @bolsa/web typecheck` | OK |
| ESLint tocados | picker, simulador, modelo, panel, specs E2E | 0 errores |
| Ruff tests Python tocados | feedback, FA, walk FA, value run, worker | All checks passed |

Los 125 tests comunicados en una pasada anterior no sustituyen esta corrida.

## UI real (stack local arriba)

`http://localhost:5173/auto/simular-valor` con API en `:3002`:

- Buscador `ACS` deja solo `ACS · ACS` en el listbox de Estudio.
- Al elegir ACS: URL con `symbol=ACS` e `instrumentId`, «Valor en estudio: ACS · ACS».
- Horizonte por defecto **5 años** (`2021-12-19` con hoy `2026-12-19`). **1 año** → `2025-12-19`; **5 años** vuelve a `2021-12-19`.
- Etiqueta por defecto: «Walk-forward: cómo habría operado la APP». Modo A: «Contrafactual: reglas de hoy hacia atrás».
- Banner: dinero virtual; AUTO inactivo.

No se lanzó un run real de 5 años en esta verificación de navegador (calidad/PIT pueden fallar cerrado; no se inventan barras).

## Capturas

- `00-simular-valor-picker.png` — picker compacto (mock).
- `01-estudio-sim-svg-player.png` — reproductor SVG en ESTUDIO.
- `02-value-dia-d-movie-inicial.png` — película al primer día.
- `03-value-dia-d-movie-hoy.png` — película al llegar a HOY.
- `04-horizontes-etiquetas.png` — ACS, 5 años, contrafactual.
- `05-diario-aplicado.png` — mismo recorrido al HOY (el diario queda bajo el pliegue; el E2E afirma el asiento `reweight_up` y `activationAllowed=false`).

## Fuera de alcance (sin cambio)

- Cartera AUTO 4–5 años.
- Encender worker SIM, PAPER o AUTO real.
- Completar sector PIT o FA anterior a `2022-12-31`.
- Inventar barras o retrofechar fundamentales.
