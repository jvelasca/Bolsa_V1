# ADR-057 — Cartera AUTO autónoma, asignación y rebalanceo (diseño Fase 0)

- **Estado:** Accepted — Fase 0 aprobada el 2026-12-15; Fases 1–2 implementadas en esta entrega (ledger exclusivamente virtual; workers OFF por defecto)
- **Fecha:** 2026-12-15
- **Referencia sellada de auditoría:** `v2.88.247-beta`
  (`04796120dc9148faea3963c9b0f295ce0d3a6d8b`)
- **Alcance de este ADR:** decisión de producto y arquitectura documental.
  No autoriza cambios de código, migraciones, UI ni activación de workers.
- **Depende de:** [ADR-054](./054-portfolio-auto-self-feeding.md),
  [ADR-055](./055-dia-d-walk-calendario-realidad-c.md),
  [ADR-056](./056-dia-d-sim-walk.md),
  [PROJECT_PREMISES §7.5 / §7.6](../PROJECT_PREMISES.md)
- **Diseño funcional/técnico asociado:**
  [diseño Cartera AUTO Fase 0](../engineering/diseno-cartera-auto-fase-0-2026-12-15.md)

## Contexto

La auditoría estratégica y técnica de `v2.88.247-beta` concluye que existe una
base sólida (motor AUTO, ejecución simulada, política por cuenta, reservas,
journal y dos herramientas DÍA-D), pero que el producto aún no es una cartera
autónoma completa:

- `PortfolioAutoPolicy` es un conjunto de **límites máximos**, no una política
  de asignación objetivo ni de rebalanceo activo.
- El presupuesto de compra se consume en orden FIFO; no hay reparto conjunto
  entre oportunidades.
- `portfolioGrossMax` y `maxSingleNamePct` existen en modelo/API, pero no son
  editables en la UI de política; `to_risk_allocator_config` usa el menor entre
  `maxPositionPct` y `maxSingleNamePct`.
- Las ventas productivas del worker AUTO no pasan hoy por
  `opening_decision`/política (deuda **G1** de ADR-054); `sell_notional_min` no
  las filtra y la allowlist de exención de protección es una deuda latente.
- El feedback existente es útil, pero no constituye todavía un aprendizaje de
  indicadores, sectores, pesos objetivo ni cartera global.
- DÍA-D (Sim Walk) funciona día a día, pero está limitado a 260 días por run,
  64 símbolos y 800 barras por símbolo; el universo point-in-time del catálogo
  es parcial (la disponibilidad sale de barras; alta/baja son aproximaciones y
  `sector_at` usa el sector actual).

La verificación de solo lectura sobre el tag confirmó además que
`exitReasonCodes` no se parsea en el modelo UI de Sim Walk y que la comparación
de políticas usa claves de métricas que no coinciden con el backend. El detalle
verificado está en el [diseño Fase 0](../engineering/diseno-cartera-auto-fase-0-2026-12-15.md).

Esta ADR no implementa la solución: fija la arquitectura que debe gobernar las
fases posteriores. La referencia `v2.88.247-beta` permanece intacta.

## Premisas invariantes

1. **Dinero exclusivamente virtual.** Todo es ledger virtual / PAPER
   (PROJECT_PREMISES §7 y §7.1). Ninguna parte de esta ADR autoriza órdenes a
   XTB ni a ningún broker real.
2. **Tres hechos distintos.** Que AUTO proponga una operación, que la
   simulación la ejecute y que una estrategia demuestre resultados
   satisfactorios son hechos separados. Ni una buena simulación ni un replay
   favorable autorizan por sí solos a declarar una estrategia o cartera
   ganadora.
3. **Separación de superficies.** AUTO operativo virtual, PAPER, DÍA-D, OOS y
   cualquier integración XTB no se confunden ni se promocionan entre sí.
4. **Workers OFF por defecto.** AUTO, Sim Walk y `PAPER_D_EXECUTE` siguen
   apagados por defecto; kill-switch y barreras SIM se mantienen.
