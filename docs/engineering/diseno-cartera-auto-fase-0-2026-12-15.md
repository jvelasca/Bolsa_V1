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
| `risk_t` — riesgo comprometido | Suma de pérdidas máximas previstas hasta stop de posiciones abiertas y plan propuesto. | `cantidad × distancia al stop`. |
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

### 4.3 Reinversión híbrida con umbral (opt-in, propuesta a aprobar)

- `profitReinvestEnabled=false` por defecto: `D_t = C_ref`.
- Si está activo:
  - activación al alcanzar `R_t >= 25 % de C_ref`;
  - histéresis: desactivación al caer `R_t < 20 % de C_ref` (umbral menos 5 pp);
  - incremento máximo de `D_t`: `50 % de C_ref`;
  - evaluación determinista al cierre diario;
  - `unlockedProfit_t = reinvestActive_t ? min(max(R_t, 0), 0.50 * C_ref) : 0`;
  - `D_t = min(equity_t, C_ref + unlockedProfit_t)`.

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
cashAvailableBuy    = cash_t - cashReserveMin - reservasCompraVivas
grossHeadroom       = max(0, grossCap_t - gross_t)
riskRemaining       = max(0, riskBudget - risk_t)
riskCapacity_i      = min(maxRiskPerTrade, riskRemaining) / stopDistancePct_i
```

Toda cantidad candidata es el mínimo de las restricciones aplicables. Si el
mínimo queda por debajo de `buyNotionalMin`, la operación se veta; nunca se
sube artificialmente para alcanzar el mínimo.

## 5. Política de cartera v2 — contrato conceptual

Los nombres definitivos de API/DB y la migración se fijarán en Fase 1. El
contrato funcional que debe existir es:

| Grupo | Campo conceptual | Default / propuesta | Regla |
| --- | --- | --- | --- |
| Capital | `referenceCapital` | Obligatorio; propuesta de importe a aprobar | Bloqueado al armar política/run; base de riesgo. |
| Reinversión | `profitReinvestEnabled` | `false` propuesto (opt-in) | Si false, `D_t=C_ref`. |
| Reinversión | `profitReinvestThresholdPct` | `25` | Umbral sobre `C_ref`. |
| Reinversión | `profitReinvestHysteresisPct` | `5` | Desactiva en `25-5=20 %`. |
| Reinversión | `profitReinvestMaxIncrementPct` | `50` | Tope del incremento de `D_t` sobre `C_ref`. |
| Riesgo | `maxRiskPerTradePct` | `1.0` (existente) | Sobre `C_ref`. |
| Riesgo | `riskBudgetPct` | `6.0` (existente) | Sobre `C_ref`. |
| Cartera | `targetPositions` | Decisión abierta | Número deseado de valores. |
| Cartera | `maxOpenPositions` | `10` (existente) | Techo duro. |
| Cartera | `targetWeightPct` | `min(maxSingleNamePct, 100/targetPositions)` | Peso objetivo base por posición. |
| Cartera | `maxSingleNamePct` | `20.0` (existente) | Techo duro por valor; base `D_t`. |
| Cartera | `maxSectorExposurePct` | `40.0` (existente) | Techo duro por sector; base `D_t`. |
| Cartera | `minNamesTarget` | `3` (existente) | Preferencia de ranking legada; no obliga a comprar. |
| Cartera | `portfolioGrossMax` | `None` (existente) | Techo absoluto adicional; nunca supera `D_t`. |
| Cartera | `cashReserveMin` | `0` (existente) | Reserva mínima de caja. |
| Correlación | `maxPairwiseCorrelation` | Decisión abierta | Si la política exige correlación y no hay datos, veto `correlation_unmeasured`. |
| Correlación | `correlationLookbackDays` | Decisión abierta | Ventana de observación PIT. |
| Compra | `buyNotionalMin` / `buyNotionalMax` | `100` / `5000` (existentes) | Rango duro por orden; mínimo no se alcanza subiendo. |
| Compra | `buyNotionalDayMax` / `buyNotionalWeekMax` | `None` (existentes) | Cupos sobre compras brutas + reservas; ventas no liberan cupo. |
| Venta | `sellNotionalMin` | `50` (existente) | Solo venta discrecional; no aplica a protección. |
| Venta | `sellNotionalMax` | Nuevo | Solo venta discrecional; por orden/decisión. |
| Rebalanceo | `rebalanceBandPct` | Propuesta `5` pp | Histéresis de desviación de peso objetivo. |
| Rebalanceo | `minRebalanceNotional` | Propuesta igual a `sellNotionalMin` | Mínimo de una reducción discrecional. |
| Rotación | `rotationMinEdgeBps` | Propuesta `20` bps | Mejora esperada neta mínima frente al coste. |
| Rotación | `maxRotationsPerDay` | Propuesta a aprobar | Límite de rotaciones por jornada. |
| Feedback | `feedbackMode` | `governed` (existente) | `off` / `advisory` / `governed`; no muta reglas en evaluación. |

La UI debe exponer todas las claves que el servidor modela y consume,
especialmente `portfolioGrossMax`, `maxSingleNamePct` y `requireLabValidated`,
con la base de cálculo visible (`C_ref` o `D_t`). La falta actual de controles
en `portfolio-auto-policy-panel.tsx` es un defecto de producto a cerrar en
Fase 1.

### 5.1 Contratos de datos conceptuales

Estos contratos fijan la información mínima que debe viajar entre evaluación,
planificación, ejecución y journal; los tipos definitivos se acordarán en
Fase 1.

| Contrato | Campos mínimos | Uso |
| --- | --- | --- |
| `PortfolioPolicyV2` | `version`, `referenceCapital`, parámetros de reinversión, riesgo, distribución, correlación, compras, ventas, rebalanceo y feedback | Política congelada por versión; su hash entra en el run DÍA-D. |
| `PortfolioSnapshot` | `asOf`, `C_ref`, `D_t`, `R_t`, `cash`, `gross`, `equity`, `riskCommitted`, posiciones, exposición por sector, reservas, cupos y `feedbackState` | Fotografía de entrada de cada día; inmutable para la decisión. |
| `Opportunity` | `instrumentId`, `strategyKey`/`strategyVersion`, `signal`, `score`/prioridad, `priceRef`, `stop`, `target`, `sectorPit`, `correlationRef`, `estimatedCost`, `expiresAt`/vigencia y `reasonCodes` | Candidata evaluada, con datos PIT y motivo de elegibilidad/descarte. |
| `PortfolioPlan` | `targetPortfolio`, `buyOrders`, `sellOrders`, `vetoes`, `cashAfter`, `riskAfter`, `allocationTrace`, `policyVersion`, `inputHash` | Salida determinista del asignador y del rebalanceo; base de reservas y journal. |
| `RebalanceDecision` | `positionId`, acción (`keep`/`add`/`reduce`/`rotate`/`do_nothing`), `currentWeight`, `targetWeight`, `notional`, `estimatedCost`, `expectedEdgeBps`, `hurdleBps`, `category`, `reasonCodes` | Explica cada ajuste de cartera y por qué se ejecuta o se descarta. |
| `SellIntent` | `positionId`, `category` (`mandatory_protection`/`discretionary_rebalance`), `reasonCode`, `signalKind`, `quantity`, `priceRef`, `exemptFromEconomicLimits` | Entrada única al gate común de ventas; la categoría desconocida no se exime. |
| `PortfolioVerdict` | `verdict` (`robusta`/`en_observacion`/`no_validada`/`refutada`/`pendiente_paper`), muestras, épocas, evidencia independiente, motivos y `activationAllowed=false` | Veredicto de cartera separado del veredicto por estrategia; no autoriza promoción ni dinero real. |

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

### 7.2 Algoritmo determinista

1. **Snapshots y métricas.** Calcular `equity_t`, `gross_t`, `risk_t`, `R_t`,
   `D_t`, capacidad de caja, exposición y riesgo.
2. **Elegibilidad.** Para cada oportunidad: datos PIT completos, señal
   aprobada, stop y objetivo válidos, estrategia/versión identificable, no
   congelada por feedback y coste estimado disponible. Todo descarte se registra
   con su motivo.
3. **Capacidad por candidata.** Calcular el mayor notional permitido como
   mínimo de:

   ```text
   min(
     targetWeightPct * D_t,
     maxSingleNamePct * D_t - exposicion_actual_valor,
     maxSectorExposurePct * D_t - exposicion_actual_sector,
     buyNotionalMax,
     riskCapacity_i,
     cajaDisponibleCompra,
     grossHeadroom,
     cupoDiarioRestante,
     cupoSemanalRestante,
     límite de correlación
   )
   ```

   Una candidata con stop ausente o distancia no positiva se veta; no se
   estima un stop para poder comprar.
4. **Reparto conjunto.** Si la suma de notionales deseados cabe en el
   presupuesto disponible, se asignan los deseados. Si no cabe, se reparte el
   presupuesto de forma proporcional a los pesos objetivo/prioridades, con
   topes individuales. Las candidatas cuyo notional resultante sea inferior a
   `buyNotionalMin` se eliminan (no se reescalan al alza) y su presupuesto se
   redistribuye entre las restantes hasta que el reparto sea estable.
5. **Restricciones de cartera.** Verificar sector, correlación de la cartera
   resultante, concentración, reserva de caja y riesgo total. Si el conjunto
   incumple un límite, se elimina o reduce la candidata peor priorizada y se
   recalcula; el criterio de desempate es determinista (p. ej. score y símbolo).
6. **Resultado válido aunque haya caja.** Si ninguna candidata supera los
   filtros, el plan de compras es vacío y se conserva caja. No se completa el
   número de posiciones por obligación.
7. **Ventas primero.** Las salidas obligatorias se calculan antes de las
   compras y tienen prioridad; los importes liberados pueden reducir la venta
   discrecional necesaria, pero no justifican relajar límites de riesgo.

### 7.3 Ejemplos numéricos de aceptación

**Ejemplo 1 — Una sola oportunidad buena y tres huecos libres.**

- `C_ref = 100.000 €`; `D_t = 100.000 €`; `targetPositions = 4`;
  `targetWeightPct = 20 %` (topado por `maxSingleNamePct = 20 %`);
  `buyNotionalMax = 20.000 €`; `maxRiskPerTrade = 1.000 €`; stop de la
  candidata = 5 %.
- Capacidad por riesgo: `1.000 / 0,05 = 20.000 €`.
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
- `R_t = 20.000 €`: por debajo de `25.000 €` ⇒ `reinvestActive=false`;
  `D_t = 100.000 €`, aunque `equity = 120.000 €`.
- `R_t = 26.000 €`: activación; `unlockedProfit = 26.000 €`;
  `D_t = min(equity, 126.000 €) = 126.000 €` si el equity lo permite.
- `R_t = 80.000 €`: tope `50 %` ⇒ `unlockedProfit = 50.000 €`;
  `D_t <= 150.000 €`.
- `R_t = 18.000 €`: desactivación por histéresis (`< 20.000 €`);
  `D_t = 100.000 €`; si `gross = 120.000 €`, **no se vende** por este motivo,
  pero se congela nueva exposición hasta que `gross <= D_t` o se recupere el
  umbral.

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
   discrecional (no se exime por defecto); los motivos de protección están en
   una allowlist explícita;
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

Los criterios numéricos exactos quedan abiertos; ningún veredicto de replay
equivale a PAPER ni autoriza dinero real.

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
  clock, checkpoint, metricsAccumulator, decisionJournal
```

