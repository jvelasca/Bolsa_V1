# Diseño Cartera AUTO Fase 0 — cartera virtual autónoma y DÍA-D integral

- **Fecha:** 2026-12-15
- **Estado:** Diseño para aprobación (Fase 0). **Solo documentación; no implementado.**
- **Referencia sellada:** `v2.88.247-beta` →
  `04796120dc9148faea3963c9b0f295ce0d3a6d8b`
- **ADR principal:** [ADR-057](../adr/057-cartera-auto-autonoma.md)
- **ADRs relacionados:** [ADR-054](../adr/054-portfolio-auto-self-feeding.md),
  [ADR-055](../adr/055-dia-d-walk-calendario-realidad-c.md),
  [ADR-056](../adr/056-dia-d-sim-walk.md)
- **Premisas:** [PROJECT_PREMISES §7.5 / §7.6](../PROJECT_PREMISES.md)
- **Alcance:** definir la arquitectura de la cartera AUTO virtual completa, la
  evaluación histórica DÍA-D integral, la UI de análisis y el aprendizaje
  gobernado. No se modifica código, configuración, datos, ramas ni tags.

## 1. Resumen ejecutivo

La aplicación ya dispone de motor de decisión, ejecución simulada, política de
cartera por cuenta, reservas, seguimiento de posiciones, feedback y dos
herramientas DÍA-D. Falta convertir esa infraestructura en una cartera
autónoma que:

1. tenga un capital de referencia explícito y una regla de reinversión
   controlada;
2. reparta el presupuesto entre todas las oportunidades de forma conjunta, no
   FIFO, y pueda mantener caja;
3. gestione pesos objetivo, concentración, correlación y rotaciones;
4. separe las salidas de protección de las ventas discrecionales y pase ambas
   por un gate común;
5. pueda evaluarse en un DÍA-D continuo de cuatro o cinco años sin lookahead ni
   supervivencia, con un único libro y estado persistente;
6. explique cada jornada y cada operación en una UI con cursor temporal único;
7. aprenda en circuitos separados y proponga cambios solo con promoción
   gobernada.

La premisa transversal es que **AUTO proponga una operación, una simulación la
ejecute y una verificación acredite resultados son hechos distintos**. Ninguno
de los tres autoriza por sí solo a declarar una estrategia o cartera ganadora.

## 2. Base sellada verificada

La auditoría externa se contrastó en solo lectura contra el tag
`v2.88.247-beta`. El informe es sustancialmente correcto, con estas
precisiones que gobiernan el diseño:

| Área | Verificación | Evidencia / matiz para el diseño |
| --- | --- | --- |
| Motor y ejecución virtual | Verificado | `auto_simulation_worker.py` encadena plan, snapshot, política/riesgo, reservas, `submit_simulated_order`, gestión de posiciones, salidas/reconciliación y journal. Workers AUTO y Sim Walk OFF por defecto; `PAPER_D_EXECUTE` opt-in; kill-switch y barreras SIM activas. |
| Defaults de política | Verificado | `portfolio_auto_policy.py:35-60`: `enabled=false`, riesgo 1 %, presupuesto 6 %, compra 100–5.000 €, venta mín. 50 €, reserva 0 €, gross máx. `None`, cupos día/semana `None`, máx. 10 posiciones, sector 40 %, valor 20 %, nombres objetivo 3, top auto-adopt 1, feedback `governed`. `to_risk_allocator_config` usa `min(maxPositionPct, maxSingleNamePct)` (`:208-217`). |
| Campos no editables en UI | Verificado | `portfolioGrossMax`, `maxSingleNamePct` y `requireLabValidated` existen en modelo/API, pero no se renderizan como campos en `portfolio-auto-policy-panel.tsx:175-258`. |
| Sin pesos objetivo/rebalanceo | Verificado | `minNamesTarget` es preferencia de ranking (`auto_v2_entry.py:1221-1239`); ADR-054 excluye target-% y rebalanceo activo (`:173-175,186,196`). |
| Cupos y FIFO | Verificado | `portfolio_buy_period_budget.py:88-110,155-188,191-211`: cupos sobre fills BUY + reservas vivas; una venta no reduce el gasto; consumo FIFO en `auto_v2_entry.py:2080-2181`. |
| Ventas / G1 | Verificado con matiz | El worker no llama a `opening_decision` para vender; `sell_notional_min` no filtra ventas productivas. La allowlist de protección de `opening_permission.py:49-77` se aplica solo cuando se llama a `opening_decision` con política (`:309-319`): es deuda latente, no protección cableada. |
| Universo PIT | Parcial | `universe_point_in_time.py` es contrato/helpers. Existe `universe_point_in_time_catalog.py`, pero deriva disponibilidad de `ohlcv_bars`; `active_from/active_until` son aproximaciones y `sector_at` usa el sector actual. No hay aún universo/sector histórico plenamente fiable. |
| Sim Walk y límites | Verificado | Decide en cierre D y ejecuta en apertura D+1 con `REFERENCE_COSTS`, libro virtual y barras PIT. Defaults: 12 meses y `max_trading_days=260` (`dia_d_sim_walk.py:114-115`); topes 64 símbolos y 800 barras/símbolo (`dia_d_sim_runs.py:128-129`). |
| UI Sim Walk | Verificado y ampliado | El artefacto diario contiene `fills`, `approvedBuys`, `approvedSells`, `exitReasonCodes`, `positions`, `cash`, `equity`, `regime`, `vetoReasonCodes`, `marks`, `queuedFills`, `decisions` y cupos opcionales (`dia_d_sim_walk.py:1406-1424`). `sim-walk-model.ts:27-38,171-194` **no parsea** `exitReasonCodes` (ni `marks`, `queuedFills`, cupos); el panel no muestra `approvedSells`, `fills` ni motivos de salida (`sim-walk-panel.tsx:770-810`). Además `sim-walk-compare.tsx:15-21` usa `totalReturn`/`maxDrawdown` frente a `netReturnPct`/`maxDrawdownPct` del backend. |
| Feedback | Verificado con matiz | Existen señales `self_eval_*`, `vigilance_degraded`, `dia_d_refuted/confirmed`, freeze/unfreeze, reweight (0,25–1,5, paso 0,15, mínimo 3 evidencias DÍA-D) y `pending_relab`. `OOS_SUPPORTED -> dia_d_confirmed` es real y provoca `reweight_up`; el comentario de nombre histórico existe (`portfolio_auto_feedback.py:1353-1378`). La rotación de mandatos usa `InMemoryMandateMutator` en los callers de producción: se audita, pero no muta mandatos durables. |
| Verificación de estrategias | Verificado e incompleto en el informe | `strategy_verification.py`: mínimo 12 muestras, épocas independientes, rechazo por muestra insuficiente, comparación con alternativas, versión y PIT. Veredictos: `continue`, `watch`, `relab`, `promote_requires_human`, `insufficient_sample` y `inconclusive_version_change` (`:78-83`); `activationAllowed` siempre falso (`:556-573`). No existe veredicto de cartera propio. |
| Walker DÍA-D | Verificado | Read-only y observacional: planificado vs mercado vs libro histórico/contrafactual; no ejecuta el motor AUTO y declara huecos (`dia_d_walk.py`). No sustituye al Sim Walk. |
| Modo B | Verificado | Pool top-K de `research_trials` fijado en T0; reselección semanal PIT con `trial_score_cpcv_v1` (CPCV ligero 4 grupos, fallback holdout/IS). No es LAB optimize completo (sin grid search/PBO CSCV). |
| Tag/CI/documentación | Verificado | Tag sin firma; `Release tag CI` verde (run `49486798075`); no hay objeto GitHub Release; `PROJECT_PREMISES §7.5` existe pero no menciona Modo B explícitamente; no existe §7.6. |

## 3. Invariantes de diseño

1. **Dinero virtual.** Ledger virtual / PAPER; ninguna orden real ni cambio de
   `broker_venue`.
2. **Decisión ≠ ejecución ≠ verificación.** Se registran por separado y no se
   derivan conclusiones de una capa a partir de otra.
3. **AUTO / PAPER / DÍA-D / OOS / XTB separados.** Un replay favorable no es
   confirmación PAPER; PAPER no se declara por un backtest.
4. **Fail-closed.** Sin política, dato PIT, stop, correlación requerida o
   riesgo medible, no se abre ni se aumenta. Un dato ausente se declara, no se
   rellena con cero.
5. **Sin autoactivación.** Workers OFF por defecto; promoción de estrategia o
   cartera requiere evidencia y gate humano/gobernado; `activationAllowed`
   permanece falso.
6. **Trazabilidad.** Toda decisión, veto, descarte y cambio de política debe
   poder reconstruirse con la versión de código, política, datos y costes.

## 4. Modelo de capital y contabilidad

### 4.1 Magnitudes separadas

| Concepto | Definición | Base de cálculo |
| --- | --- | --- |
| `C_ref` — capital de referencia | Capital virtual inicial de la cuenta/política. Inmutable durante una política armada y durante un run DÍA-D; cambiarlo exige nueva versión o run. | Unidad de cuenta de la política. |
| `D_t` — capital desplegable | Base de exposición bruta y de pesos máximos por valor/sector. Empieza en `C_ref` y solo puede crecer con beneficios realizados netos desbloqueados. | `min(equity_t, C_ref + unlockedProfit_t)`. |
| `cash_t` — caja | Líquido virtual disponible. | Libro virtual. |
| `gross_t` — exposición bruta | Suma del valor de mercado de posiciones abiertas. | Valoración a mercado. |
| `grossEffective_t` — exposición efectiva | `gross_t` más el notional de las reservas de compra vivas aún no ejecutadas. Es la base que gobierna los techos de exposición; `gross_t` se sigue reportando a mercado. | `gross_t + reservasCompraVivasNoEjecutadas`. |
| `risk_t` — riesgo comprometido | Suma de pérdidas máximas previstas hasta stop de las posiciones abiertas. No incluye el plan propuesto ni reservas; el riesgo proyectado del plan se reporta aparte como `riskAfter`. | `cantidad × distancia al stop`. |
| `riskReserved_t` — riesgo reservado | Riesgo hasta stop de las reservas de compra vivas aún no ejecutadas. | `cantidad reservada × distancia al stop`. |
| `equity_t` — equity | `cash_t + gross_t`. Se reporta aparte; no sustituye a `C_ref`. | Valoración a mercado. |
| `R_t` — beneficio realizado neto | P&L realizado acumulado desde T0 menos costes de ejecución; no incluye plusvalías latentes. | Ledger de operaciones cerradas. |

### 4.2 Riesgo fijo sobre `C_ref`

