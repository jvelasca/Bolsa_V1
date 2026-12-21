# Validación DÍA-D de BBVA y política de estudio virtual

**Fecha:** 2026-12-21  
**Valor:** BBVA (BME, `cmvqgdwcw0001xn4gctx3pvn0`)  
**Ventana:** 2021-12-21 → 2026-12-21 (1279 sesiones)  
**Entorno:** API local `127.0.0.1:8000`, web local `127.0.0.1:5173`, worker de runs DÍA-D activo.

> **Dictamen (doble lectura):** **PASS provisional** de la matriz interna BBVA ejecutada y documentada según las evidencias enlazadas; **REFUTED / `lags_buy_and_hold`** frente a Buy & Hold (+320,58 %). El resultado favorable de Modo B + `estudio_concentrado` respecto al umbral interno del +15 % **no autoriza promoción** ni operativa real: sigue siendo un experimento virtual con `activationAllowed=false`, política activa deshabilitada y AUTO/PAPER/SIM real apagados.
>
> **Paquete de auditoría externa:** [acta de cierre BBVA](acta-cierre-estudio-dia-d-bbva-2026-12-21.md) · [manifiesto SHA-256](bbva-evidence-manifest.json) · [guía de auditoría externa](bbva-guia-auditoria-externa-2026-12-21.md) · verificador offline `apps/api-python/scripts/dia_d_bbva_evidence_audit.py`. Esta validación es documental; la certificación independiente requiere ejecutar el verificador sobre los artefactos publicados y revisar los límites declarados en la guía.

## 1. Resumen ejecutivo

La simulación DÍA-D **no estaba rota**: el motor bloqueaba las compras porque la cuenta no tenía política activa guardada y el servidor aplicaba la política por defecto con `enabled=false`. Con una política de estudio virtual `enabled=true` el motor ejecuta compras, ventas, stops, objetivos y round-trips reales sobre dinero virtual. El bajo retorno del smoke inicial (+1,15 %) se explicaba por el sizing de 5.000 € por compra, que dejaba una exposición media del 0,30 %.

La matriz real Modo A/B × perfil de estudio (4 runs) completó los 4 casos sin truncado ni huecos y todos pasaron `verify_artifact`:

- **Modo B + `estudio_concentrado`:** **+22,54 %** neto, 33 fills (14 BUY / 19 SELL), 19 round-trips cerrados, 55 eventos de rotación. **Cumple el objetivo ≥ +15 %.**
- **Modo A + `estudio_concentrado`:** **+6,83 %** neto, 20 fills (7 BUY / 13 SELL), 17 round-trips cerrados. **No alcanza el objetivo ≥ +20 %**. Se documenta la causa sin ocultar datos: el finalista congelado `price_above_sma200` solo estuvo en mercado 59 de 1279 sesiones (exposición media 2,93 %); las salidas estándar de la estrategia y su filtro de tendencia dejan el capital en caja el 97,07 % del tiempo.
- En ambos modos el retorno queda muy por debajo de Buy & Hold (+320,58 %); el veredicto del servidor es `REFUTED` por `lags_buy_and_hold`.
- La **política activa** (deshabilitada) y las **políticas guardadas** no cambiaron: digests idénticos antes/después y `policyCheck.ok=true`.
- La UI avisa y bloquea el lanzamiento accidental con política deshabilitada, permite elegir política de estudio virtual y muestra resultados coherentes con los artefactos de API.

## 2. Causa de las 0 operaciones y del bajo retorno inicial

### 2.1. 0 operaciones con la política por defecto

- La cuenta `default-account-seed` no tiene política activa persistida en PostgreSQL.
- El servidor devuelve la política por defecto con `enabled=false`.
- En el tick de simulación, `plan_v2_tick` rechaza toda compra con el motivo `portfolio_auto_policy_disabled`; sin compras no puede haber ventas, round-trips ni beneficio.
- La UI anterior no advertía de forma destacada que esa política estaba deshabilitada, por lo que un lanzamiento con «Política activa» producía 0 fills.

### 2.2. Bajo retorno del smoke inicial

El artefacto legado `smoke-estudio-BBVA-2026-12-21.json` (run `fcdf7e0d9964441496027d81d`) usaba una política virtual habilitada, pero con `buyNotionalMax=5000`:

| Métrica | Valor |
|---|---:|
| Retorno neto | +1,1538 % |
| Exposición media | 0,2965 % |
| Turnover | 1,4072 |
| Drawdown máximo | 0,5942 % |
| Fills | 33 (según diagnóstico del run) |

El motor sí operaba; el límite de 5.000 € por compra impedía que la estrategia tuviera un peso material sobre 100.000 € de capital virtual.

## 3. Implementación realizada

### 3.1. Política de estudio virtual

- `apps/web/src/features/auto-sim-walk/value-dia-d-study-policy.ts`: helper puro `buildVirtualStudyPolicy`, perfiles declarados, detección de política deshabilitada y detección de resultado con política deshabilitada y 0 fills.
- La política se envía **inline** en `POST /api/dia-d-sim/runs` con `savedPolicyId: null`; se eliminan las claves gestionadas por el servidor (`accountId`, `version`, `isDefault`, `id`, etc.) y el servidor la congela en `run.result.policyIdentity` (`frozen=true`).
- `apps/api-python/src/bolsa_api/api/v1/routes/dia_d_sim.py`: sanea los knobs del inline con `sanitize_policy_knobs`.
- `packages/py/application/src/bolsa_application/dia_d_sim_runs.py`: admite además `targetPositions` y `maxCorrelationClusterExposurePct` en la lista de knobs permitidos.

### 3.2. Perfiles de estudio

| Knob | `estudio_20` | `estudio_concentrado` |
|---|---:|---:|
| `enabled` | `true` | `true` |
| `buyNotionalMax` | 20.000 € | 100.000 € |
| `maxPositionPct` | 20 % | 95 % |
| `maxSingleNamePct` | 20 % | 95 % |
| `riskBudgetPct` | 10 % | 10 % |
| `maxRiskPerTradePct` | 2 % | 10 % |
| `maxOpenPositions` | base | 1 |
| `targetPositions` | base | 1 |
| `minNamesTarget` | base | 1 |
| `maxSectorExposurePct` | base | 95 % |
| `maxCorrelationClusterExposurePct` | base | 95 % |
| `cashReserveMin` | base | 0 € |

Ajustes necesarios durante la validación, sin tocar reglas de estrategia:

- `estudio_concentrado` fija `minNamesTarget=1` y `targetPositions=1` para cumplir la validación `minNamesTarget <= maxOpenPositions` con una sola posición.
- `maxPositionPct` y `maxSingleNamePct` se fijan en **95 %** en lugar de 100 %: con 100 % la compra de casi todo el capital junto con comisión, spread y slippage provocaba rechazos por caja insuficiente. Con 95 % se ejecutan todas las compras previstas dejando margen para costes.

### 3.3. UI del simulador DÍA-D

- Selector de política con la opción «Política de estudio virtual (no guarda cambios)» y perfil de estudio.
- Aviso visible cuando la política seleccionada está deshabilitada, explicando `portfolio_auto_policy_disabled`.
- Bloqueo del lanzamiento accidental en deshabilitado salvo confirmación explícita; si falla la consulta de política activa se mantiene el flujo sin bloqueo falso.
- Banner de resultado cuando `policyIdentity.knobs.enabled === false` y hay 0 fills, indicando la causa y ofreciendo relanzar con política de estudio.

### 3.4. Script de matriz y snapshot

`apps/api-python/scripts/dia_d_estudio_smoke_api.py` admite `--mode A|B`, `--policy-profile estudio_20|estudio_concentrado|smoke`, `--matrix`, validación estricta de artefactos y captura del snapshot de política/finalista/feedback antes y después.

- La matriz ejecuta primero Modo A y después Modo B.
- Se añadió `_sanitize_db_dsn` para que el fallback de `strategy-top` desde PostgreSQL elimine el parámetro `schema=public` propio del DSN de Prisma/SQLAlchemy. Antes de este arreglo el snapshot no podía leer el finalista (`invalid URI query parameter: "schema"`).
- El snapshot final captura el finalista con `source: db_fallback` y `ok: true`.

## 4. Matriz real BBVA (API)

Parámetros comunes: `initialCapital=100000`, `maxTradingDays=1600`, `slippageBps=5`, `seed=0`, `computeContrast=false`, `allowSectorAsOfFallback=false`; en Modo B `labPoolTopK=5`. Preflight PIT: listo, sector `Entidades Financieras` (asOf 2021-11-11), FA PIT `ok` desde 2021-02-12.