5. **Fail-closed.** Política ilegible, dato ausente, universo/sector no
   reconstruible o riesgo no medible veta la decisión; no se inventan ceros ni
   se relajan techos.

## Decisión

### 1. Capital: referencia fija + reinversión híbrida con umbral (opt-in)

Se separan seis magnitudes que no son intercambiables:

| Magnitud | Símbolo | Definición |
| --- | --- | --- |
| Capital de referencia | `C_ref` | Capital virtual inicial de la cuenta/política. Configurable; queda bloqueado al armar la política y al encolar un run. Cambiarlo exige nueva versión de política o nuevo run. |
| Capital desplegable | `D_t` | Base de exposición bruta y de pesos máximos por valor/sector. Parte de `C_ref`; solo puede crecer con beneficios realizados netos de costes que superen el umbral. |
| Caja | `cash_t` | Líquido disponible en el libro virtual, sin contar valuaciones de posiciones. |
| Exposición bruta | `gross_t` | Suma de valores de mercado de las posiciones abiertas. |
| Riesgo comprometido | `risk_t` | Suma de pérdidas máximas previstas hasta el stop protector de las posiciones abiertas y del plan propuesto. |
| Equity | `equity_t` | `cash_t + gross_t` (valor de mercado). Se mide y reporta aparte; no sustituye a `C_ref`. |

**Regla de riesgo (fija):**

- `maxRiskPerTrade = maxRiskPerTradePct/100 * C_ref`.
- `riskBudget = riskBudgetPct/100 * C_ref`.
- Los beneficios —realizados o no realizados— **nunca** aumentan el riesgo por
  operación ni el presupuesto global de riesgo.

**Regla de despliegue híbrida (opt-in):**

- `R_t` = beneficio neto **realizado** acumulado desde T0, después de costes de
  ejecución; excluye plusvalías latentes.
- La reinversión solo se activa si `profitReinvestEnabled=true`. Si está
  desactivada (`false` por defecto), `D_t = C_ref`.
- **Semántica del umbral (decidida):** el umbral es de **activación del
  desbloqueo del beneficio realizado acumulado**, no un umbral sobre el exceso.
  Al cruzarlo se desbloquea **todo `R_t` acumulado**, no solo la parte que
  excede el umbral. Por ejemplo, con `C_ref = 100.000 €` y `R_t = 26.000 €`,
  `unlockedProfit_t = 26.000 €` y `D_t = 126.000 €` si el equity lo permite
  (no `101.000 €`).
- Umbral de activación propuesto (pendiente de aprobación expresa):
  `R_t >= 25 % de C_ref`.
- Histéresis propuesta: el estado activo se conserva mientras
  `R_t >= 20 % de C_ref` (umbral menos 5 puntos porcentuales); solo sirve para
  mantener el desbloqueo ya alcanzado, nunca para activarlo.
- Incremento máximo propuesto de `D_t`: `50 % de C_ref`.
- Evaluación al cierre diario, de forma determinista y auditable:

```text
reinvestActive_t = (
    R_t >= 0.25 * C_ref
    or (reinvestActive_(t-1) and R_t >= 0.20 * C_ref)
)
unlockedProfit_t = reinvestActive_t
    ? min(max(R_t, 0), 0.50 * C_ref)
    : 0
D_t = min(equity_t, C_ref + unlockedProfit_t)
```

- Por debajo del umbral de activación, `unlockedProfit_t = 0` y todo excedente
  de equity queda fuera de la base de despliegue; la curva de equity se reporta
  por separado.
- Si el estado se desactiva por perder el umbral, **se congela nueva
  exposición** (no se abren compras ni aumentos que superen `D_t`), pero **no se
  fuerza ninguna venta** solo por perder el umbral. Las posiciones existentes
  permanecen sujetas a sus reglas de protección y rebalanceo.
- La reinversión opt-in es una **evolución expresa** de la premisa histórica de
  capital fijo y no reinversión. Mantener `profitReinvestEnabled=false` por
  defecto conserva la política anterior; los parámetros 25 % / 5 pp / 50 %
  requieren aprobación expresa antes de Fase 1.