```text
maxRiskPerTrade = (maxRiskPerTradePct / 100) * C_ref
riskBudget      = (riskBudgetPct / 100) * C_ref
```

Los beneficios, realizados o latentes, **no** incrementan el riesgo por
operación ni el presupuesto global de riesgo. Solo pueden modificar `D_t` bajo
la regla híbrida.

### 4.3 Reinversión híbrida con umbral de activación (opt-in)

- `profitReinvestEnabled=false` por defecto: `D_t = C_ref`. Mantener este
  valor conserva la premisa histórica de capital fijo y no reinversión; la
  reinversión es una evolución opt-in sujeta a aprobación expresa.
- Si está activo, el umbral es de **activación del desbloqueo del beneficio
  realizado acumulado**:
  - al alcanzar `R_t >= 25 % de C_ref` se desbloquea **todo `R_t` acumulado**,
    no solo el exceso sobre el umbral. Con `C_ref = 100.000 €` y
    `R_t = 26.000 €`, `unlockedProfit_t = 26.000 €` y `D_t = 126.000 €` si el
    equity lo permite (no `101.000 €`);
  - histéresis: el estado activo se conserva mientras `R_t >= 20 % de C_ref`
    (umbral menos 5 pp); solo mantiene un desbloqueo ya activado y nunca lo
    activa;
  - por debajo del umbral de activación, `unlockedProfit_t = 0`;
  - incremento máximo de `D_t`: `50 % de C_ref`;
  - evaluación determinista al cierre diario;
  - `unlockedProfit_t = reinvestActive_t ? min(max(R_t, 0), 0.50 * C_ref) : 0`;
  - `D_t = min(equity_t, C_ref + unlockedProfit_t)`.

Los parámetros 25 % / 5 pp / 50 % quedan aprobados por el propietario el
2026-12-15 (§14). La aprobación es documental: no abre Fase 1, no activa
workers y no autoriza dinero real.

Si la reinversión se desactiva por perder el umbral:

- se **congela nueva exposición** (no se abren compras ni aumentos que dejen
  `gross` por encima de `D_t`);
- **no se fuerza ninguna venta** solo por perder el umbral;
- protección y rebalanceo siguen sus propias reglas;
- el exceso de gross existente se considera posición heredada hasta que salga
  por su ciclo normal o se reduzca por rebalanceo.

### 4.4 Límites efectivos del día

```text
grossCap_t          = min(D_t, portfolioGrossMax si está definido)
singleNameCap_i     = (maxSingleNamePct / 100) * D_t
sectorCap_s         = (maxSectorExposurePct / 100) * D_t
cashAvailableBuy    = max(0, cash_t - cashReserveMin - reservasCompraVivas)
grossEffective_t    = gross_t + reservasCompraVivasNoEjecutadas
grossHeadroom       = max(0, grossCap_t - grossEffective_t)
riskAvailableBuy    = max(0, riskBudget - risk_t - riskReserved_t)
riskCapacity_i      = min(maxRiskPerTrade, riskAvailableBuy) / (stopDistancePct_i / 100)
```

`cash_t` es caja ya liquidada en el libro virtual. Las ventas previstas para la
apertura de D+1 **no se suman** a `cashAvailableBuy`: se muestran como
proyección separada y solo pasan a ser gastables cuando el fill de venta está
confirmado y el efectivo está disponible. Una compra que dependa de caja aún no
liquidada se veta con reason code `cash_pending_sale_unavailable`.

`grossEffective_t` (posiciones abiertas más reservas de compra vivas aún no
ejecutadas) es la exposición que gobierna `grossHeadroom` y los límites por
valor, sector y grupo correlacionado; así dos ciclos de decisión solapados no
pueden superar los techos tras ambos fills aunque la caja quede cubierta.
`riskAvailableBuy` descuenta el riesgo de posiciones abiertas y el riesgo
reservado de compras vivas; el plan propuesto no se incluye dos veces en
`risk_t`.

Toda cantidad candidata es el mínimo de las restricciones aplicables. Si el
mínimo queda por debajo de `buyNotionalMin`, la operación se veta; nunca se
sube artificialmente para alcanzar el mínimo.

## 5. Política de cartera v2 — contrato conceptual

Los nombres definitivos de API/DB y la migración se fijarán en Fase 1. El
contrato funcional que debe existir es:

| Grupo | Campo conceptual | Default aprobado (2026-12-15) | Regla |
| --- | --- | --- | --- |
| Capital | `referenceCapital` | Configurable; `100.000 €` por defecto (aprobado) | Bloqueado al armar política/run; base de riesgo. |
| Reinversión | `profitReinvestEnabled` | `false` (opt-in, decidido por defecto) | Si false, `D_t=C_ref`. |
| Reinversión | `profitReinvestThresholdPct` | `25` (aprobado) | Umbral de activación del desbloqueo de todo `R_t` acumulado sobre `C_ref`. |
| Reinversión | `profitReinvestHysteresisPct` | `5` (aprobado) | Conserva el estado activo en `25-5=20 %`; no activa por sí solo. |
| Reinversión | `profitReinvestMaxIncrementPct` | `50` (aprobado) | Tope del incremento de `D_t` sobre `C_ref`. |
| Riesgo | `maxRiskPerTradePct` | `1.0` (existente) | Sobre `C_ref`. |
| Riesgo | `riskBudgetPct` | `6.0` (existente) | Sobre `C_ref`. |
| Cartera | `targetPositions` | `6` (aprobado) | Número deseado de valores; **objetivo, nunca obligación**. |
| Cartera | `maxOpenPositions` | `10` (existente) | Techo duro. |
| Cartera | `targetWeightPct` | `min(maxSingleNamePct, 100/targetPositions)` | Peso objetivo base por posición. |
| Cartera | `maxSingleNamePct` | `20.0` (existente) | Techo duro por valor; base `D_t`. |
| Cartera | `maxSectorExposurePct` | `40.0` (existente) | Techo duro por sector; base `D_t`. |
| Cartera | `minNamesTarget` | `3` (existente) | Preferencia de ranking legada; no obliga a comprar. |
| Cartera | `portfolioGrossMax` | `None` (existente) | Techo absoluto adicional; nunca supera `D_t`. |
| Cartera | `cashReserveMin` | `0` (existente) | Reserva mínima de caja. |
| Correlación | `maxPairwiseCorrelation` | `0.80` (aprobado) | Correlación positiva par a par; si no hay datos suficientes, veto `correlation_unmeasured`. |
| Correlación | `correlationLookbackDays` | `60` (aprobado) | Ventana de sesiones terminadas en D. |
| Correlación | `correlationMinObservations` | `40` (aprobado) | Retornos coincidentes válidos mínimos; sin rellenar huecos. |
| Correlación | `maxCorrelationClusterExposurePct` | `40` (aprobado) | Techo de exposición por grupo correlacionado (`>= 0.60`), sobre `D_t`. |
| Compra | `buyNotionalMin` / `buyNotionalMax` | `100` / `5000` (existentes) | Rango duro por orden; mínimo no se alcanza subiendo. |
| Compra | `buyNotionalDayMax` / `buyNotionalWeekMax` | `None` (existentes) | Cupos sobre compras brutas + reservas; ventas no liberan cupo. |
| Venta | `sellNotionalMin` | `50` (existente) | Solo venta discrecional; no aplica a protección. |
| Venta | `sellNotionalMax` | Nuevo | Solo venta discrecional; por orden/decisión. |
| Rebalanceo | `rebalanceBandPct` | `5` pp (aprobado) | Histéresis de desviación de peso objetivo. |
| Rebalanceo | `minRebalanceNotional` | Igual a `sellNotionalMin` (aprobado) | Mínimo de una reducción discrecional. |
| Rotación | `rotationMinEdgeBps` | `20` bps (aprobado) | Mejora esperada neta mínima frente al coste. |
| Rotación | `maxRotationsPerDay` | `2` (aprobado) | Límite de rotaciones por jornada. |
| Feedback | `feedbackMode` | `governed` (existente) | `off` / `advisory` / `governed`; no muta reglas en evaluación. |

La UI debe exponer todas las claves que el servidor modela y consume,
especialmente `portfolioGrossMax`, `maxSingleNamePct` y `requireLabValidated`,
con la base de cálculo visible (`C_ref` o `D_t`). La falta actual de controles
en `portfolio-auto-policy-panel.tsx` es un defecto de producto a cerrar en
Fase 1.

### 5.1 Contrato técnico de correlación y concentración

Contrato aprobado el 2026-12-15 (§14); conserva el límite sectorial y añade
control de concentración por grupos correlacionados:

- **Estadístico:** correlación de Pearson sobre retornos diarios logarítmicos
  calculados con series de retorno total PIT (precio más dividendos según el
  manifiesto corporativo).
- **Signo:** solo se consideran correlaciones positivas; una correlación
  negativa no veta ni se trata como diversificación cuantificada.
- **Ventana y mínimo:** 60 sesiones terminadas en D y al menos 40 retornos
  coincidentes válidos. Los huecos no se rellenan ni se imputan; si no se
  alcanza el mínimo o falta un dato exigido, veto `correlation_unmeasured`
  (fail-closed).
- **Comparaciones:** la candidata se contrasta con cada posición abierta y con
  las candidatas ya aceptadas; se rechaza si algún par positivo supera
  `maxPairwiseCorrelation=0.80`.
- **Concentración por grupos:** se forman componentes conexas con pares de
  correlación `>= 0.60`; la exposición agregada de cada grupo no puede superar
  `maxCorrelationClusterExposurePct=40 %` de `D_t`. La agrupación por
  componentes conexas es **transitiva**: si A-B y B-C alcanzan `>= 0.60`, A y C
  pertenecen al mismo grupo aunque su correlación directa no llegue a `0.60`.
  El tope agregado del 40 % se aplica al grupo completo, incluidas las
  candidatas conectadas indirectamente. Superado el tope, se aplica la regla
  determinista de recorte/eliminación de §7.2.7: se reduce primero la
  candidata peor situada (mayor clave canónica) al importe exacto permitido
  por el tope y, si el notional resultante queda por debajo de
  `buyNotionalMin`, se elimina y se recalcula. El veto par a par por `> 0.80`
  sigue siendo un control separado: un límite máximo entre pares no sustituye
  este control agregado.

### 5.2 Contratos de datos conceptuales

Estos contratos fijan la información mínima que debe viajar entre evaluación,
planificación, ejecución y journal; los tipos definitivos se acordarán en
Fase 1.