Principios:

1. **Un único libro y un único capital inicial** para todo el run.
2. La división interna en bloques (ventanas de datos, lotes de días o
   checkpoints) es solo de ejecución; **no** crea simulaciones anuales
   independientes ni reinicia caja, posiciones, mandatos, reservas o feedback.
3. Cada bloque termina en un checkpoint durable; reanudar un run recupera
   exactamente el estado anterior, sin duplicar fills ni perder realizados.
4. `inputHash` incluye política congelada, `C_ref`, modo, T0/T1, universo PIT,
   costes, seed, versión de código y versión de esquema. Dos ejecuciones con
   el mismo hash deben producir el mismo resultado.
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

### 11.3 Costes, corporativas y fricción

- Los fills de simulación usan el modelo de costes declarado
  (`REFERENCE_COSTS` mientras no exista un `TradingCost` de broker más
  preciso); el artefacto debe declarar `returnBasis` y `curve_basis`.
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
| Robustez | Muestras independientes e intervalos de confianza |

El informe debe separar el veredicto de cartera del veredicto por estrategia y
mostrar explícitamente las bases de cálculo (`C_ref`, `D_t`, costes, modo A/B,
etiqueta de honestidad y huecos PIT).

## 13. Criterios de aceptación para las fases posteriores

Sin implementar aún, cada fase deberá demostrar:

