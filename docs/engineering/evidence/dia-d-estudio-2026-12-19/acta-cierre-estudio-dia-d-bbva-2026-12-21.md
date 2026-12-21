# Acta de cierre del estudio DÍA-D BBVA (2026-12-21)

> **Dictamen:** **PASS provisional** de la matriz BBVA ejecutada y documentada según las evidencias de este paquete; **REFUTED / `lags_buy_and_hold`** frente a Buy & Hold (+320,58 %). Los cuatro casos quedan por debajo del referente. El resultado de Modo B + `estudio_concentrado` (+22,54 %) supera el umbral interno experimental del +15 %, pero **no autoriza promoción** ni operativa real. `activationAllowed=false`; política activa y políticas guardadas sin cambios; AUTO/PAPER/SIM real apagados.

## 1. Objeto y alcance

Dejar constancia documental del cierre del estudio virtual DÍA-D largo por valor **BBVA** (`cmvqgdwcw0001xn4gctx3pvn0`, BME), ventana `2021-12-21 → 2026-12-21` (1.279 sesiones), ejecutado en entorno local (`127.0.0.1:8000` API, `127.0.0.1:5173` web, worker DÍA-D activo) con dinero virtual y política de estudio inline congelada por run.

El cierre es **documental y de estudio**: no modifica el dictamen económico emitido por el servidor, no reabre artefactos crudos y no autoriza operar con dinero real ni activar workers. Precisión de auditoría: esta acta la emite la parte autora a partir de su informe; no es una certificación independiente. La certificación externa requiere ejecutar el verificador offline sobre los artefactos publicados y revisar los límites de la §6.

## 2. Matriz BBVA ejecutada

Parámetros comunes: `initialCapital=100000`, `maxTradingDays=1600`, `slippageBps=5`, `seed=0`, `computeContrast=false`, `allowSectorAsOfFallback=false`; en Modo B `labPoolTopK=5`. Costes de referencia: comisión 10 bps, spread 2 bps, slippage 5 bps (`returnBasis=net_reference_costs`, `curveBasis=mark_to_market_virtual_book`). Todos los runs: `status=completed`, `truncated=false`, `declaredGaps=[]`, 1.279 sesiones, `policyIdentity.frozen=true`, `policyIdentity.knobs.enabled=true`, `verification.ok=true` y feedback virtual journalizado.

| Modo | Perfil | runId | Fills (BUY/SELL) | Cerradas | Retorno neto | B&H | Exceso vs B&H | DD máx. | Turnover | Exposición media | Objetivo interno |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| A | `estudio_20` | `83213f484666475ab1b3fedd2` | 20 (7/13) | 13 | +1,2441 % | +320,5848 % | −319,3407 % | 1,0508 % | 2,3371 | 0,5301 % | — |
| A | `estudio_concentrado` | `9cd553ffdce14ccf8d56a3e53` | 20 (7/13) | 17 | +6,8348 % | +320,5848 % | −313,7500 % | 5,8345 % | 12,9118 | 2,9279 % | No alcanza +20 % |
| B | `estudio_20` | `d4a4e028dd4a4f98970f0f6e2` | 33 (14/19) | 19 | +4,2537 % | +320,5848 % | −316,3310 % | 2,2411 % | 5,1718 | 1,0757 % | — |
| B | `estudio_concentrado` | `952f4c76be0343c086f1bb67c` | 33 (14/19) | 19 | +22,5358 % | +320,5848 % | −298,0490 % | 9,9092 % | 25,1659 | 5,3180 % | Alcanza +15 % |

Dictamen del servidor en los cuatro casos: **`REFUTED`**, motivo **`lags_buy_and_hold`**, señal `dia_d_refuted`. Los cuatro retornos netos quedan por debajo de Buy & Hold.

- **Modo A (`counterfactual`):** finalista congelado `preset:price_above_sma200` (`source=finalist_hoy`, `selection=frozen_finalist_hoy`). No se modificaron reglas de estrategia, salidas, stops ni objetivos.
- **Modo B (`walk_forward`):** embudo PIT con re-funnel semanal; 55 eventos de rotación y hasta 11 presets objetivo. El último `strategyDefinitionId` registrado en el veredicto es `preset:bollinger_lower_bounce`.
- **Smoke legado fuera de la matriz:** `smoke-estudio-BBVA-2026-12-21.json` (run `fcdf7e0d9964441496027d81d`) usó política virtual habilitada con `buyNotionalMax=5000`; obtuvo +1,1538 % neto, 0,2965 % de exposición media, 1,4072 de turnover, 0,5942 % de drawdown máximo y 33 fills (14 BUY / 19 SELL), 19 round-trips cerrados. Se conserva como referencia histórica y no forma parte de los cuatro casos de la matriz.
- **Ejecuciones antiguas fallidas:** los lanzamientos previos con política efectiva deshabilitada (`portfolio_auto_policy_disabled`, 0 operaciones) quedan fuera de la matriz final y no se publican como casos; se conservan en el historial local sin borrado.