| Contrato | Campos mínimos | Uso |
| --- | --- | --- |
| `PortfolioPolicyV2` | `version`, `referenceCapital`, parámetros de reinversión, riesgo, distribución, correlación, compras, ventas, rebalanceo y feedback | Política congelada por versión; su hash entra en el run DÍA-D. |
| `PortfolioSnapshot` | `asOf`, `C_ref`, `D_t`, `R_t`, `cash`, `gross`, `equity`, `riskCommitted`, posiciones, exposición por sector, reservas, cupos y `feedbackState` | Fotografía de entrada de cada día; inmutable para la decisión. |
| `Opportunity` | `instrumentId`, `strategyKey`/`strategyVersion`, `signal`, `score`/prioridad, `normalizationId`/`normalizationVersion`/`normalizationSpecHash` (contrato pre-registrado que produjo la prioridad, o ausente), `priceRef`, `stop`, `target`, `sectorPit`, `correlationRef`, `estimatedCost`, `expiresAt`/vigencia y `reasonCodes` | Candidata evaluada, con datos PIT y motivo de elegibilidad/descarte. |
| `PortfolioPlan` | `targetPortfolio`, `buyOrders`, `sellOrders`, `vetoes`, `cashAfter`, `riskAfter`, `allocationTrace`, `orderMode` (`normalized`/`priority_not_normalized`), `policyVersion`, `inputHash` | Salida determinista del asignador y del rebalanceo; base de reservas y journal. |
| `RebalanceDecision` | `positionId`, acción (`keep`/`add`/`reduce`/`rotate`/`do_nothing`), `currentWeight`, `targetWeight`, `notional`, `estimatedCost`, `expectedEdgeBps`, `hurdleBps`, `category`, `reasonCodes` | Explica cada ajuste de cartera y por qué se ejecuta o se descarta. |
| `SellIntent` | `positionId`, `category` (`mandatory_protection`/`discretionary_rebalance`), `reasonCode`, `signalKind`, `quantity`, `priceRef`, `exemptFromEconomicLimits` | Entrada única al gate común de ventas; la categoría desconocida no se exime y la exención de protección exige coincidencia de categoría y motivo allowlisted (si discrepan, se trata como discrecional y se registra conflicto). |
| `PortfolioVerdict` | `verdict` (`robusta`/`en_observacion`/`no_validada`/`refutada`/`pendiente_paper`), muestras, épocas, evidencia independiente, diagnóstico de dependencia multi-retardo (`rho_neto[1..K]`, `rho_exceso[1..K]`, `vif_neto`, `vif_exceso`, `lag_max`, `n`, `n_eff`), parámetros del bootstrap por bloques de época (`blockSize`, `resamples`, `seed`, `lagMax`, `intervalLow`, `intervalHigh`, `percentileMethod`, `epochGridSize`) y conteo de épocas válidas y `sin_muestra`, motivos y `activationAllowed=false` | Veredicto de cartera separado del veredicto por estrategia; no autoriza promoción ni dinero real. |

## 6. Flujo diario de decisión

```mermaid
flowchart TD
    A["Datos PIT <= D y universo elegible"] --> B["Snapshot de cartera: caja, posiciones, D_t, riesgo y cupos"]
    B --> C["Evaluar oportunidades y descartes con motivo"]
    C --> D["Construir cartera objetivo y asignar presupuesto conjunto"]
    D --> E["Aplicar límites por valor, sector, correlacion, caja y riesgo"]
    E --> F["Clasificar ventas: proteccion obligatoria o discrecional"]
    F --> G["Plan de ordenes explicable y reservas previas"]
    G --> H["Ejecucion virtual en apertura D+1"]
    H --> I["Journal diario: decision, ejecucion, libro y comparacion"]
    I --> J["Actualizar R_t, D_t y feedback gobernado"]
```

Reglas del flujo:

1. La decisión se toma con datos disponibles hasta el cierre de D.
2. Las reservas se persisten antes de emitir órdenes.
3. La ejecución es simulada (`SimOnlyScope`); en DÍA-D, apertura de D+1 con
   costes de referencia declarados.
4. El journal guarda entradas, salidas, vetos, descartes, capital, riesgo,
   pesos resultantes y motivo de cada decisión.
5. La jornada termina reconciliando posiciones, reservas y caja; una
   incoherencia bloquea nuevas operaciones y se registra.

## 7. Asignador conjunto de oportunidades

### 7.1 Entrada y salida

**Entrada:** snapshot de cartera, `C_ref`, `D_t`, `R_t`, caja, posiciones,
exposición sectorial, matriz de correlación PIT (si la política la exige),
oportunidades elegibles con estrategia/versión/indicadores/stop/objetivo, cupos
y reservas.

**Salida:** `PortfolioPlan` con:

- `targetPortfolio`: posiciones objetivo y pesos;
- `buyOrders`: compras aprobadas con cantidad, notional, coste, riesgo y peso
  resultante;
- `sellOrders`: salidas obligatorias y ventas discrecionales clasificadas;
- `vetoes`: candidatos descartados con reason code;
- `cashAfter`: caja proyectada;
- `riskAfter`: riesgo comprometido proyectado;
- `allocationTrace`: por qué se asignó o descartó cada candidato;
- `policyVersion`, `inputHash` y versión de datos.

### 7.2 Algoritmo determinista (`Asignador v1`)

Contrato versionado; cualquier cambio de regla o de orden cambia la versión.
La salida debe ser idéntica para el mismo snapshot y política congelada,
independientemente del orden en que lleguen las oportunidades.

1. **Snapshots y métricas.** Calcular `equity_t`, `gross_t`, `grossEffective_t`
   (posiciones abiertas más reservas de compra vivas no ejecutadas),
   `risk_t`, `riskReserved_t`, `riskAvailableBuy`, `R_t`, `D_t`, capacidad de
   caja liquidada, exposición y cupos. Las ventas previstas para la apertura
   de D+1 no forman parte de la caja gastable.
2. **Elegibilidad.** Para cada oportunidad: datos PIT completos, señal
   aprobada, stop y objetivo válidos, estrategia/versión identificable, no
   congelada por feedback y coste estimado disponible. Una candidata con stop
   ausente o distancia no positiva se veta; no se estima un stop para poder
   comprar. Todo descarte se registra con su motivo.
3. **Consolidación, orden canónico y normalización de prioridad.** La regla se
   evalúa una sola vez sobre **todo el conjunto elegible** y es global y
   excluyente; no existen órdenes parciales ni mezclas de prioridad y
   no-prioridad:

   **Contrato de normalización comparable.** Una prioridad numérica es
   comparable entre candidatas solo si todas comparten el **mismo contrato
   pre-registrado y congelado** en la política y en el `inputHash` del run:
   `normalizationId`, `normalizationVersion` y `normalizationSpecHash`
   calculado sobre la especificación completa (método PIT de normalización,
   población y ventana de referencia, escala fija y dirección
   `higher_is_better`). La coincidencia de rango numérico (`0..1`, `0..100`) o
   de nombre no basta: dos especificaciones distintas, aunque usen el mismo
   rango, tienen `specHash` distinto y no son comparables.

   - **Modo normalizado (`orderMode=normalized`):** solo si **todas** las
     candidatas elegibles tienen el mismo `normalizationId`/`specHash`
     registrado. La clave canónica única es
     `(-prioridad, strategyKey ascendente, strategyVersion ascendente,
     instrumentId ascendente, signalId ascendente)`; mayor prioridad va primero
     (`-prioridad`), el resto desempata en orden ascendente.
   - **Modo no normalizado (`orderMode=priority_not_normalized`):** si al menos
     una candidata elegible carece de contrato de normalización común, la
     prioridad numérica queda **excluida de todo el orden**, también dentro de
     una misma `strategyKey`/`strategyVersion`, y la clave canónica única es
     `(strategyKey ascendente, strategyVersion ascendente, instrumentId
     ascendente, signalId ascendente)`. Se registra `priority_not_normalized`
     en el plan y en `allocationTrace`. No se admite comparar prioridades dentro
     de una misma estrategia mientras el conjunto esté en este modo.

   Los scores de estrategias distintas **nunca se comparan como score bruto ni
   se convierten en euros**. En modo normalizado la prioridad normalizada solo
   ordena y desempata; en modo no normalizado no participa en ninguna decisión
   de orden, corte o selección.

   **Dirección y desempates:** la clave se ordena de menor a mayor (menor clave
   = mejor situada). Si hay varias señales para el mismo instrumento, se
   conserva una sola candidata y se registran las duplicadas como descartadas:
   gana la de **menor clave canónica** (con normalización común, mayor prioridad
   y, en empate, la clave estable ascendente; sin normalización común, la menor
   clave estable y nunca el score bruto). En las eliminaciones o recortes por
   restricciones de cartera (§7.2.7) cae primero la candidata de **mayor clave**
   (peor situada). Los empates se resuelven siempre por la clave canónica;
   nunca por orden de llegada, identificador aleatorio ni `now()`.
4. **Peso económico y normalización de scores.** El notional objetivo de cada
   candidata es `targetWeightPct * D_t` (con el tope
   `min(maxSingleNamePct, 100 / targetPositions)`), no un score bruto. Los
   scores de estrategias distintas **no se comparan ni se convierten en euros**.
   La prioridad solo sirve para ordenar desempates y eliminaciones en modo
   normalizado; en modo no normalizado se aplica la clave canónica sin
   prioridad y se registra `priority_not_normalized`. `allocationTrace` registra
   el `orderMode`, el `normalizationId`/`specHash` comunes aplicados o
   `priority_not_normalized` cuando faltan.
5. **Capacidad por candidata.** Calcular el mayor notional permitido como
   mínimo de:

   ```text
   min(
     targetWeightPct * D_t,
     maxSingleNamePct * D_t - exposicion_efectiva_valor,
     maxSectorExposurePct * D_t - exposicion_efectiva_sector,
     buyNotionalMax,
     riskCapacity_i,
     cashAvailableBuy,
     grossHeadroom,
     cupoDiarioRestante,
     cupoSemanalRestante,
     capacidad_por_correlacion_y_grupo
   )
   ```

   La correlación se evalúa con el contrato de §5.1. `cashAvailableBuy` solo
   incluye caja liquidada menos reserva y reservas vivas; si una compra
   dependería de ventas pendientes de D+1, se veta con
   `cash_pending_sale_unavailable` y se documenta como proyección separada.
   `exposicion_efectiva_valor` y `exposicion_efectiva_sector` incluyen
   posiciones abiertas y reservas de compra vivas aún no ejecutadas.
   `riskAvailableBuy` ya descuenta `risk_t` y `riskReserved_t`;
   `riskCapacity_i = min(maxRiskPerTrade, riskAvailableBuy) /
   (stopDistancePct_i / 100)`, con `stopDistancePct_i` en puntos porcentuales
   (un stop al 5 % equivale a dividir por `0,05`).

   **Presupuesto de compra disponible:**
   `presupuestoCompra = min(cashAvailableBuy, grossHeadroom,
   cupoDiarioRestante, cupoSemanalRestante)`. Las capacidades individuales
   (peso, sector, grupo correlacionado, riesgo y `buyNotionalMax`) actúan como
   topes adicionales sobre el reparto.

   **Capacidad por correlación y grupo:** para la candidata se forma el
   componente conexo resultante de añadirla a las posiciones abiertas y a las
   candidatas ya aceptadas con pares de correlación `>= 0.60` (agrupación
   transitiva de §5.1). Si conecta varios componentes, se fusionan todos. Sea
   `exposicion_efectiva_grupo` la suma de la exposición efectiva de todos los
   miembros del componente fusionado; entonces
   `capacidad_por_correlacion_y_grupo =
   maxCorrelationClusterExposurePct / 100 * D_t - exposicion_efectiva_grupo`.
   Si resulta `<= 0`, la candidata no tiene capacidad. Un par positivo
   `> maxPairwiseCorrelation` veta la candidata de forma directa con
   `correlation_unmeasured`/`correlation_pair_exceeded` según el contrato de
   §5.1.