### Fase 1 — Política completa y asignador

- `C_ref`, regla de reinversión híbrida y límites efectivos definidos y
  versionados.
- Todos los campos de política expuestos y validados en servidor y UI,
  incluidos `portfolioGrossMax`, `maxSingleNamePct`, `requireLabValidated`,
  `sellNotionalMax` y los de rebalanceo.
- Asignador conjunto determinista sustituye FIFO; no order-dependence; puede
  comprar menos y conservar caja; mínimo de compra nunca se alcanza subiendo.
- Todas las ventas pasan por el gate común; categoría A exenta de mínimos y
  con precedencia; G1 deja de ser deuda latente.
- Pruebas de tabla para los ejemplos de §7.3 y para concurrencia,
  idempotencia y fail-closed.

### Fase 2 — Gestión autónoma de posiciones

- Compras virtuales automáticas dentro de política solo cuando workers estén
  armados; salidas completas y parciales; trailing y objetivos; protección
  reduce-only.
- Rotación con coste y rebalanceo por desviación de pesos con histéresis.
- Recuperación, reservas, reconciliación y journal ante reinicio/fallo.

### Fase 3 — DÍA-D histórico completo

- Horizonte continuo de 4–5 años con un único `C_ref`, libro, caja, posiciones,
  reservas, feedback y checkpoint reanudable.