- Cualquier cambio de `C_ref`, umbral, histéresis o tope exige una nueva versión
  de política; un run DÍA-D congela esos valores en su hash de entrada.

### 2. Política de cartera v2 (concepto)

La política debe expresar una cartera objetivo, no solo techos. Campos
conceptuales (los nombres finales de API/DB se fijarán en Fase 1):

- **Capital y riesgo:** `referenceCapital`, `profitReinvestEnabled`,
  `profitReinvestThresholdPct` (propuesto 25), `profitReinvestHysteresisPct`
  (propuesto 5), `profitReinvestMaxIncrementPct` (propuesto 50),
  `maxRiskPerTradePct`, `riskBudgetPct`.
- **Distribución:** `targetPositions` (número deseado de valores; es un
  **objetivo, nunca una obligación** de compra ni un mínimo),
  `targetWeightPct` (peso objetivo base por posición; por defecto
  `min(maxSingleNamePct, 100 / targetPositions)`), `maxSingleNamePct`,
  `maxSectorExposurePct`, `maxOpenPositions` (techo duro),
  `minNamesTarget` (se conserva como preferencia de ranking legada; no es una
  obligación de comprar), `cashReserveMin`, `portfolioGrossMax`.
- **Correlación:** `maxPairwiseCorrelation`, `correlationLookbackDays`,
  `correlationMinObservations` y `maxCorrelationClusterExposurePct`. Definición
  técnica propuesta en el diseño §5.1: solo correlación positiva, retornos
  diarios logarítmicos de retorno total PIT, ventana de 60 sesiones terminadas
  en D, mínimo de 40 retornos coincidentes sin rellenar huecos y control de
  concentración por grupos correlacionados. Los grupos se forman por
  componentes conexas transitivas: si A-B y B-C alcanzan `>= 0.60`, A y C
  pertenecen al mismo grupo aunque su correlación directa sea inferior a
  `0.60`, y el tope agregado se aplica al grupo completo; el veto par a par por
  `> 0.80` es un control separado. Si la política exige correlación y no hay
  datos suficientes, el candidato se veta por `correlation_unmeasured`
  (fail-closed). Valores iniciales pendientes de aprobación.
- **Compras:** `buyNotionalMin`, `buyNotionalMax`, `buyNotionalDayMax`,
  `buyNotionalWeekMax`. El importe final es el menor permitido por riesgo,
  peso por valor, presupuesto, exposición bruta, reserva de caja y cupo
  temporal; la caja gastable es solo la liquidada, nunca ventas pendientes de
  D+1; si queda por debajo de `buyNotionalMin`, **se veta y no se sube
  artificialmente**.
- **Ventas:** `sellNotionalMin` y nuevo `sellNotionalMax` **solo** para ventas
  discrecionales. Las salidas de protección no están sujetas a estos mínimos ni
  máximos.
- **Rebalanceo:** banda de desviación de pesos, `minRebalanceNotional`,
  umbral mínimo de mejora esperada frente a costes (`rotationMinEdgeBps`),
  límite de rotación por jornada y coste de referencia utilizado para
  comparar. Valores por defecto a aprobar en Fase 0.

La UI debe exponer todos los campos que el servidor modela y consume, incluidos
`portfolioGrossMax`, `maxSingleNamePct` y `requireLabValidated`, y mostrar la
base de cálculo (`C_ref` o `D_t`) de cada límite.

### 3. Asignador conjunto de oportunidades (sustituye FIFO)

Cada día, en el cierre de D y antes de ejecutar en la apertura de D+1, el
asignador evalúa **todas** las oportunidades elegibles como una cartera, no una
por una:

1. Construye el snapshot: caja, posiciones a mercado, `R_t`, `equity_t`,
   `C_ref`, `D_t`, exposición bruta, riesgo comprometido, sectores PIT,
   reservas vivas y cupos.
2. Filtra oportunidades por elegibilidad, evidencia de estrategia, calidad,
   datos PIT y stop válido; registra cada descarte y su motivo.
3. Calcula para cada candidata su notional objetivo y su notional máximo
   permitido por riesgo (`riesgo permitido / distancia al stop`), peso por
   valor, sector, correlación, presupuesto, exposición bruta, caja y cupo
   temporal.