6. **Reparto conjunto (water-filling determinista).** Si la suma de notionales
   deseados (cada uno topado por su capacidad) cabe en `presupuestoCompra`, se
   asignan los deseados. Si no cabe, se reparte el presupuesto restante de
   forma proporcional a los pesos objetivo entre las candidatas activas que aún
   no han alcanzado su tope individual; las que lo alcanzan quedan fijadas en
   su tope y su exceso se redistribuye entre las restantes de forma iterativa.
   La aritmética es exacta en céntimos: redondeo determinista hacia abajo y
   residuo asignado céntimo a céntimo por orden canónico. Las candidatas cuyo
   notional resultante sea inferior a `buyNotionalMin` se eliminan (no se
   reescalan al alza) y su presupuesto se redistribuye entre las restantes de
   forma iterativa hasta que el reparto sea estable. Si no quedan candidatas
   válidas, el plan de compras es vacío y se mantiene caja.

   **Consumo de riesgo:** `riskAvailableBuy` es un recurso compartido que se
   consume secuencialmente en orden canónico. Al fijar la cantidad de la
   candidata `i`, `riskCapacity_i` usa el riesgo disponible en ese turno y
   después se actualiza `riskAvailableBuy = riskAvailableBuy - cantidad_i *
   distancia_stop_i` (fracción). Al final se reporta `riskAfter = risk_t +
   riskReserved_t + suma del riesgo de las compras del plan`. Como la clave
   canónica es única, el resultado no depende del orden de entrada.
7. **Restricciones de cartera y regla determinista de recorte.** Tras cada
   reparto, eliminación o recorte se recalcula exposición efectiva por valor,
   sector, grupo correlacionado, exposición bruta, riesgo total y reserva de
   caja. Si el conjunto incumple un límite, se selecciona la candidata peor
   situada (la de **mayor** valoración de la clave canónica vigente:
   `-prioridad` en modo normalizado o clave estable en modo no normalizado)
   entre las asignadas que contribuyen al límite incumplido. Se calcula el
   importe exacto que deja el límite en su tope y se reduce el notional de esa
   candidata a ese importe; si el resultado es inferior a `buyNotionalMin`, se
   elimina y se regresa al paso 6 para redistribuir. El proceso se repite hasta
   estabilidad. `allocationTrace` registra cada reducción o eliminación con
   límite, notional previo, notional posterior y clave canónica para reproducir
   el plan paso a paso.
8. **Resultado válido aunque haya caja.** Si ninguna candidata supera los
   filtros, el plan de compras es vacío y se conserva caja. No se completa el
   número de posiciones por obligación ni por alcanzar `targetPositions`.
9. **Ventas primero.** Las salidas obligatorias se calculan antes de las
   compras y tienen prioridad; los importes liberados pueden reducir la venta
   discrecional necesaria, pero no financian compras de la misma apertura ni
   justifican relajar límites de riesgo.

**Pruebas de aceptación mínimas:** misma cartera con las mismas oportunidades
en distinto orden produce un plan idéntico; empates resueltos de forma
estable; candidata bajo `buyNotionalMin` eliminada sin subirla; redistribución
iterativa estable; conflictos de sector, correlación/grupo y cupos resueltos
por la clave canónica; compras bloqueadas cuando la única liquidez proviene de
ventas de D+1 aún no confirmadas; **escalas incompatibles**: una estrategia con
puntuaciones `0..1` y otra con `0..100` sin normalización PIT común deben
producir el mismo plan bajo permutaciones de entrada y no pueden cambiar su
orden ni la selección de duplicados al variar los valores numéricos; **mismo
rango, distinto contrato**: dos candidatas con igual escala `0..1` pero
`normalizationSpecHash` distinto no habilitan la prioridad y operan en modo
`priority_not_normalized`; **una candidata sin normalización deshabilita la
prioridad global**: si una sola candidata carece de contrato común, todo el
conjunto, incluida una misma estrategia, ordena sin prioridad; y **contrato
común**: con el mismo `normalizationId`/`specHash` pre-registrado se verifica
prioridad descendente (`-prioridad`), desempate ascendente por
`strategyKey`/`strategyVersion`/`instrumentId`/`signalId` y que los duplicados
del mismo instrumento eligen la de menor clave canónica.

### 7.3 Ejemplos numéricos de aceptación

**Ejemplo 1 — Una sola oportunidad buena y tres huecos libres.**

- `C_ref = 100.000 €`; `D_t = 100.000 €`; `targetPositions = 4`;
  `targetWeightPct = 20 %` (topado por `maxSingleNamePct = 20 %`);
  `buyNotionalMax = 20.000 €`; `maxRiskPerTrade = 1.000 €`; stop de la
  candidata = 5 %.
- Capacidad por riesgo: `stopDistancePct = 5 %` ⇒ `stopDistancePct / 100 =
  0,05`; `riskCapacity_i = 1.000 / 0,05 = 20.000 €`.
- Solo una candidata pasa los filtros: compra `20.000 €`, caja restante
  `80.000 €`, 3 posiciones vacías.
- Resultado esperado: **no comprar** los tres huecos restantes; el journal
  registra que no hay más oportunidad elegible.

**Ejemplo 2 — Candidata por debajo del mínimo.**

- Otra candidata tendría un notional calculado de `80 €` por límite de
  disponibilidad; `buyNotionalMin = 100 €`.
- Resultado esperado: veto `buy_below_min_notional`; **no** se sube a `100 €`
  ni se compra con un tamaño distinto al permitido.

**Ejemplo 3 — Stop de protección por debajo del mínimo de venta.**

- Posición residual con valor `40 €`; `sellNotionalMin = 50 €`.
- Stop loss disparado (`mandatory_protection`): salida **completa** de `40 €`,
  exenta de mínimo/máximo; no se bloquea por el importe.
- Una reducción discrecional de `40 €` por rebalanceo sí se veta por
  `sell_below_min_notional`.

**Ejemplo 4 — Rotación que no compensa costes.**

- Posición A con prioridad baja; candidata B con mejora esperada bruta de
  `30 bps`; coste de ida y vuelta estimado `25 bps`; umbral
  `rotationMinEdgeBps = 20 bps`.
- Hurdle total = `25 + 20 = 45 bps`; `30 < 45` ⇒ **no rotar**; se registra
  `rotation_not_worth_cost` y se mantiene A.
- Si la mejora neta futura supera `45 bps` y caben las restricciones de
  liquidez, cupo y riesgo, se propone rotar dentro de `maxRotationsPerDay`.

**Ejemplo 5 — Umbral de beneficios realizado.**

- `C_ref = 100.000 €`; riesgo por operación = `1 % = 1.000 €` (no cambia).
- `R_t = 20.000 €`: por debajo de `25.000 €` ⇒ `reinvestActive=false`,
  `unlockedProfit = 0` ⇒ `D_t = 100.000 €`, aunque `equity = 120.000 €`.
- `R_t = 26.000 €`: activación del desbloqueo del beneficio realizado
  acumulado; se desbloquea **todo** `R_t`, no solo el exceso: `unlockedProfit =
  26.000 €`; `D_t = min(equity, 126.000 €) = 126.000 €` si el equity lo permite.
- `R_t = 80.000 €`: tope `50 %` ⇒ `unlockedProfit = 50.000 €`;
  `D_t <= 150.000 €`.
- `R_t = 18.000 €`: desactivación por histéresis (`< 20.000 €`);
  `D_t = 100.000 €`; si `gross = 120.000 €`, **no se vende** por este motivo,
  pero se congela nueva exposición hasta que `gross <= D_t` o se recupere el
  umbral.
- Caso de caja pendiente: si en la apertura de D+1 hay una venta prevista por
  `15.000 €` y la caja liquidada disponible es `0 €`, esa venta no autoriza
  ninguna compra en la misma apertura; la compra se veta hasta que el fill de
  venta esté confirmado y el efectivo disponible.

## 8. Ventas: clasificación y gate común

### 8.1 Categorías

| Categoría | Supuestos | Reglas |
| --- | --- | --- |
| **A. Protección / salida obligatoria** | Stop loss, stop estructural, trailing, invalidación de tesis, cierre forzado, cierre de ciclo, kill/lifecycle exit | Precedencia absoluta; salida completa del remanente; exenta de `sellNotionalMin`, `sellNotionalMax`, banda de rebalanceo y umbral de rotación; reduce-only; si una barrera impide ejecutarla se registra incidente `mandatory_exit_blocked`, no se convierte en HOLD. |
| **B. Discrecional / rebalanceo** | Reducción de sobreponderación, rotación, ajuste sectorial, ajuste a peso objetivo, recogida parcial de beneficios | Sujeta a rango `[sellNotionalMin, sellNotionalMax]`, banda de desviación, `minRebalanceNotional`, mejora frente a costes y límite de rotación. Si el importe supera el máximo, se reduce hasta el máximo y se registra reducción parcial planificada. |

### 8.2 Gate común de política (cierre de G1)

Toda venta debe entrar por un único gate de política que:

1. reciba `sellIntent` con `category`, `reasonCode`, `signalKind`,
   `positionId`, cantidad y precio de referencia;
2. clasifique de forma fail-closed: un motivo desconocido se trata como
   discrecional (no se exime por defecto); la exención de protección exige
   simultáneamente `category=mandatory_protection` y un motivo de protección
   de una allowlist explícita. Si `category` y motivo discrepan (por ejemplo
   `mandatory_protection` con motivo desconocido, o
   `discretionary_rebalance` con motivo de protección), se trata como
   discrecional y se registra el reason code `sell_category_reason_conflict`;