| Modo | Perfil | runId | Fills (BUY/SELL) | Cerradas | Retorno neto | B&H | Exceso vs B&H | DD máx. | Turnover | Exposición media | Verificación |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| A | `estudio_20` | `83213f484666475ab1b3fedd2` | 20 (7/13) | 13 | +1,2441 % | +320,5848 % | −319,3407 % | 1,0508 % | 2,3371 | 0,5301 % | OK |
| A | `estudio_concentrado` | `9cd553ffdce14ccf8d56a3e53` | 20 (7/13) | 17 | +6,8348 % | +320,5848 % | −313,7500 % | 5,8345 % | 12,9118 | 2,9279 % | OK |
| B | `estudio_20` | `d4a4e028dd4a4f98970f0f6e2` | 33 (14/19) | 19 | +4,2537 % | +320,5848 % | −316,3310 % | 2,2411 % | 5,1718 | 1,0757 % | OK |
| B | `estudio_concentrado` | `952f4c76be0343c086f1bb67c` | 33 (14/19) | 19 | +22,5358 % | +320,5848 % | −298,0490 % | 9,9092 % | 25,1659 | 5,3180 % | OK |

Todos los runs:

- `status=completed`, `truncated=false`, `declaredGaps=[]`.
- Ventana efectiva `2021-12-21..2026-12-21` con 1279 sesiones.
- `policyIdentity.knobs.enabled=true`, `policyIdentity.frozen=true`, `policyIdentity.source=policy_frozen_in_run`.
- `verification.ok=true`, `failures=[]`.
- `feedbackApplied=true` y `feedbackJournalRecorded=true`.
- Sin posición abierta al final (todos los lotes comprados quedaron cerrados).
- Costes de referencia aplicados: comisión 10 bps, spread 2 bps, slippage 5 bps; `returnBasis=net_reference_costs`, `curveBasis=mark_to_market_virtual_book`.

### 4.1. Modo A con `estudio_concentrado`: objetivo ≥ +20 % no alcanzado

- Estrategia congelada: `preset:price_above_sma200` (`source=finalist_hoy`, `selection=frozen_finalist_hoy`, `honestyLabel=counterfactual`).
- 7 ciclos de entrada (20 fills, 7 compras y 13 ventas), 17 round-trips cerrados por lotes: 13 ganadores y 4 perdedores (`hitRate=0,7647`).
- `concentration.measuredDays=59`: la estrategia solo estuvo expuesta 59 de 1279 sesiones; exposición media 2,93 % y caja media 97,07 %. No es que el sizing no dejara comprar: las compras se ejecutaron; la estrategia permanece plana la mayor parte del periodo.
- Las salidas estándar (`thesis_invalidation`, `structural_stop`, `trail`, `target_1`, `target_2`) cierran las posiciones cuando el precio pierde la referencia de tendencia o alcanza objetivos, y las nuevas entradas requieren un nuevo cruce al alza del filtro; con una tendencia alcista larga ya en curso, hay pocas ventanas de entrada nuevas.
- Se registraron 6 vetos de régimen (`vetoHistogram.regime_invalid=6`).
- Resultado: **+6,83 %** y drawdown máximo 5,83 %. Es material frente al smoke inicial (+1,15 %) y demuestra operativa real, pero **no cumple el criterio de aceptación de ≥ +20 % para Modo A**. No se modificaron reglas de estrategia ni salidas para forzarlo; se deja como hallazgo y seguimiento separado.

### 4.2. Modo B con `estudio_concentrado`: objetivo ≥ +15 % alcanzado

- Modo walk-forward: en cada fecha se evalúa el catálogo PIT actual con datos ≤ D; `catalogVersion=1+headless_pit_v1`, `pitCatalogBasis=current_catalog_evaluated_historically`.
- 55 `rotationEvents` con re-funnel semanal/degradación; hasta 11 presets objetivo distintos (`stoch_oversold`, `rsi_mean_reversion`, `adx_di_trend`, `ichimoku_tk_cross`, `rsi_oversold_bounce`, `pullback_in_uptrend`, `cci_oversold`, `golden_cross`, `ma_stack_bullish`, `vwap_reclaim`, `price_above_sma200`).
- 14 ciclos de entrada, 33 fills (14 compras / 19 ventas), 19 round-trips cerrados: 15 ganadores y 4 perdedores (`hitRate=0,7895`).
- `concentration.measuredDays=85`: más tiempo en mercado que Modo A y rotación hacia oportunidades de entrada; exposición media 5,32 %, turnover 25,17.
- Resultado: **+22,54 %** neto, drawdown máximo 9,91 %, Sharpe 0,6791. **Cumple el objetivo ≥ +15 %.**
- Aun así, no bate a Buy & Hold (+320,58 %): exceso −298,05 %, veredicto del servidor `REFUTED` por `lags_buy_and_hold`. El feedback virtual se aplicó y quedó journalizado; no cambia la política activa.