## 3. Hallazgos técnicos

1. **Política deshabilitada identificada y bloqueada en UI.** La cuenta `default-account-seed` no tenía política activa persistida; el servidor devolvía la política por defecto con `enabled=false` y el motor rechazaba las compras con `portfolio_auto_policy_disabled`, produciendo 0 fills sin ventas ni round-trips. La UI ahora avisa y exige confirmación explícita o cambio a política de estudio para evitar el lanzamiento accidental. Es una corrección de seguridad operativa, no un cambio de estrategia.
2. **Política virtual aislada y congelada.** La configuración de estudio se envía inline (`savedPolicyId=null`) y el servidor la congela en `run.result.policyIdentity` (`frozen=true`, `source=policy_frozen_in_run`), sin guardar ni modificar la política activa o las guardadas. El snapshot antes/después confirma digests idénticos: política activa `enabled=false` (`870b5619…`), 1 política guardada (`7b506645…`), `policyCheck.ok=true`. El finalista (`strategyTop`, versión 18, `db_fallback`, `ok=true`) también es idéntico antes/después.
3. **Modo A concentrado: baja exposición, no sizing bloqueado.** El +6,83 % no demuestra por sí solo que la estrategia sea ineficaz: con las reglas congeladas, la exposición medida fue de 59 de 1.279 sesiones (media 2,93 %, caja media 97,07 %). Las compras se ejecutaron; las salidas estándar (`thesis_invalidation`, `structural_stop`, `trail`, `target_1`, `target_2`) y el filtro de tendencia dejan el capital en caja la mayor parte del tiempo. No procede atribuir rendimiento potencial no observado ni cambiar salidas para alcanzar el objetivo.
4. **Modo B concentrado: umbral interno superado, benchmark no superado.** El +22,54 % cumple el objetivo experimental ≥ +15 % con 19 round-trips cerrados y 33 fills, pero queda muy por debajo de Buy & Hold (+320,58 %; exceso −298,05 %). El resultado favorable respecto al umbral interno no invalida el dictamen comparativo `REFUTED / lags_buy_and_hold` ni autoriza promoción.
5. **Trazabilidad y arreglo `strategy-top`.** Los cuatro JSON completados, el snapshot de política y este acta permiten reconstruir la matriz. El script de captura sanea el DSN (`schema=public`) para que `strategy-top` no falle por parámetro de esquema inválido y el snapshot del finalista se capture por `db_fallback` con `ok=true`. El snapshot también registra el avance esperado de `valueFeedbackLatest` hasta el último run de la matriz (`952f4c76…`), sin afectar a política activa ni guardada.

## 4. Dictamen

- **PASS provisional** — matriz BBVA ejecutada y documentada según las evidencias enlazadas en la §7.
- **REFUTED** — ventaja frente a Buy & Hold no demostrada en ninguno de los cuatro casos; motivo del servidor `lags_buy_and_hold`.

No se confunde el resultado de Modo B concentrado con una autorización para promocionar la estrategia. Sigue siendo un experimento virtual; el resultado favorable respecto al umbral interno no invalida el dictamen comparativo ni convierte el estudio en certificación independiente.

## 5. Salvaguardas y decisiones expresas

- Política activa de la cuenta: `enabled=false`, `version=1`, `updatedAt=null`; sin mutación.
- Políticas guardadas sin cambios (1 política, digest idéntico antes/después); no se guardó, promovió ni modificó ninguna política.
- `activationAllowed=false`; workers AUTO/PAPER/SIM real desactivados; sin órdenes reales; solo dinero virtual.
- Ninguna promoción automática por alcanzar el umbral interno del +15 %; ninguna fusión automática del PR.
- Las ejecuciones antiguas fallidas quedan fuera de la matriz final, pero conservadas en el historial.
- PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) permanece `OPEN` y sin fusionar como evidencia histórica; `main` intacta en `04796120dc9148faea3963c9b0f295ce0d3a6d8b`.

## 6. Alcance y límites de la auditoría

- Lo que un auditor externo **sí puede comprobar desde GitHub**: integridad de los artefactos y del snapshot contra el manifiesto SHA-256; consistencia interna de runs, ventana, política congelada, fills, round-trips, métricas, veredictos, objetivos y snapshot; ausencia de cambios en política activa/guardadas según el snapshot; y estado del PR/CI.
- Lo que **no** puede certificarse solo desde GitHub: el estado real de la base de datos local, el worker, la UI en vivo, las ejecuciones fallidas históricas, los datos PIT de mercado que alimentaron el motor ni la reproducción completa del backtest sin ese entorno. El snapshot y los artefactos son declaraciones del entorno local; el verificador comprueba coherencia e integridad, no la veracidad de la fuente original.
- Los hashes del manifiesto se calculan sobre bytes canónicos LF para texto (como se almacenan en Git/GitHub) y bytes crudos para PNG; en checkout Windows con CRLF se normaliza CRLF→LF antes de hashear texto.
- Este acta y la guía de auditoría quedan fuera del manifiesto para poder registrar después la trazabilidad remota sin alterar los hashes de la evidencia cruda.