3. aplique a la categoría B los límites económicos y de rebalanceo;
4. deje pasar la categoría A sin mínimos/máximos, registrando la exención;
5. devuelva `ALLOW` o `DENY` con reason codes y quede en el journal.

El camino del worker AUTO de ventas debe invocar este gate en Fase 1. Hasta
entonces, la allowlist existente en `opening_permission.py` sigue siendo deuda
latente y no se afirma que ya proteja ventas productivas.

## 9. Rebalanceo y rotación

1. **Objetivo:** acercar la cartera a los pesos objetivo sin convertir cada
   oscilación en una orden.
2. **Banda de histéresis:** una posición solo se reduce discrecionalmente si su
   peso supera el objetivo más `rebalanceBandPct`, o si supera un límite duro
   que no puede corregirse con nuevas compras.
3. **Mínimo económico:** el importe de la venta discrecional no puede quedar por
   debajo de `sellNotionalMin`/`minRebalanceNotional`; si es así, se pospone y
   se registra.
4. **Coste de rotación:** la mejora esperada de la cartera debe superar el
   coste estimado de ida y vuelta más `rotationMinEdgeBps`. Si no, se mantiene.
5. **Límite de rotación:** se acota el número de rotaciones por jornada para
   evitar rotación excesiva y se deja traza de cada decisión `keep`, `reduce`,
   `rotate` o `do_nothing`.
6. **Caja:** si no hay oportunidad que justifique el riesgo y el coste, la caja
   es un resultado válido; no se fuerza inversión para alcanzar
   `targetPositions`.
7. **Protección primero:** ninguna regla de rebalanceo puede retrasar una
   salida obligatoria.

## 10. Aprendizaje gobernado

Se separan tres circuitos que comparten evidencias pero no se auto-modifican
simultáneamente:

| Circuito | Evidencia que consume | Propuesta que puede generar | Prohibición |
| --- | --- | --- | --- |
| Operativo | Fills, costes, stops, objetivos, P&L, duración, comportamiento de posiciones | Ajustes de ejecución y señales de calidad operativa | No altera umbrales globales ni reglas activas |
| Estratégico | Estrategias, indicadores, combinaciones, parámetros, regímenes, sectores, selección PIT | Candidatas LAB y evaluación OOS/DÍA-D | No promociona sola; no cambia la estrategia en evaluación |
| Cartera | Pesos, correlación, concentración, rotaciones, caja, riesgo global | Propuestas de política, pesos y rebalanceo | No modifica silenciosamente la política activa |

### 10.1 Ciclo gobernado

1. Registrar resultados de la estrategia/política activa.
2. Construir candidata en LAB.
3. Evaluar en DÍA-D con datos point-in-time.
4. Comparar con la activa.
5. Validar con muestras independientes.
6. Proponer promoción/rotación gobernada; `activationAllowed=false` y gate
   humano cuando corresponda.
7. Conservar la versión anterior, el hash y toda la trazabilidad.

### 10.2 Cambios semánticos y de persistencia

- **`OOS_SUPPORTED -> dia_d_confirmed`:** renombrar conceptualmente la señal a
  `dia_d_oos_supported`, manteniendo lectura compatible de eventos antiguos.
  `dia_d_oos_supported` significa evidencia favorable de replay/OOS; nunca
  `PAPER_CONFIRMED`.
- **Rotación durable:** `InMemoryMandateMutator` se sustituirá por persistencia
  durable con auditoría; hasta entonces el diseño reconoce que la rotación
  aplicada no muta mandatos durables.
- **Límites LAB:** el feedback no modifica `LabThresholds` globales.

### 10.3 Veredicto de cartera

Además del veredicto por estrategia, se define un veredicto propio:

| Veredicto | Significado funcional |
| --- | --- |
| `robusta` | Resultados favorables y consistentes con evidencia independiente suficiente. |
| `en_observacion` | Resultados mixtos o deterioro incipiente. |
| `no_validada` | Muestra insuficiente. |
| `refutada` | Evidencia adversa sostenida. |
| `pendiente_paper` | Replay favorable, pero sin confirmación operativa longitudinal. |

### 10.4 Contrato numérico del veredicto de cartera

Los estados de §10.3 son semánticos; los umbrales siguientes quedan
**aprobados** el 2026-12-15 (§14) y no habilitan por sí solos promoción
gobernada ni activación. Deben fijarse antes de medir y evaluarse sobre el run
completo, no por bloques.

| Criterio | Medida | Regla esperada para `robusta` |
| --- | --- | --- |
| Rentabilidad neta y benchmark | Retorno neto total frente a benchmark de retorno total con dividendos, neto de costes | Retorno neto positivo y `excessVsBenchmark` positivo en el horizonte completo, y percentil 5 del IC bootstrap percentil 5–95 `> 0` para el retorno neto por época y para el exceso por época |
| Drawdown máximo | Drawdown porcentual pico-a-valle de la curva diaria de equity neta, con `C_ref` como primer pico | `MDD <= 0,20` (`20 %`) |
| Expectancy y profit factor | Sobre operaciones cerradas netas de costes | Expectancy `> 0` y profit factor `>= 1.25`; sin pérdidas y con al menos una ganadora, `PF = +inf` cumple; con cero operaciones cerradas no cumple; estadístico indefinido fail-closed |
| Número mínimo de operaciones | Operaciones cerradas computables (mínimo de actividad y cobertura, no unidad de inferencia) | `>= 30` |
| Épocas independientes | Épocas cerradas y no solapadas pre-ancladas, con independencia de diseño acreditada y control de dependencia residual multi-retardo (`rho_neto`/`rho_exceso` en lags `1..K`, `VIF`, `n_eff`) | `>= 12` épocas válidas y `n_eff >= 12`, reutilizando la semántica de épocas de `strategy_verification` y el bootstrap por bloques de época especificado en §10.4 |
| Consistencia entre periodos y regímenes | Proporción de épocas cerradas planificadas con resultado no negativo y exceso positivo | Al menos `60 %`; desglose obligatorio por régimen y sector |
| Muestra fuera de muestra | Ventana OOS/DÍA-D pre-registrada, separada de cualquier ajuste o selección | Al menos 12 épocas cerradas válidas, `n_eff >= 12` y percentil 5 del IC bootstrap `> 0` para retorno neto por época y exceso por época; si la ventana OOS falta o no cumple, no es `robusta` ni `pendiente_paper` |
| Confirmación PAPER | Confirmación operativa longitudinal en PAPER forward real, no replay | 12 épocas semanales cerradas y válidas, `n_eff >= 12`, sin incidentes críticos de reconciliación, retorno neto y exceso positivos por época y percentil 5 del IC bootstrap `> 0` en ambos. PAPER no equivale a dinero real |
| Precedencia y degradación | Reglas deterministas de paso de estado | Ver «Precedencia del veredicto»: `no_validada` si falta muestra o independencia; `refutada` prevalece sobre `en_observacion`; `pendiente_paper` si el replay es favorable pero falta confirmación longitudinal PAPER |

**Definiciones operativas (fijadas antes de medir):**

- **Independencia estadística: propiedad de diseño, no recuento.** La no
  superposición temporal de épocas y el hecho de que las posiciones sean
  distintas **no demuestran independencia estadística**. La independencia es
  una propiedad verificable del diseño del run (punto siguiente) más un control
  conservador de dependencia residual (autocorrelación y tamaño efectivo de
  muestra); nunca se infiere automáticamente por contar operaciones o épocas.
- **Unidad primaria de inferencia — época:** la unidad es la **época cerrada no
  solapada pre-anclada**; aporta como máximo **una** observación agregada
  (retorno neto de la época, exceso frente al benchmark y expectancy de sus
  operaciones). Las operaciones o posiciones dentro de una época **no
  multiplican la muestra**: son medidas de actividad y cobertura, no réplicas
  independientes. La inferencia y los intervalos de confianza se calculan con
  **bootstrap circular por bloques sobre las `M` posiciones de la cuadrícula
  planificada** (con las posiciones `sin_muestra` preservadas en su lugar, sin
  que aporten observación), nunca con bootstrap iid de operaciones ni
  remuestreando operaciones sueltas, conforme a la especificación reproducible
  siguiente.
- **Operación cerrada computable:** ciclo completo de una posición desde su
  primera entrada hasta su salida final. Las salidas parciales se consolidan en
  una sola operación y se contabilizan en la fecha de su cierre final; una
  nueva entrada después de quedar plano constituye otra operación. Solo cuentan
  operaciones cerradas y netas de costes. Se exigen `>= 30` operaciones
  cerradas computables como mínimo de actividad y cobertura; no son 30 réplicas
  independientes y no sustituyen el mínimo de épocas ni el control de
  dependencia.
- **Época independiente:** intervalo `(day, toDay]` cerrado y no solapado, con
  ancla y cadencia fijadas antes de ejecutar el run, conforme a
  `strategy_verification_cadence.py`. Se excluyen ventanas móviles y épocas
  abiertas. Una época es **válida** solo si contiene al menos una operación
  cerrada dentro del intervalo y dispone de serie diaria completa de equity neta
  y benchmark; si carece de muestra se clasifica `sin_muestra`. Se exigen al
  menos 12 épocas válidas y `n_eff >= 12`.
- **Cuadrícula temporal y huecos `sin_muestra`:** las épocas cerradas
  planificadas forman una cuadrícula cronológica `E = (e_1, ..., e_M)` cerrada,
  no solapada y pre-anclada, con cada posición marcada como `valida` o
  `sin_muestra` (`n` válidas, `M >= n`); `M` es el mismo denominador total de
  la consistencia del 60 %. La cuadrícula no se comprime ni se eliminan huecos
  internos: los lags `k` de autocorrelación se cuentan en posiciones de la
  cuadrícula, los bloques del bootstrap se forman sobre las `M` posiciones
  planificadas y las posiciones `sin_muestra` conservan su lugar sin aportar
  observación ni imputarse como retorno cero. En la consistencia remuestreada,
  una posición `sin_muestra` sigue contando en el denominador como no
  consistente. El empalme circular último→primero es solo la convención del
  bootstrap circular y no infiere contigüidad temporal observada; la
  autocorrelación no usa empalme circular. Se aplica fail-closed (`no_validada`)
  si `K < 1`, si algún lag no tiene al menos 2 pares válidos, si alguna varianza
  por pares es cero o si algún `rho`, `VIF` o estadístico bootstrap requerido
  resulta indefinido o no finito (incluido un remuestreo sin épocas válidas
  suficientes).