## 5. Aislamiento de la política activa y políticas guardadas

Evidencia: `bbva-policy-snapshot-antes-despues.json`.

| Comprobación | Antes | Después | Resultado |
|---|---|---|---|
| Política activa (`enabled`) | `false` | `false` | Sin cambios |
| Digest política activa | `870b5619...` | `870b5619...` | Igual |
| Nº políticas guardadas | 1 | 1 | Sin cambios |
| Digest políticas guardadas | `7b506645...` | `7b506645...` | Igual |
| Finalista del valor | v18 `#1 price_above_sma200`, `#2 ma_stack_bullish`, `#3 vwap_reclaim` | Igual | Sin cambios de slots |
| `policyCheck.ok` | — | `true` | OK |

- El snapshot `strategyTop` se obtuvo por `db_fallback` (estado `active`, versión 18, `ok=true`) y es idéntico antes/después.
- El diario de feedback virtual se actualizó con el último run de la matriz (`valueFeedbackLatest` pasó de `f986246c...` a `952f4c76...`), como trazabilidad esperada; no es política activa ni guardada.
- No se guardó, promovió ni modificó ninguna política de la cuenta. Los runs de estudio llevan su política congelada en `run.result.policyIdentity`.

## 6. Verificación en UI

URL: `http://127.0.0.1:5173/auto/simular-valor?symbol=BBVA&instrumentId=cmvqgdwcw0001xn4gctx3pvn0&diaD=2021-12-21&from=estudio`.

- **Aviso de política deshabilitada:** al seleccionar «Política activa», la UI muestra el aviso de que el motor no abrirá compras (`portfolio_auto_policy_disabled`) y exige confirmación explícita o cambiar a política de estudio. Captura: `bbva-ui-aviso-politica-deshabilitada-2026-12-21.png`.
- **Selector de estudio:** opción «Política de estudio virtual (no guarda cambios)» con perfil «Estudio concentrado mono-valor (hasta 100.000 €)»; el texto explica el 95 % por posición y que se envía inline sin modificar la política activa.
- **Modo A en UI** (run `253cd1e3d983487193ace7256`): 20 fills, 17 round-trips cerrados, balance 106.834,77 €, +6,83 %, ventana completa 1279/1279, sin huecos declarados; feedback virtual aplicado. Captura: `bbva-ui-sim-A-estudio-concentrado-2026-12-21.png`.
- **Modo B en UI** (run `f986246c47d2428e81cd05bbe`): resumen final con retorno neto +22,54 %, drawdown máximo 9,91 %, Sharpe 0,6791, B&H +320,58 %, exceso −298,05 %, 33 fills, 19 operaciones cerradas y tabla de 33 operaciones (BUY/SELL, precios y motivos). Captura: `bbva-ui-sim-B-estudio-concentrado-2026-12-21.png`.
- Los valores de UI coinciden con los artefactos de API para el perfil concentrado: Modo A +6,83 % (API +6,8348 %) y Modo B +22,54 % (API +22,5358 %).

## 7. Tests y validación final

| Comprobación | Comando | Resultado |
|---|---|---|
| Tests web afectados | `pnpm --filter @bolsa/web exec vitest run src/features/auto-sim-walk/value-dia-d-study-policy.test.ts src/features/auto-sim-walk/value-dia-d-simulator.test.tsx` | 2 archivos, **47 tests passed** (7 helper + 40 simulador) |
| Tests Python afectados | `uv run pytest apps/api-python/tests/test_dia_d_estudio_smoke_api.py apps/api-python/tests/test_dia_d_sim_route_freeze.py -q` | **16 passed** |
| Typecheck web | `pnpm --filter @bolsa/web typecheck` | OK (`tsc -b --noEmit`) |
| Lint web | `pnpm --filter @bolsa/web lint` | OK (solo warning preexistente de `MODULE_TYPELESS_PACKAGE_JSON`) |
| Ruff Python | `uv run ruff check apps/api-python/scripts/dia_d_estudio_smoke_api.py apps/api-python/tests/test_dia_d_estudio_smoke_api.py apps/api-python/src/bolsa_api/api/v1/routes/dia_d_sim.py apps/api-python/tests/test_dia_d_sim_route_freeze.py packages/py/application/src/bolsa_application/dia_d_sim_runs.py --config pyproject.toml` | OK (`All checks passed!`) |