4. Reparte el presupuesto disponible de forma determinista y proporcional a
   los pesos objetivo, con topes individuales y sin order-dependence. El peso
   económico depende solo de `targetWeightPct`, `D_t` y topes de política; los
   scores de estrategias distintas no se comparan entre sí ni se traducen
   directamente en euros. La prioridad numérica solo ordena desempates y
   eliminaciones si **todas** las candidatas elegibles comparten el mismo
   contrato de normalización PIT pre-registrado y congelado (`normalizationId`,
   `normalizationVersion` y `specHash`; la coincidencia de rango o nombre no
   basta), con escala fija y dirección `higher_is_better`. Si al menos una
   candidata carece de esa normalización común, la prioridad se excluye de
   **todo** el orden, también dentro de una misma estrategia, y se usa la clave
   estable sin prioridad del diseño §7.2, registrando `priority_not_normalized`
   y `orderMode`. La aritmética es exacta en céntimos. Las candidatas que caen
   por debajo de `buyNotionalMin` se eliminan (no se reescalan al alza) y su
   presupuesto se redistribuye iterativamente hasta estabilidad. Si no hay
   oportunidades suficientes, **se compra menos y se mantiene caja**.
5. Verifica el resultado conjunto: concentración por valor/sector, correlación
   de la cartera resultante (pares y grupos correlacionados), riesgo total y
   reserva de caja. Si una compra empeora el conjunto, se elimina o reduce la
   candidata peor situada según la clave canónica vigente y se recalcula.
6. Emite un plan explicable: por cada compra, cantidad, coste estimado, riesgo,
   peso resultante y motivos; por cada veto/descarte, reason code. Nunca se
   compra solo porque haya un hueco libre.

**Disponibilidad de caja (regla de ejecución):** las ventas previstas para la
apertura de D+1 **no financian compras de esa misma apertura**. Solo es
gastable la caja ya liquidada menos `cashReserveMin` y reservas vivas; los
importes de ventas pendientes se muestran como proyección separada y no
autorizan compras hasta que exista fill de venta confirmado y el efectivo esté
realmente disponible. Una compra que dependa de caja aún no liquidada se veta
con reason code explícito.

**Orden canónico y determinismo:** el asignador decide el modo de orden una
sola vez sobre todo el conjunto elegible, antes de consolidar duplicados:
- **Modo normalizado (`orderMode=normalized`):** solo si todas las candidatas
  comparten el mismo contrato de normalización pre-registrado
  (`normalizationId`/`normalizationVersion`/`specHash`). Clave única
  `(-prioridad, strategyKey ascendente, strategyVersion ascendente,
  instrumentId ascendente, signalId ascendente)`.
- **Modo no normalizado (`orderMode=priority_not_normalized`):** si al menos una
  candidata carece de contrato común, la prioridad numérica sale de **todo** el
  orden (también dentro de una misma estrategia) y la clave única es
  `(strategyKey ascendente, strategyVersion ascendente, instrumentId
  ascendente, signalId ascendente)`.

La clave se ordena de menor a mayor: gana la menor; en duplicados del mismo
instrumento se conserva la de menor clave (nunca el score bruto) y en
eliminaciones/recortes por restricciones cae la de mayor clave. Debe existir
una prueba de aceptación que verifique que el mismo conjunto de oportunidades
recibido en distinto orden produce un plan idéntico, incluidos los casos de
estrategias con escalas incompatibles `0..1` y `0..100`, de igual rango con
distinto `specHash` y de una sola candidata sin normalización que deshabilita la
prioridad global. El contrato completo del algoritmo está en el diseño §7.2.

El asignador debe ser una función determinista y reutilizable por el worker
AUTO y por Sim Walk: misma política congelada, mismas entradas y mismo hash
producen el mismo plan.

### 4. Rebalanceo activo y rotación con costes

El gestor administra la composición de la cartera, no solo las entradas:

- **Mantener / comprar / reducir / rotar / no hacer nada** son resultados
  válidos; cada uno debe justificarse.