- **Independencia de diseño (fail-closed):** para que el run pueda acreditar
  muestra independiente deben cumplirse todas las condiciones y quedar
  registradas en el artefacto del run:
  1. las épocas son `(D_k, D_{k+1}]` cerradas, sin solape de días ni ventanas
     móviles, con ancla y cadencia pre-registradas;
  2. política, versiones de estrategia, umbrales, pool de candidatas,
     universo/sector PIT, costes y benchmark están congelados y pre-registrados
     en el `inputHash` antes de evaluar, sin cambios durante la ventana;
  3. ningún dato posterior a `D` ni de la ventana completa fuera del
     procedimiento PIT pre-registrado y congelado en el `inputHash` se ha usado
     para ajustar, seleccionar o normalizar; en particular, la normalización de
     prioridad de §7.2 y la reselección walk-forward del Modo B usan
     exclusivamente datos `<= D` con cadencia pre-registrada;
  4. cada época aporta como máximo una observación; las operaciones internas no
     se cuentan como réplicas;
  5. no hay cambio de versión de estrategia, política o datos dentro de una
     época, ni mezcla de versiones no declarada; en Modo B la reselección solo
     puede cambiar la estrategia en el límite de una época planificada y según
     la cadencia semanal pre-registrada. Si la cadencia de reselección no
     coincide con la cuadrícula de épocas o hay cambio dentro de una época, el
     run queda `no_validada` fail-closed.
  Si se incumple alguna, el run **no acredita muestra independiente** y no puede
  ser `robusta` ni `pendiente_paper`; se motiva `no_validada` con reason code de
  independencia o versión.
- **Control de dependencia residual multi-retardo:** con `n` épocas válidas se
  fija antes del run `K = min(n - 2, floor(n / 2))` y se calculan las
  autocorrelaciones `rho_neto[k]` y `rho_exceso[k]` para `k = 1..K` de las
  series de retornos netos por época y de excesos por época. Para
  `s ∈ {neto, exceso}`, `k = 1..K` y
  `P_k = { t ∈ {1..M-k} : e_t válida y e_{t+k} válida }`:

```text
xbarA(s,k) = mean(x[s,t]   for t in P_k)
xbarB(s,k) = mean(x[s,t+k] for t in P_k)

rho_s[k] = sum_{t in P_k}(x[s,t] - xbarA)(x[s,t+k] - xbarB)
           / sqrt( sum_{t in P_k}(x[s,t] - xbarA)^2
                   * sum_{t in P_k}(x[s,t+k] - xbarB)^2 )
```

  El denominador es el producto de las sumas de cuadrados centradas por pares
  (no el denominador común `sum_{t∈V}(x_t - xbar)^2`); sin huecos la fórmula
  queda completamente determinada y `|rho_s[k]| <= 1`. Se calculan los
  factores de inflación de varianza con ponderación de Bartlett/Newey-West:
  `VIF_s = max(1, 1 + 2 * sum_{k=1..K}(1 - k/(K+1)) * rho_s[k])` para
  `s ∈ {neto, exceso}`, y
  `n_eff = min(n, floor(n / VIF_neto), floor(n / VIF_exceso))`. Se exige
  `n_eff >= 12` para muestra independiente suficiente; si no, `no_validada`.
  El diagnóstico (`rho_neto[1..K]`, `rho_exceso[1..K]`, `vif_neto`,
  `vif_exceso`, `lag_max`, `n`, `n_eff`) se reporta en el artefacto. Varianza
  cero o autocorrelación indefinida (incluido `K < 1`) se tratan fail-closed
  como dependencia no medida (`no_validada`). El control de lags `1..K` con
  ponderación de Bartlett no demuestra independencia matemática: es un control
  conservador que acota la dependencia residual detectable dentro de la muestra
  disponible.
- **Bootstrap por bloques de época (reproducible):** la unidad de remuestreo
  es la posición de la cuadrícula planificada `M` (no la operación ni una
  lista comprimida de épocas), y cada remuestreo aplica los mismos índices `I_r`
  a todas las métricas (retorno neto, exceso, expectancy y demás estadísticos
  inferidos). Las posiciones `sin_muestra` conservan su lugar y se marcan como
  ausentes: no aportan observación ni se imputan como retorno cero; solo las
  `n` épocas válidas contribuyen valores. Nunca se calculan estadísticos con
  remuestreos distintos ni se comprime la cuadrícula. Se usa bootstrap circular
  por bloques sobre las `M` posiciones planificadas, con tamaño
  `b = max(2, ceil(n^(1/3)))` dependiente solo de `n`
  y `m = ceil(M / b)` bloques por remuestreo: cada bloque toma un inicio
  uniforme en `0..M-1` y la secuencia `(inicio + h) mod M` para `h = 0..b-1`;
  se concatenan bloques hasta alcanzar longitud `M` y se trunca el último
  bloque. Se fijan `B = 2000` remuestreos, semilla determinista `20260101` y
  un único generador `random.Random(20260101)`: para cada remuestreo
  `r = 0..B-1` en orden ascendente y cada bloque `j = 0..m-1` en orden se extrae
  secuencialmente `inicio = rng.randrange(M)`, se genera la secuencia de
  índices, se concatenan y se truncan a las primeras `M` posiciones, sin
  tiradas extra ni cambio de orden; el vector de índices `I_r` se aplica
  idéntico a todas las métricas. Los intervalos son percentiles 5 y 95 de la
  distribución bootstrap por interpolación lineal tipo 7 sobre los `B` valores
  ordenados `y_(1) <= ... <= y_(B)`:

```text
h_p = 1 + (B - 1) * p
q_p = y_(floor(h_p)) + (h_p - floor(h_p)) * (y_(floor(h_p)+1) - y_(floor(h_p)))
```

  Para `B = 2000`, `h_0.05 = 100.95` y `h_0.95 = 1900.05`; se conservan
  duplicados, sin suavizado ni winsorización. El artefacto registra `blockSize`,
  `resamples`, `seed`, `lagMax`, `intervalLow`, `intervalHigh`,
  `percentileMethod = "linear_type7"`, método de extracción RNG
  (`random.Random.randrange`), tamaño de cuadrícula `M` (`epochGridSize`) y
  conteo de épocas válidas y `sin_muestra`. Toda regla de confianza de §10.4
  debe usar este intervalo y nunca un bootstrap iid de operaciones.
- **Intervalo de confianza y regla de decisión:** el IC percentil 5–95 se
  calcula con el mismo vector `I_r` aplicado al retorno neto por época y al
  exceso por época. Para `robusta` y para la parte replay/OOS de
  `pendiente_paper` se exige que el percentil 5 de ambos (`retorno neto por
  época` y `exceso por época`) sea estrictamente `> 0`. Un intervalo
  indefinido, vacío o con algún remuestreo sin épocas válidas suficientes
  impide el veredicto favorable y se trata fail-closed.
- **Profit factor:** `PF = ganancias brutas netas / pérdidas brutas netas`
  sobre operaciones cerradas computables. Si no hay pérdidas y hay al menos una
  ganadora, `PF = +inf` y cumple el umbral; con cero operaciones cerradas no
  cumple (además falla el mínimo de 30). Si el denominador o numerador es
  indefinido, fail-closed.
- **Ventana OOS suficiente:** ventana pre-registrada antes del run y separada
  de cualquier ajuste o selección, con al menos 12 épocas cerradas válidas,
  `n_eff >= 12` y percentil 5 del IC bootstrap `> 0` para el retorno neto por
  época y el exceso por época. Si la ventana no existe, está incompleta o no
  cumple, no se es `robusta` y tampoco `pendiente_paper`.
- **Confirmación operativa longitudinal PAPER:** 12 épocas semanales cerradas y
  válidas en PAPER forward real (no replay), `n_eff >= 12`, sin incidentes
  críticos de reconciliación, con retorno neto y exceso positivos por época y
  percentil 5 del IC bootstrap `> 0` en ambos. PAPER no autoriza dinero real.
- **Consistencia del 60 %:** la unidad de cómputo es la época cerrada
  planificada, con peso igualitario de 1 por época, sin ponderar por días ni
  por operaciones. Una época es consistente cuando su retorno neto es `>= 0` y
  su exceso frente al benchmark es `> 0`. El denominador es el total de épocas
  cerradas planificadas; las épocas `sin_muestra` se incluyen en el denominador
  como no consistentes y se reportan por separado. El desglose obligatorio por
  régimen y sector es informativo y no altera el denominador principal.
- **Drawdown máximo:** `MDD = max_t((pico_t - equity_t) / pico_t)` sobre la curva
  diaria de equity neta, tomando `C_ref` como primer pico. El límite de
  `MDD <= 0,20` es un drawdown porcentual pico-a-valle del 20 %, **no** una
  pérdida monetaria de `0,20 * C_ref`.

**Precedencia del veredicto:** se evalúa en este orden exacto y se detiene en la
primera regla que aplica:

1. `no_validada` si faltan datos; la ventana OOS declarada está ausente o
   incompleta; se incumple cualquier condición de independencia de diseño; hay
   menos de 30 operaciones cerradas computables; hay menos de 12 épocas válidas;
   o el control de dependencia residual multi-retardo da `n_eff < 12`, `K < 1`,
   autocorrelación indefinida (incluido lag sin pares suficientes), varianza
   cero o estadístico bootstrap indefinido.
2. `refutada` si la muestra es válida y concurre `(retorno neto < 0 y MDD >
   0,20)` o `expectancy neta <= 0` en al menos el 60 % de las **épocas válidas
   con operaciones** (las épocas `sin_muestra` no aportan evidencia adversa a
   este denominador). `refutada` prevalece siempre sobre `en_observacion`.
3. `robusta` si se cumplen todos los criterios de retorno neto, benchmark,
   drawdown, expectancy, profit factor, número de operaciones, épocas
   (`n >= 12`, `n_eff >= 12`), independencia de diseño, consistencia, IC
   bootstrap (percentil 5 `> 0` en retorno neto por época y exceso por época) y
   ventana OOS del cuadro anterior, y existe confirmación operativa
   longitudinal PAPER según §10.4 (12 épocas semanales cerradas y válidas en
   PAPER forward real, `n_eff >= 12`, sin incidentes críticos de
   reconciliación y percentil 5 del IC bootstrap `> 0` en retorno neto y
   exceso).
4. `pendiente_paper` si se cumple la parte de replay/OOS de `robusta`
   (incluido el IC bootstrap) pero falta confirmación operativa longitudinal
   PAPER.
5. `en_observacion` en el resto de casos con muestra válida y sin refutación.

La promoción gobernada no se habilita automáticamente por este contrato:
requiere decisión expresa del propietario y evidencia conforme a §10.4.
Ningún veredicto de replay equivale a PAPER ni autoriza dinero real.