Cobertura de tests relevante:

- Detección de política activa y guardada deshabilitada; construcción del payload inline sin claves de servidor; perfiles de sizing; detección de 0 fills con política deshabilitada.
- UI: aviso/bloqueo con política deshabilitada, lanzamiento con estudio virtual sin `maxTradingDays`, y banner de causa con 0 fills.
- Backend: un run con `policy` inline no modifica la política activa ni las guardadas y queda congelada en `policyIdentity`.
- Script: perfiles, orden de matriz, reglas de verificación de artefactos, comparación de snapshots y saneado del DSN.

## 8. Límites y conclusiones

- **Dinero virtual:** no se enviaron órdenes reales, no se activó AUTO live ni PAPER y no se modificó la política activa (que sigue deshabilitada).
- **Sin cambios de estrategia:** no se tocaron reglas de preset, funnel PIT, salidas, stops ni objetivos para forzar resultados. El resultado por debajo de B&H se reporta tal cual (`REFUTED / lags_buy_and_hold`).
- **Lectura de los resultados:** Modo A valida que el motor opera con el finalista congelado, pero su política de entradas/salidas deja poco tiempo en mercado y no alcanza el listón de +20 %; Modo B, con re-funnel semanal, sí obtiene un retorno material (+22,54 %) y supera el objetivo de +15 % para este estudio mono-valor.
- **No generalización:** la matriz es una validación de BBVA con dinero virtual; no demuestra superioridad general de los presets ni autoriza operativa real. Los costes de referencia y el slippage de 5 bps ya están incluidos en el retorno neto.
- **Feedback virtual:** los runs registran feedback y diario (4 asientos por run en el resumen de UI); es un mecanismo virtual de seguimiento y no una activación de operativa real.

## 9. Evidencia archivada

Directorio `docs/engineering/evidence/dia-d-estudio-2026-12-19/`:

- `bbva-sim-A-estudio_20.json` (run `83213f484666475ab1b3fedd2`)
- `bbva-sim-A-estudio_concentrado.json` (run `9cd553ffdce14ccf8d56a3e53`)
- `bbva-sim-B-estudio_20.json` (run `d4a4e028dd4a4f98970f0f6e2`)
- `bbva-sim-B-estudio_concentrado.json` (run `952f4c76be0343c086f1bb67c`)
- `bbva-policy-snapshot-antes-despues.json`
- `smoke-estudio-BBVA-2026-12-21.json` (run legado `fcdf7e0d9964441496027d81d`)
- `bbva-ui-aviso-politica-deshabilitada-2026-12-21.png`
- `bbva-ui-sim-A-estudio-concentrado-2026-12-21.png`
- `bbva-ui-sim-B-estudio-concentrado-2026-12-21.png`

## 10. Paquete de auditoría externa

- [Acta de cierre del estudio DÍA-D BBVA](acta-cierre-estudio-dia-d-bbva-2026-12-21.md): dictamen, hallazgos, salvaguardas y trazabilidad remota.
- [Manifiesto SHA-256 de la evidencia BBVA](bbva-evidence-manifest.json): hashes canónicos (LF en texto, crudos en PNG) de los 4 artefactos de matriz, snapshot de política, smoke legado, 3 capturas UI y esta validación.
- [Guía de auditoría externa](bbva-guia-auditoria-externa-2026-12-21.md): descarga desde GitHub, ejecución del verificador, mapa afirmación-campo y límites.
- Verificador offline: `apps/api-python/scripts/dia_d_bbva_evidence_audit.py` (solo biblioteca estándar; sin API, base de datos ni escritura).
- Los artefactos crudos no se modificaron para producir este paquete; los hashes y el commit de Git fijan su integridad.