## 7. Evidencia y paquete de auditoría

Directorio `docs/engineering/evidence/dia-d-estudio-2026-12-19/`:

- Artefactos de matriz: [bbva-sim-A-estudio_20.json](bbva-sim-A-estudio_20.json), [bbva-sim-A-estudio_concentrado.json](bbva-sim-A-estudio_concentrado.json), [bbva-sim-B-estudio_20.json](bbva-sim-B-estudio_20.json), [bbva-sim-B-estudio_concentrado.json](bbva-sim-B-estudio_concentrado.json).
- [bbva-policy-snapshot-antes-despues.json](bbva-policy-snapshot-antes-despues.json) — aislamiento de política y estado del finalista antes/después.
- [smoke-estudio-BBVA-2026-12-21.json](smoke-estudio-BBVA-2026-12-21.json) — smoke legado fuera de la matriz.
- Capturas UI: [aviso política deshabilitada](bbva-ui-aviso-politica-deshabilitada-2026-12-21.png), [Modo A concentrado](bbva-ui-sim-A-estudio-concentrado-2026-12-21.png), [Modo B concentrado](bbva-ui-sim-B-estudio-concentrado-2026-12-21.png).
- [bbva-validacion-dia-d-2026-12-21.md](bbva-validacion-dia-d-2026-12-21.md) — informe técnico de validación.
- [bbva-evidence-manifest.json](bbva-evidence-manifest.json) — manifiesto SHA-256 de los 10 ficheros anteriores.
- [bbva-guia-auditoria-externa-2026-12-21.md](bbva-guia-auditoria-externa-2026-12-21.md) — instrucciones de descarga, verificación y límites.
- Verificador offline: `apps/api-python/scripts/dia_d_bbva_evidence_audit.py` (solo biblioteca estándar; sin API, base de datos ni escritura).

## 8. Trazabilidad remota del paquete

Publicación en el repositorio público [jvelasca/Bolsa_V1](https://github.com/jvelasca/Bolsa_V1), rama `feat/dia-d-por-valor-simulador`, PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) **OPEN** y sin fusionar (`mergeStateStatus=CLEAN`); `main` intacta en `04796120dc9148faea3963c9b0f295ce0d3a6d8b`.

### Commits

- `1fca4f5164db173d271f0311c589e93f88e13830` — código, motor, UI, tests y verificador offline.
- `c6df0bd911cacf1de88988c2be844d993c60e2e2` — evidencia BBVA, snapshot, smoke legado, capturas UI, validación, acta, guía y manifiesto SHA-256.
- `94577d6af1269791018e4a6fa1129f0abe9399f0` — corrección del verificador para aceptar rutas Windows del snapshot en CI Linux. El primer push (`c6df0bd9`) tuvo Python CI en `failure` por ese motivo; corregido y CI 5/5 en `success` en el commit final.

### CI del commit final (pull_request #133)

| Workflow | Resultado | Enlace |
|---|---|---|
| Python CI | `success` | [50867856785](https://github.com/jvelasca/Bolsa_V1/actions/runs/50867856785) |
| Frontend CI | `success` | [50867856796](https://github.com/jvelasca/Bolsa_V1/actions/runs/50867856796) |
| Optimize lab | `success` | [50867856814](https://github.com/jvelasca/Bolsa_V1/actions/runs/50867856814) |
| Fase 2 scientific | `success` | [50867856854](https://github.com/jvelasca/Bolsa_V1/actions/runs/50867856854) |
| Gitleaks | `success` | [50867856779](https://github.com/jvelasca/Bolsa_V1/actions/runs/50867856779) |

### Verificación externa simulada (descarga desde GitHub)

Descarga desde `raw.githubusercontent.com` en el commit fijo `94577d6af1269791018e4a6fa1129f0abe9399f0` (manifiesto, 10 ficheros de evidencia y verificador) y ejecución offline del verificador descargado:

- Resultado: **exit 0**, `ok=true`, **565/565 checks**, 4 casos de matriz.
- SHA-256 del manifiesto descargado: `cf843ea2b770d1678a77388f51a2847a34549707974bc00fac1951915263c338`.
- SHA-256 del verificador descargado: `ea4a029500a864648d095e429faf2cd4b1622f910edccec61a25c666de9990f4`.
- SHA-256 del informe JSON de auditoría: `88e4404c493b1d48d42aeb76baa33d13901b85a6408aa5031bdfe682bea2bf26`.

### Comentario de handoff

Comentario publicado y verificado en PR #133: [issuecomment-7922354963](https://github.com/jvelasca/Bolsa_V1/pull/133#issuecomment-7922354963), con enlaces al paquete, commits, CI 5/5, verificación externa, dictamen y salvaguardas.

Este cierre documental actualiza solo el acta y no modifica los artefactos crudos, el manifiesto ni sus hashes; el acta y la guía quedan fuera del manifiesto por diseño para permitir esta trazabilidad posterior.