## 11. DÍA-D histórico integral (cuatro o cinco años)

### 11.1 Estado continuo de una simulación

El Sim Walk actual es un avance sólido, pero un run está limitado por
`max_trading_days=260` y los topes de 64 símbolos/800 barras. Un horizonte de
cuatro a cinco años necesita una simulación **continua**:

```text
SimRunState
  runId, t0, t1, mode, honestyLabel, schemaVersion, inputHash
  referenceCapital, deployableCapital, realizedNetProfit, cash
  ledger, positions, reservations, pendingFills, feedbackState
  policyFrozen, costModel, universePitManifest, sectorPitManifest
  dataSnapshotHash, indicatorModelVersions, corporateActionsManifest
  clock, checkpoint, metricsAccumulator, decisionJournal
```

Principios:

1. **Un único libro y un único capital inicial** para todo el run.
2. La división interna en bloques (ventanas de datos, lotes de días o
   checkpoints) es solo de ejecución; **no** crea simulaciones anuales
   independientes ni reinicia caja, posiciones, mandatos, reservas o feedback.
3. Cada bloque termina en un checkpoint durable que incluye `inputHash`,
   `dataSnapshotHash` y manifiestos de datos; reanudar un run recupera
   exactamente el estado anterior, sin duplicar fills ni perder realizados, y
   puede reproducir el resultado con el snapshot original aunque el proveedor
   corrija barras retrospectivamente.
4. `inputHash` incluye, en una única enumeración: política congelada, `C_ref`,
   modo, T0/T1, universo PIT, calendario y mercado, zona horaria, costes, seed,
   versión de código, versión de esquema, versiones de dependencias, versión de
   los modelos de indicadores, hashes de las barras históricas, manifiesto de
   acciones corporativas y versiones de las fuentes de datos. El snapshot de
   datos utilizado se conserva inmutable por hash: una corrección retrospectiva
   del proveedor no altera la reproducción del resultado original, que debe
   poder reejecutarse con el snapshot registrado. Dos ejecuciones con el mismo
   hash deben producir el mismo resultado.
5. La reanudación y la idempotencia se prueban entre bloques y ante fallos a
   mitad de bloque.
6. Las métricas se calculan sobre el run completo, no por la suma de métricas
   de bloques independientes.
7. La ventana de calentamiento de indicadores puede usar barras anteriores a
   T0, pero esas barras no cuentan como días de simulación ni generan
   decisiones antes de T0; cada decisión en D usa exclusivamente datos `<= D`.
8. Los topes actuales de la petición (64 símbolos / 800 barras por símbolo) no
   pueden ser el límite del horizonte lógico: la carga de barras y la
   persistencia del run se harán por ventanas/bloques desde servidor, de forma
   idempotente, manteniendo un único run lógico.

### 11.2 Universo y sector point-in-time

Para no incurrir en survivorship bias:

1. Reconstruir qué instrumentos eran elegibles en cada fecha `D`, incluyendo
   altas, bajas, cambios de ticker/nombre, absorciones y exclusiones.
2. Reconstruir `sector_at(D)` con fuente histórica o declarar el hueco.
3. `universe_point_in_time.py` aporta el contrato (`UniverseMember`,
   `eligible_at`, ventanas, fail-closed); `universe_point_in_time_catalog.py`
   aporta disponibilidad desde barras, pero debe revisarse: `active_from` y
   `active_until` aproximados y `sector_at` actual no bastan para certificar.
4. Si no se puede demostrar elegibilidad o sector en una fecha, se marca
   `universePitGap`/`sectorPitGap`. El motor no inventa sector ni asume que el
   universo actual existió siempre.
5. Un resultado de cuatro años solo puede etiquetarse como validado si no hay
   huecos no resueltos que puedan cambiar la selección. Si los hay, el
   artefacto lo declara como no certificable o parcial.

**Gate explícito de aceptación de Fase 3 (universo PIT):** no se certifica un
resultado histórico si falta alguno de estos elementos verificables:

1. identificadores históricos estables de instrumentos;
2. fechas verificables de alta y baja;
3. cambios de ticker, absorciones y deslistados;
4. sector histórico en cada fecha;
5. tratamiento documentado de splits y dividendos;
6. procedencia y cobertura temporal de las fuentes.

Si no se dispone de esos datos, el resultado queda como `parcial` o
`no_certificable`; nunca se completa con el universo o sector actual ni con
ceros.

### 11.3 Costes, corporativas y fricción

- Los fills de simulación usan el modelo de costes declarado
  (`REFERENCE_COSTS` mientras no exista un `TradingCost` de broker más
  preciso); el artefacto debe declarar `returnBasis`, `curve_basis` y
  `benchmarkBasis`.
- **Benchmark:** debe compararse cartera frente a benchmark sobre la misma base,
  preferentemente **retorno total con dividendos incluidos**; si solo hay
  variación de precio, se etiqueta explícitamente `price_return` y el informe
  advierte de que no es comparable con una cartera que percibe dividendos. No se
  presenta como superioridad una comparación con bases cruzadas.
- Gaps y stops: se mantiene la regla conservadora actual (stop que dispara en
  D se ejecuta en apertura de D+1 si no hay precio intradía ejecutable),
  declarada como supuesto.
- Splits, dividendos, cambios de ticker y eventos corporativos deben aplicarse
  con datos point-in-time; si faltan, se marca el hueco y no se ajusta a
  ciegas.
- Deslistados: liquidación declarada al último precio disponible o regla
  explícita; nunca desaparición silenciosa de la posición.

### 11.4 Modos y honestidad

- **Modo A (`hindsight`):** política y estrategias congeladas; sirve para
  estresar cupos, pesos y vetos, no para medir calidad de selección.
- **Modo B (`walk-forward`):** reselección semanal PIT sobre pool top-K de
  `research_trials`, con score `trial_score_cpcv_v1` (CPCV ligero, fallback
  holdout/IS). El pool queda fijado en T0, no es LAB optimize completo (sin
  grid search/PBO CSCV) y así debe presentarse en UI y artefacto.
- **Cobertura del Modo B (limitación estructural):** al fijar el pool top-K en
  T0, el Modo B solo evalúa la reselección entre candidatas ya conocidas en T0;
  no reproduce toda la evolución histórica de LAB ni puede incorporar
  candidatas aparecidas después de T0. La UI y el informe final deben mostrar
  esta limitación como campo de cobertura del experimento y acotar las
  conclusiones a ella. No invalida el Modo B, pero impide presentarlo como
  reproducción completa del proceso histórico de descubrimiento.
- **Modo B e independencia de diseño:** Modo B puede acreditar muestra OOS
  walk-forward y aspirar a `pendiente_paper`/`robusta` solo si la reselección
  semanal PIT pre-registrada cumple las condiciones de independencia de diseño
  de §10.4: datos exclusivamente `<= D`, política/pool/cadencia congelados en
  el `inputHash` y cambios de estrategia solo en límites de época planificada.
  Si la cadencia de reselección no coincide con la cuadrícula de épocas o hay
  cambio dentro de una época, el veredicto queda limitado a `en_observacion` o
  `no_validada` y nunca `robusta`/`pendiente_paper` por presunción.
- El resultado de replay **no** es `PAPER_CONFIRMED` ni autoriza dinero real.

## 12. UI de análisis temporal e informe integral

### 12.1 Pantalla DÍA-D propuesta

Un único cursor temporal `T0 → D0, D1, …` con cuatro columnas sincronizadas:

1. **Lo que sabía la APP:** datos disponibles hasta el cierre de D, régimen,
   indicadores, estrategia/versión, evidencia y universo elegible.
2. **Lo que decidió AUTO:** compras, ventas, vetos, capital, riesgo, tamaño,
   pesos resultantes y justificación.
3. **Lo que hizo el mercado:** OHLCV real, variación posterior, gaps y
   benchmark.
4. **Lo que ocurrió en el libro:** fills, posiciones, caja, equity, P&L,
   costes y comparación con el libro histórico.

Debe existir navegación anterior/siguiente, play/pausa y selector de fecha.
Al seleccionar una operación se muestra su historia completa: señal, estrategia,
versión, indicadores, entrada, stop, objetivo, cantidad, coste, ejecución y
resultado. No basta con una línea de equity.

### 12.2 Contrato de datos diario y correcciones UI

El artefacto diario de Sim Walk ya emite las claves necesarias:
`fills`, `approvedBuys`, `approvedSells`, `exitReasonCodes`, `positions`,
`marks`, `queuedFills`, `vetoReasonCodes`, `decisions`, `regime`, `cash`,
`equity`, y cupos opcionales. El reproductor debe:

- parsear y conservar `exitReasonCodes`, `marks`, `queuedFills` y cupos;
- mostrar ventas aprobadas, fills y motivos de salida junto a compras, vetos y
  posiciones;
- mostrar el detalle seleccionable de cada operación;
- corregir las claves de comparación (`netReturnPct`, `maxDrawdownPct` y sus
  alias compatibles) para no mostrar «Sin dato todavía» donde sí hay dato;
- renderizar `contrast` y `decisionContrast` con interpretación visual, no solo
  JSON crudo.

### 12.3 Informe final al llegar a hoy

| Área | Contenido mínimo |
| --- | --- |
| Rentabilidad | Retorno neto, curva de equity y comparación con benchmark |
| Riesgo | Drawdown máximo, volatilidad y riesgo comprometido |
| Actividad | Número de operaciones, rotación y duración media |
| Operaciones | Ganadoras, perdedoras, expectancy y profit factor |
| Cartera | Exposición media, caja y capital utilizado |
| Diversificación | Peso por valor, sector, concentración HHI |
| Estrategias | Resultado por estrategia y versión |
| Indicadores | Aportación por indicador y combinación |
| Mercado | Resultados por régimen y sector |
| Decisiones | Compras, ventas, vetos y oportunidades descartadas |
| Calidad | Gaps de datos, fills, costes y trazabilidad |
| Robustez | Independencia de diseño acreditada, diagnóstico de dependencia residual multi-retardo (`rho_neto`/`rho_exceso` en lags `1..K`, `vif_neto`, `vif_exceso`, `lag_max`, `n`, `n_eff`) e intervalos de confianza por bootstrap circular de bloques de época con `blockSize`, `resamples`, `seed`, `lagMax`, `intervalLow`, `intervalHigh`, `percentileMethod` (`linear_type7`) y `epochGridSize` registrados, preservando huecos `sin_muestra` de la cuadrícula planificada |
| Cobertura | Modo A/B, `benchmarkBasis` (`total_return`/`price_return`), snapshot de datos y limitación estructural del Modo B (pool top-K fijado en T0, solo candidatas conocidas en T0) |