- Universo y sector PIT con fuente reconstruida o huecos declarados; sin
  survivorship silencioso.
- Costes, gaps, splits, dividendos y deslistados con base declarada.
- Modo A/B etiquetados con honestidad; Modo B no se presenta como LAB optimize
  completo.

### Fase 4 — UI e informe integral

- Cursor temporal único y cuatro columnas sincronizadas.
- Detalle de compras, ventas, fills, vetos y motivos de salida.
- Corrección del parser de `sim-walk-model.ts` y de las claves de comparación.
- Informe final completo y atribución comprensible.

### Fase 5 — Aprendizaje gobernado

- Tres circuitos separados con evidencias compartidas y sin mutación
  simultánea de reglas evaluadas.
- `dia_d_oos_supported` con compatibilidad de eventos antiguos; nunca
  confundido con `PAPER_CONFIRMED`.
- Rotación durable, champion/challenger, verificación con muestras
  independientes y promoción propuesta con `activationAllowed=false`.
- PAPER como comprobación forward independiente; nunca dinero real.

## 14. Decisiones abiertas para aprobación del propietario

| Decisión | Propuesta inicial | Estado |
| --- | --- | --- |
| Umbral de reinversión | `25 %` de `C_ref` sobre beneficio realizado neto | Propuesto en ADR-057; aprobar/ajustar |
| Histéresis y tope | `5 pp` de histéresis; incremento máximo `50 %` de `C_ref` | Propuesto; aprobar/ajustar |
| Modo por defecto de reinversión | `profitReinvestEnabled=false` (opt-in) | Propuesto; confirmar |
| Capital inicial virtual por defecto | Importe configurable por cuenta; valor por defecto a fijar | Abierto |
| Número de posiciones objetivo | `targetPositions=6` (con `maxOpenPositions` existente como techo) | Abierto; valor inicial a aprobar |
| Política de correlación | `maxPairwiseCorrelation=0.80` sobre 60 sesiones PIT; sin dato ⇒ veto `correlation_unmeasured` | Abierto; valor y ventana a aprobar |
| Banda y umbral de rebalanceo/rotación | `rebalanceBandPct=5 pp`; `rotationMinEdgeBps=20 bps`; `maxRotationsPerDay` a fijar | Abierto |
| Criterios de veredicto de cartera y promoción gobernada | Criterios propuestos en §10.3; umbrales numéricos por definir con evidencia independiente | Abierto |

Hasta que estas decisiones se aprueben, no se abre la implementación de Fase 1.
La versión `v2.88.247-beta` permanece como referencia sellada y no se modifica.

## 15. Fuera de alcance de Fase 0

- Cambios de código, migraciones, API, UI, tests, configuración o datos.
- Activación de workers AUTO, Sim Walk o `PAPER_D_EXECUTE`.
- Órdenes a XTB o a cualquier broker real.
- Modificar el tag `v2.88.247-beta` o su commit.
- Declarar que una estrategia o cartera es ganadora sin evidencia independiente
  suficiente.