- La reducción por desviación de pesos requiere superar la banda de histéresis
  y el mínimo económico; las ventas parciales se permiten dentro del rango
  discrecional.
- La rotación desde una posición degradada hacia una oportunidad superior solo
  se autoriza si la mejora esperada, neta de costes de ejecución y del umbral
  `rotationMinEdgeBps`, compensa; si no compensa, se mantiene la posición.
- Se limitan las rotaciones por jornada y se conserva caja cuando ninguna
  oportunidad justifica asumir riesgo.
- Las posiciones existentes no se venden forzosamente por cambiar `D_t` o por
  una desviación menor de pesos.

### 5. Ventas: dos categorías y un gate común (cierre de G1)

Se distinguen dos categorías irreducibles:

**A. Protección o salida obligatoria**

- Stop loss, stop estructural, trailing, invalidación de tesis, cierre forzado,
  cierre de ciclo, kill/lifecycle exit y salidas equivalentes.
- Precedencia absoluta sobre compras y rebalanceo.
- Salida **completa** de la cantidad restante.
- Exenta de `sellNotionalMin`, `sellNotionalMax`, banda de rebalanceo y
  umbral de coste de rotación.
- No se convierte silenciosamente en HOLD: si una barrera operativa impide
  ejecutarla, se registra un incidente de salida bloqueada y se alerta.
- Debe seguir pasando por las barreras de seguridad, datos y venue, pero una
  salida de protección es reduce-only y no debe quedar bloqueada por congelar
  nuevas compras (kill de compras/halt durable); si un kill duro bloquea toda
  orden, el bloqueo se declara, no se oculta.

**B. Venta discrecional o de rebalanceo**

- Reducción de sobreponderación, rotación, ajuste de exposición sectorial,
  ajuste a pesos objetivo o recogida parcial de beneficios.
- Sujeta a `sellNotionalMin`, `sellNotionalMax`, banda de desviación, umbral de
  mejora frente a costes y límites de rotación.
- Si el importe calculado es inferior al mínimo, se veta/pospone; si supera el
  máximo por orden, se reduce hasta el máximo y se registra como reducción
  parcial planificada.

**Gate común:** todas las ventas —protección y discrecionales— deben atravesar
un único gate de política de cartera que clasifique la intención, aplique la
regla correspondiente y registre el motivo. Esto cierra la deuda **G1**: la
allowlist de exención de `opening_permission.py` deja de ser una deuda latente
y pasa a ser una regla efectiva en el camino productivo de ventas. Hasta su
implementación en Fase 1, la referencia sellada no cambia de comportamiento.

### 6. Aprendizaje gobernado en tres circuitos separados

| Circuito | Qué aprende | Qué produce | Límite duro |
| --- | --- | --- | --- |
| 1. Operativo | Compras, ventas, fills, costes, stops, objetivos, P&L y comportamiento de posiciones | Evidencia operativa y feedback medido | No modifica reglas ni umbrales globales |
| 2. Estratégico | Estrategias, indicadores, combinaciones, parámetros, regímenes, sectores y selección de valores | Candidatas LAB y evidencia OOS/PIT | No se autopromociona ni cambia la estrategia en evaluación |
| 3. Cartera | Distribución de capital, correlación, concentración, rotaciones, reserva de caja y riesgo global | Propuestas de política/pesos y veredicto de cartera | No altera silenciosamente la política activa |

Los tres circuitos comparten evidencias, pero **no pueden modificar
simultáneamente las reglas que se están evaluando**. El ciclo gobernado es:

1. Registrar resultados de la estrategia/política activa.
2. Construir candidatas nuevas en LAB.
3. Evaluarlas en DÍA-D con información point-in-time.
4. Compararlas con la activa.
5. Validarlas con muestras independientes.
6. Proponer promoción o rotación gobernada (con intervención humana cuando
   corresponda; `activationAllowed` sigue siendo falso).
7. Conservar la versión anterior y su trazabilidad.

El feedback existente se mantiene como señal acotada, pero no se presenta como
aprendizaje global completo. En particular:

- El mapeo histórico `OOS_SUPPORTED -> dia_d_confirmed` debe renombrarse
  conceptualmente a `dia_d_oos_supported`, conservando compatibilidad de
  lectura de eventos antiguos. `OOS_SUPPORTED` es evidencia favorable de
  replay/OOS; **no** es `PAPER_CONFIRMED`.
- La rotación de mandatos debe ser durable en persistencia (no solo
  `InMemoryMandateMutator`) y quedar auditada.
- El sistema no modifica los `LabThresholds` globales de forma silenciosa.

### 7. Veredicto de cartera separado del veredicto por estrategia

Una buena estrategia individual no equivale a una buena cartera. Se define un
veredicto de cartera propio, adicional y no intercambiable con
`strategy_verification.py`:

- **Cartera robusta:** resultados favorables y consistentes con evidencia
  independiente suficiente.
- **Cartera en observación:** resultados mixtos o deterioro incipiente.
- **Cartera no validada:** muestra insuficiente.
- **Cartera refutada:** evidencia adversa sostenida.
- **Cartera pendiente de PAPER:** replay favorable, pero sin confirmación
  operativa longitudinal.

Los criterios numéricos y umbrales exactos se detallan como **aprobados** en el
diseño §10.4 el 2026-12-15 (rentabilidad neta frente a benchmark de retorno
total, drawdown porcentual pico-a-valle, expectancy, profit factor, operaciones
cerradas computables, épocas cerradas no solapadas, consistencia entre periodos
y regímenes, muestra fuera de muestra y precedencia cerrada de
degradación/refutación). El contrato operativo define allí que la independencia
estadística es una propiedad de diseño verificable más un control conservador de
dependencia residual, no una inferencia automática por contar operaciones o
épocas: la unidad primaria de inferencia es la época cerrada no solapada
pre-anclada (como máximo una observación agregada por época; bootstrap por
bloques de época sobre las `M` posiciones planificadas, conservando huecos
`sin_muestra`), se exigen `>= 30` operaciones cerradas computables como
mínimo de actividad y `>= 12` épocas válidas con `n_eff >= 12`, y las épocas
`sin_muestra` entran en el denominador del 60 % de consistencia como no
consistentes. `refutada` prevalece sobre `en_observacion` y toda causa de
muestra o independencia insuficiente se evalúa antes como `no_validada`. El
contrato queda aprobado para la implementación futura; en todo caso, ningún
veredicto de replay autoriza dinero real ni equivale a confirmación PAPER.

### 8. Determinismo y encaje con DÍA-D

- El asignador, el gate de ventas y el rebalanceo deben ser funciones
  deterministas, sin `now()`/`random` no sembrado, y compartir el mismo contrato
  entre AUTO y Sim Walk.
- Los runs DÍA-D largos conservan **un único** `C_ref`, libro virtual,
  posiciones, caja, reservas, historial y feedback; la división interna en
  bloques es solo de ejecución y reanudación, no cuatro simulaciones anuales
  independientes.
- **Reproducibilidad de checkpoints:** cada bloque y checkpoint registra un
  `inputHash` que incluye, además de política congelada, capital, modo, T0/T1,
  costes, seed y versiones de código/esquema, el calendario y mercado, la zona
  horaria, las versiones de dependencias, la versión de los modelos de
  indicadores, los hashes de las barras históricas, el manifiesto de acciones
  corporativas y las versiones de fuentes de datos. El snapshot de datos
  utilizado se conserva inmutable por hash para que una corrección
  retrospectiva del proveedor no altere la reproducción del resultado original.
- El detalle del horizonte continuo, universo/sector PIT, costes, UI e informe
  integral se especifica en el
  [diseño funcional/técnico](../engineering/diseno-cartera-auto-fase-0-2026-12-15.md)
  y complementa [ADR-056](./056-dia-d-sim-walk.md).

## Consecuencias

- Se crea el diseño de Fase 0; **no se modifica** código, configuración, datos,
  ramas ni tags.