El informe debe separar el veredicto de cartera del veredicto por estrategia y
mostrar explícitamente las bases de cálculo (`C_ref`, `D_t`, costes, modo A/B,
`benchmarkBasis`, etiqueta de honestidad y huecos PIT). En Modo B debe mostrar
la limitación de cobertura como característica del experimento: no reproduce
toda la evolución histórica de LAB ni incorpora candidatas posteriores a T0, por
lo que las conclusiones quedan acotadas a la reselección entre candidatas
conocidas en T0.

## 13. Criterios de aceptación para las fases posteriores

Sin implementar aún, cada fase deberá demostrar:

### Fase 1 — Política completa y asignador

- `C_ref`, regla de reinversión híbrida y límites efectivos definidos y
  versionados.
- Todos los campos de política expuestos y validados en servidor y UI,
  incluidos `portfolioGrossMax`, `maxSingleNamePct`, `requireLabValidated`,
  `sellNotionalMax` y los de rebalanceo.
- Asignador conjunto determinista (`Asignador v1`) sustituye FIFO; no
  order-dependence; puede comprar menos y conservar caja; mínimo de compra
  nunca se alcanza subiendo; regla de orden global y excluyente evaluada sobre
  todo el conjunto elegible: prioridad solo si todas las candidatas comparten
  el mismo contrato de normalización pre-registrado (`normalizationId`,
  `normalizationVersion`, `specHash`; la coincidencia de rango no basta) con
  clave `(-prioridad, strategyKey, strategyVersion, instrumentId, signalId)` y,
  en cuanto una candidata carezca de esa normalización común, prioridad
  excluida de todo el orden (también dentro de una misma estrategia) con clave
  `(strategyKey, strategyVersion, instrumentId, signalId)` y
  `priority_not_normalized`; duplicados y eliminaciones resueltos por la misma
  clave (gana la menor; cae la mayor); `orderMode` registrado en el plan y en
  `allocationTrace`; caja de ventas pendientes de D+1 no gastable hasta fill
  confirmado.
- Correlación y concentración aplicadas según el contrato de §5.1 (solo
  positiva, ventana y mínimo de observaciones, `correlation_unmeasured` y tope
  por grupo correlacionado).
- Todas las ventas pasan por el gate común; categoría A exenta de mínimos y
  con precedencia; G1 deja de ser deuda latente.
- Pruebas de tabla para los ejemplos de §7.3, la prueba de idéntico plan ante
  distinto orden de entrada, el caso de escalas incompatibles `0..1` frente a
  `0..100` sin normalización PIT común, el de igual rango con distinto
  `specHash`, el de una candidata sin normalización que deshabilita la
  prioridad global y el de contrato común con prioridad descendente y desempate
  ascendente, y las pruebas de concurrencia, idempotencia y fail-closed.

### Fase 2 — Gestión autónoma de posiciones

- Compras virtuales automáticas dentro de política solo cuando workers estén
  armados; salidas completas y parciales; trailing y objetivos; protección
  reduce-only.
- Rotación con coste y rebalanceo por desviación de pesos con histéresis.
- Recuperación, reservas, reconciliación y journal ante reinicio/fallo.

### Fase 3 — DÍA-D histórico completo

- Horizonte continuo de 4–5 años con un único `C_ref`, libro, caja, posiciones,
  reservas, feedback y checkpoint reanudable, con `inputHash` ampliado y
  snapshot de datos inmutable por hash (O-7).
- Gate explícito de universo PIT: identificadores estables, fechas verificables
  de alta/baja, cambios de ticker/absorciones/deslistados, sector histórico,
  splits/dividendos y procedencia/cobertura de fuentes. Sin ello, resultado
  `parcial` o `no_certificable`; sin survivorship silencioso.
- Costes, gaps, splits, dividendos y deslistados con base declarada;
  `benchmarkBasis` explícito (retorno total con dividendos o, si no, etiquetado
  como `price_return` no comparable).
- Modo A/B etiquetados con honestidad; Modo B no se presenta como LAB optimize
  completo y declara su limitación de cobertura (pool fijado en T0, solo
  candidatas conocidas en T0).

### Fase 4 — UI e informe integral

- Cursor temporal único y cuatro columnas sincronizadas.
- Detalle de compras, ventas, fills, vetos y motivos de salida.
- Corrección del parser de `sim-walk-model.ts` y de las claves de comparación.
- Informe final completo y atribución comprensible, incluida la cobertura y
  limitaciones del Modo B visibles en UI e informe.

### Fase 5 — Aprendizaje gobernado

- Tres circuitos separados con evidencias compartidas y sin mutación
  simultánea de reglas evaluadas.
- `dia_d_oos_supported` con compatibilidad de eventos antiguos; nunca
  confundido con `PAPER_CONFIRMED`.
- Rotación durable, champion/challenger, verificación con muestras
  independientes y promoción propuesta con `activationAllowed=false`.
- Veredicto de cartera que aplica el contrato de §10.4: operaciones cerradas
  computables como mínimo de actividad (no réplicas), épocas cerradas
  no solapadas pre-ancladas como unidad primaria de inferencia, condiciones de
  independencia de diseño verificables en el artefacto, control de dependencia
  residual multi-retardo (`rho_neto`/`rho_exceso` en lags `1..K`, `VIF` y
  `n_eff >= 12`) y bootstrap circular por bloques de época con `blockSize`,
  `resamples`, `seed`, `lagMax` e intervalo percentil registrados; sin ellos el
  run no puede ser `robusta` ni `pendiente_paper`.
- PAPER como comprobación forward independiente; nunca dinero real.

## 14. Decisiones del propietario

**Decisiones aprobadas por el propietario el 2026-12-15** (aprobación
documental; no abre Fase 1 ni activa nada):

| Decisión | Resolución | Estado |
| --- | --- | --- |
| Semántica del umbral de reinversión | Umbral de **activación del desbloqueo del beneficio realizado acumulado**: al cruzar el 25 % se desbloquea todo `R_t` acumulado, no solo el exceso (`R_t=26.000 €` ⇒ `D_t=126.000 €` si el equity lo permite) | Aprobada |
| Modo por defecto de reinversión | `profitReinvestEnabled=false`; mantener desactivada conserva la política histórica de capital fijo | Aprobada |
| Semántica de `targetPositions` | Es un objetivo, nunca una obligación de compra ni un mínimo | Aprobada |
| Umbral de reinversión, histéresis y tope | `25 %` de `C_ref`; histéresis `5 pp`; incremento máximo `50 %` de `C_ref` sobre beneficio realizado neto | Aprobada |
| Capital inicial virtual por defecto | Configurable por cuenta; `100.000 €` como valor inicial por defecto | Aprobada |
| Número de posiciones objetivo | `targetPositions=6` (con `maxOpenPositions` existente como techo), como objetivo no obligatorio | Aprobada |
| Política de correlación | `maxPairwiseCorrelation=0.80`, 60 sesiones PIT, mínimo 40 retornos coincidentes, solo correlación positiva; grupos por componentes conexas transitivas con pares `>= 0.60` (una conexión indirecta A-B-C incluye A y C en el mismo grupo) y tope `maxCorrelationClusterExposurePct=40 %` de `D_t`; sin dato ⇒ veto `correlation_unmeasured` | Aprobada |
| Banda y umbral de rebalanceo/rotación | `rebalanceBandPct=5 pp`; `rotationMinEdgeBps=20 bps`; `maxRotationsPerDay=2` | Aprobada |
| Criterios de veredicto de cartera y promoción gobernada | Criterios numéricos de §10.4 (no los estados semánticos de §10.3), con las definiciones operativas aprobadas: independencia como propiedad de diseño verificable más control de dependencia residual multi-retardo (`rho_neto`/`rho_exceso` en lags `1..K`, `VIF`, `n_eff >= 12`), época cerrada no solapada pre-anclada como unidad primaria de inferencia con bootstrap circular por bloques de época reproducible sobre las `M` posiciones planificadas (`b = max(2, ceil(n^(1/3)))`, `B = 2000`, semilla `20260101`, intervalos percentil 5–95 y parámetros registrados), regla de decisión de percentil 5 del IC bootstrap `> 0` en retorno neto y exceso por época, `>= 30` operaciones cerradas computables como mínimo de actividad (no réplicas independientes), consistencia del 60 % sobre épocas cerradas planificadas, drawdown porcentual pico-a-valle, ventana OOS mínima de 12 épocas y confirmación PAPER de 12 épocas semanales, y precedencia cerrada del veredicto | Aprobada |

**Alcance de la aprobación:** la aprobación de estos umbrales cierra las
reservas documentales del diseño, pero **no** abre la implementación de Fase 1
por sí sola, no activa workers AUTO/Sim Walk/`PAPER_D_EXECUTE`, no habilita
promoción gobernada automática y no autoriza dinero real, órdenes XTB ni
ejecución autónoma. La apertura de Fase 1 y cualquier activación futuras
requieren decisión expresa separada.

**Contratos de aceptación por fase (dejados como gates explícitos):**

- **Fase 3 (universo PIT):** sin identidades históricas estables, fechas
  verificables, cambios corporativos, sector histórico, splits/dividendos y
  procedencia/cobertura de fuentes, el resultado queda `parcial` o
  `no_certificable`.
- **Benchmark:** `benchmarkBasis` declarado; preferentemente retorno total con
  dividendos; si solo hay precios, etiquetarlo como `price_return` no
  comparable.
- **Modo B:** limitación de cobertura visible en UI e informe (pool top-K fijado
  en T0, solo reselección entre candidatas conocidas en T0).
- **Reproducibilidad:** `inputHash` ampliado y snapshot inmutable por hash.

**Estado de la revisión documental:** O-2, O-3, O-4 y O-7 quedan resueltos en
la revisión documental y las propuestas de §14 fueron aprobadas por el
propietario el 2026-12-15. La Fase 0 queda aprobada como diseño documental; la
versión `v2.88.247-beta` permanece como referencia sellada y no se modifica.
La aprobación no implementa código, no activa workers AUTO/Sim Walk/
`PAPER_D_EXECUTE`, no autoriza dinero real ni órdenes XTB y no abre por sí sola
las Fases 1–5: cada fase se abrirá con decisión expresa posterior.

## 15. Fuera de alcance de Fase 0

- Cambios de código, migraciones, API, UI, tests, configuración o datos.
- Activación de workers AUTO, Sim Walk o `PAPER_D_EXECUTE`.
- Órdenes a XTB o a cualquier broker real.
- Modificar el tag `v2.88.247-beta` o su commit.
- Declarar que una estrategia o cartera es ganadora sin evidencia independiente
  suficiente.