- ADR-054 se enmienda prospectivamente: el contrato FIFO / sin pesos objetivo
  / sin rebalanceo activo queda superado por esta ADR cuando se implemente la
  Fase 1; G1 y los campos de política ausentes en UI quedan documentados.
- ADR-056 se enmienda con el diseño de horizonte largo continuo y las
  precisiones de universo PIT/UI, manteniendo sus límites y no-goals.
- PROJECT_PREMISES incorpora §7.6 con las reglas de cartera autónoma y
  evaluación histórica integral.
- Las fases posteriores (política completa, gestión autónoma, DÍA-D histórico,
  UI/informe y aprendizaje gobernado) no deben abrirse hasta aprobar este
  diseño.

## Operación Fases 1–2 (entregable 2026-12-15)

La cartera AUTO v2 se opera **exclusivamente sobre cuentas reales de la app con
dinero y ledger virtuales** (`SimOnlyScope`); no emite órdenes a XTB ni a ningún
broker real. Workers AUTO/Sim Walk siguen **OFF por defecto**.

1. **Migración.** Aplicar Alembic hasta la head `076_pap_autonomy_state` (id
   ≤ 32 caracteres; 075 amplía `portfolio_auto_policy` con defaults
   conservadores y 076 crea `portfolio_auto_autonomy_state`). Ambas son
   idempotentes y no activan workers.
2. **Configurar política v2 por cuenta.** `PUT /api/portfolio-auto-policy`
   (cabecera `X-Account-Id`) o el panel de política. Valores recomendados de
   partida: `enabled=false`, `referenceCapital=100000`,
   `profitReinvestEnabled=false`, `targetPositions=6`,
   `maxOpenPositions=10`, `maxSingleNamePct=20`,
   `maxSectorExposurePct=40`, `maxPairwiseCorrelation=0.80`,
   `correlationLookbackDays=60`, `correlationMinObservations=40`,
   `correlationClusterThreshold=0.60`,
   `maxCorrelationClusterExposurePct=40`, `rebalanceBandPct=5`,
   `rotationMinEdgeBps=20`, `maxRotationsPerDay=2`. La respuesta `422`
   indica el campo inválido; nunca se corrige en silencio.
3. **Armar y activar.** Revisar límites y base visible (`C_ref` para riesgo;
   `D_t` para exposición/pesos) y armar la política (`enabled=true`, `actor`,
   `armedAt`). Después habilitar el worker AUTO por el canal opt-in existente
   (`AUTO_SIMULATION_WORKER_ENABLED=1` y las barreras/kill-switch vigentes).
   El worker persiste `R_t`/`D_t` diario, reservas y checkpoints; una
   incoherencia de reconciliación bloquea nuevas operaciones y queda en journal.
4. **Límites de seguridad.** `profitReinvestEnabled=false` por defecto;
   correlación no medible veta `correlation_unmeasured`; la caja de ventas
   pendientes no financia compras (`cash_pending_sale_unavailable`); las
   salidas de protección son reduce-only y exentas de mínimos/máximos; las
   ventas discrecionales sí están sujetas a límites. El tag
   `v2.88.247-beta` no se modifica.
5. **Rollback.** Poner `enabled=false` (deja de abrir y deja `D_t=C_ref`, sin
   forzar ventas; las posiciones existentes conservan protección y
   rebalanceo) y/o desactivar el worker (`AUTO_SIMULATION_WORKER_ENABLED=0`)
   o activar el kill-switch. Las migraciones 075/076 pueden quedar aplicadas:
   los defaults son inertes y no hay datos reales que revertir. No se toca el
   ledger virtual ni se reescriben journal/histórico.

## No-goals

- Implementar ahora el asignador, las ventas o el rebalanceo.
- Activar workers AUTO/Sim Walk/`PAPER_D_EXECUTE` o tocar el tag
  `v2.88.247-beta`.
- Operar con dinero real o interpretar un replay favorable como confirmación
  PAPER.
- Presentar Modo B de Sim Walk como reproducción completa del LAB optimize
  (grid search/PBO CSCV completo).
- Convertir el feedback en autoentrenamiento sin controles ni promoción
  gobernada.
