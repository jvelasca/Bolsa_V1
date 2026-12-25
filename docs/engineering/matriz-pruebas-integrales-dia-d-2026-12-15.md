# Matriz de pruebas integrales DÍA-D

- **Fecha:** 2026-12-15
- **Naturaleza:** documento de planificación y aceptación. **No modifica código, tests, migraciones, configuración, workers, datos ni el plan. No ejecuta pruebas.**
- **Base local de referencia:** `2c12e364`, árbol dirty.
- **Extiende a:** [matriz de aceptación DÍA-D](matriz-aceptacion-dia-d-2026-12-15.md).
- **Prerrequisito duro:** Gate 0 **NO SUPERADO**; PIT **BLOCKED** por ausencia de los 81 registros sectoriales históricos verificables.
- **Objetivo:** demostrar que la cadena completa funciona de datos a decisiones, operaciones, cartera, liquidaciones y resultados, incluyendo conciliación independiente y resistencia.

## 1. Reglas de estado y evidencia

Se aplican las reglas de la matriz de aceptación y del [contrato del Campaign Runner](contrato-campaign-runner-dia-d-2026-12-15.md):

- Estados de check: `PASS`, `FAIL`, `INCONCLUSIVE`, `NOT_RUN`.
- Agregación fail-closed: `FAIL > INCONCLUSIVE > NOT_RUN > PASS`; sin checks el resultado es `NOT_RUN`; `notMeasured` no vacío degrada `PASS` a `INCONCLUSIVE`.
- A nivel de gate/campaña puede existir `BLOCKED` por prerrequisito duro no cumplido (Gate 0 PIT).
- Una prueba con datos sintéticos o fixtures puede acreditar código, contabilidad, estados de UI y recuperación, pero **no** sustituye al PIT real ni demuestra rentabilidad o robustez histórica.
- Cada prueba debe registrar: prerrequisito, datos de entrada, resultado esperado, evidencia, herramienta y estado inicial.
- Toda la campaña se ejecuta en una base de validación aislada, con workers AUTO/PAPER en `OFF` y sin escribir órdenes reales, posiciones reales, política activa ni journal real.

## 2. Los ocho bloques de la cadena operativa

| Bloque | Qué debe demostrar | Pruebas principales | Cobertura existente declarada | Huecos principales |
| --- | --- | --- | --- | --- |
| 1. Datos | OHLCV, sectores PIT, ADV20, divisas, huecos y procedencia | Gate 0 PIT y preflight | `test_dia_d_sim_pit_preflight.py`, `test_dia_d_sector_pit_import.py`, `sim_walk_pit_integrity_audit.py` | Export PIT real 81/81; validación integral con datos reales |
| 2. Identidad | Instrumento, ticker, ID canónico y referencias entre capas | Gate 0 identidad | `test_instrument_identity_repository.py`, `sim_walk_identity_audit.py` | Correspondencia completa end-to-end con run real |
| 3. Estrategia | Selección, indicadores y señales sin lookahead | Competencia, ranking y causalidad | `test_dia_d_sim_lab_pool.py`, `test_dia_d_sim_lab_score.py`, `test_dia_d_sim_mode_b_s51.py`, `test_dia_d_sim_value_run.py` | `sim_walk_strategy_competition_audit.py`; causalidad de motor con `--pack` |
| 4. Decisiones | Entradas, salidas, vetos y prioridades | Matriz de decisiones y vetos | Tests de `opening_permission.py`, `portfolio_sell_gate.py`, worker | Escenarios integrales de cartera/política en un run completo |
| 5. Ejecución | Órdenes virtuales, fills, parciales, diferimientos y gaps | Ejecución D+1, costes, gaps | Tests de motor `run_mode_a`/`run_mode_b`, `test_dia_d_sim_run_worker.py` | Pruebas integrales de fills parciales y diferidos en worker real |
| 6. Cartera | Capital, exposición, correlación, límites y rebalanceo | Cartera y límites | Tests de `portfolio_auto_v2_fases_1_2.py`, módulos de cartera | Escenarios integrales de cartera con política congelada |
| 7. Contabilidad | Comisiones, spread, slippage, caja, P&L y conciliación | Reconciliación independiente | Tests unitarios de costes/motor | `sim_walk_accounting_reconciliation.py`; cálculo independiente sin importar producción |
| 8. Persistencia | Journal, checkpoints, reinicios, leases y recuperación | Resistencia e idempotencia | `test_dia_d_sim_run_repository_fencing.py`, `test_dia_d_sim_run_worker.py` | `sim_walk_run_lifecycle_audit.py`; pruebas PG reales de caída/reinicio |

## 3. Matriz ampliada por bloques

Las pruebas de Gate 0 (`G0-PIT-*`), Gate 1 (`G1-ACC-*`), Gate 2 (`G2-LIFE-*`) y Gate 3 (`G3-STR-*`) de la [matriz de aceptación](matriz-aceptacion-dia-d-2026-12-15.md) siguen vigentes. Esta sección añade las pruebas operativas integrales que faltaban y mantiene las referencias a escenarios ya definidos.

### 3.1 Bloque 1 — Datos

| ID | Escenario | Resultado esperado | Evidencia | Herramienta / base | Estado inicial |
| --- | --- | --- | --- | --- | --- |
| OPS-DAT-01 | Export PIT completo del universo exacto | 81/81 instrumentos con observación sectorial `as_of <= D`, procedencia completa y sin conflictos | Informe PIT con cobertura por instrumento | Importador + preflight + `sim_walk_pit_integrity_audit.py` | `NOT_RUN` — `BLOCKED` (Gate 0) |
| OPS-DAT-02 | Sector ausente o posterior a D | Falla cerrado; no se completa con sector actual ni con dato futuro | Motivo `sector_missing` / `sector_after_t0` | Preflight + worker | `NOT_RUN` |
| OPS-DAT-03 | Procedencia incompleta o backdating | Rechazo del lote o instrumento con motivo explícito | Rechazos por fila | Importador / preflight | `NOT_RUN` |
| OPS-DAT-04 | ADV20 insuficiente o volumen inválido | Se declara insuficiencia; no se rellena con valor por defecto | `validSessions < 20`, liquidez nula | `compute_ohlcv_liquidity_context`, auditor PIT | `NOT_RUN` |
| OPS-DAT-05 | Divisas mixtas o divisa desconocida | Rechazo según contrato; sin inferir divisa del navegador | Gap `currency_mixed` o `currency_unknown` | Preflight, worker y auditor | `NOT_RUN` |
| OPS-DAT-06 | Huecos de OHLCV en el periodo | Huecos declarados; no se interpola ni inventa precio | Manifiesto de barras y lista de huecos | Auditor de datos y worker | `NOT_RUN` |
| OPS-DAT-07 | Datos incompletos en una sesión | La sesión no opera con datos inválidos; declara el motivo | Motivo de skip/veto y saldo sin cambios | Simulación determinista + tests | `NOT_RUN` |
| OPS-DAT-08 | Mutación de datos futuros | Resultado histórico, ranking y curva invariantes | Hashes antes/después | `sim_walk_causality_audit.py` con `--pack` | `NOT_RUN` |

### 3.2 Bloque 2 — Identidad

| ID | Escenario | Resultado esperado | Evidencia | Herramienta / base | Estado inicial |
| --- | --- | --- | --- | --- | --- |
| OPS-ID-01 | Ticker en mayúsculas/minúsculas y ObjectId en minúsculas | Resolución a una única identidad canónica; sin duplicados | Mapa clave lógica → `instrument_id` | `resolve_canonical_instruments`, `test_instrument_identity_repository.py` | `PASS` limitado a los 81 instrumentos examinados en Gate 0; no acredita capas operativas |
| OPS-ID-02 | Ticker inexistente, ambiguo o colisión ticker-ID | Falla cerrado; nunca se asigna otro valor | Motivo de rechazo y referencias | Auditor de identidad | `NOT_RUN` |
| OPS-ID-03 | Correspondencia entre OHLCV, sector PIT, trials, propuestas, bindings, fills y evidencias | El mismo instrumento tiene la misma identidad canónica en todas las capas | Informe cruzado por instrumento | `sim_walk_identity_audit.py` | `NOT_RUN` |

### 3.3 Bloque 3 — Estrategia

| ID | Escenario | Resultado esperado | Evidencia | Herramienta / base | Estado inicial |
| --- | --- | --- | --- | --- | --- |
| OPS-STR-01 | Pool competitivo Mode B con cinco candidatos PIT | Top-K respetado; candidatos trazables; selección PIT semanal | Pool, ranking, selección por semana | Tests de lab pool/score/Mode B; auditor de competencia (pendiente) | `NOT_RUN` |
| OPS-STR-02 | Pool singleton o vacío | Se declara `lab_pool_singleton_no_competition` o fallo cerrado; no se presenta como validación walk-forward competitiva | Gaps declarados y fuente del pool | Tests de pool + auditor | `NOT_RUN` |
| OPS-STR-03 | Candidatos inválidos o empate | Rechazo/omisión con motivo o orden determinista declarado | Traza y orden reproducible | Tests de parseo/orden | `NOT_RUN` |
| OPS-STR-04 | Cambio de ranking al avanzar una semana | La reselección usa exclusivamente información `<= D` | Ranking por fecha | Test de reselección + causalidad | `NOT_RUN` |
| OPS-STR-05 | Mode A con estrategia congelada | Identidad y política congeladas, etiqueta hindsight correcta; no se presenta como walk-forward | Identidad y artefacto | E2E real (Gate 5) | `NOT_RUN` |
| OPS-STR-06 | Mode B con worker real sin inyecciones | Sin `preset`, `executables`, `barsBySymbol` ni `labCandidates` inyectados por cliente | Payload capturado y logs | E2E real (Gate 5) | `NOT_RUN` |
| OPS-STR-07 | Comparación de estrategias | Mismo universo, periodo, benchmark y costes congelados; walk-forward sin fuga; veredicto preregistrado | Informe de estudio y hashes | Protocolo de comparación + runner | `NOT_RUN` |

### 3.4 Bloque 4 — Decisiones

| ID | Escenario | Resultado esperado | Evidencia | Herramienta / base | Estado inicial |
| --- | --- | --- | --- | --- | --- |
| OPS-DEC-01 | Entrada válida | Decisión aprobada, orden virtual creada y trazable | Decisión, motivo, cupo y orden | Tests de worker/motor | `NOT_RUN` |
| OPS-DEC-02 | Entrada rechazada por liquidez | Sin orden ni cambio de caja; motivo explícito | `vetoReasonCodes` y saldos | Tests de liquidez/worker | `NOT_RUN` |
| OPS-DEC-03 | Entrada rechazada por falta de sector PIT | Falla cerrado; no usa sector actual ni dato futuro | Motivo PIT y evidencia | Tests PIT del worker | `NOT_RUN` |
| OPS-DEC-04 | Capital insuficiente | Sin sobrepasar caja/capital; motivo declarado | Saldos antes/después y decisión | Tests de capital/riesgo | `NOT_RUN` |
| OPS-DEC-05 | Exposición máxima alcanzada | No se abre o aumenta exposición; el límite se respeta | Exposición bruta y veto | Tests de cartera/riesgo | `NOT_RUN` |
| OPS-DEC-06 | Correlación excesiva | Veto o ajuste según política congelada; declarado | Matriz de correlación y motivo | Tests de correlación | `NOT_RUN` |
| OPS-DEC-07 | Señal duplicada | No se duplica orden, posición ni apunte | Decisión única y hashes | Test de idempotencia | `NOT_RUN` |
| OPS-DEC-08 | Prioridades entre varias señales | Orden determinista y cupos/presupuesto repartidos según política | Ranking y asignación | Tests de presupuesto/cupos | `NOT_RUN` |
| OPS-DEC-09 | Datos incompletos en la decisión | Se rechaza o pospone la operación con motivo; no se inventa dato | Registro de veto/skip | Simulación determinista | `NOT_RUN` |

### 3.5 Bloque 5 — Ejecución

| ID | Escenario | Resultado esperado | Evidencia | Herramienta / base | Estado inicial |
| --- | --- | --- | --- | --- | --- |
| OPS-EXE-01 | Decisión en cierre D y fill en apertura D+1 | La decisión no se contabiliza como fill en D; fill con fecha D+1 | `decisionDay`, `fillDay`, precio de apertura | Test de reloj PIT / worker | `NOT_RUN` |
| OPS-EXE-02 | Gap de apertura | El precio respeta la política de gaps declarada, sin ocultarlo | Barra de apertura y precio de fill | Test de gap | `NOT_RUN` |
| OPS-EXE-03 | Fill parcial | Cantidad ejecutada, remanente y estado coherentes; sin duplicar orden | Orden antes/después y fill | Tests de ejecución | `NOT_RUN` |
| OPS-EXE-04 | Fill diferido o no ejecutado | Se mantiene pendiente o se cancela según contrato; sin caja fantasma | `queuedFills`, estado y caja | Tests de worker/motor | `NOT_RUN` |
| OPS-EXE-05 | Spread, slippage y comisión | Se aplican exactamente una vez y quedan visibles por fill | Desglose de costes por fill | Tests de costes + reconciliador | `NOT_RUN` |
| OPS-EXE-06 | Venta de protección | Se ejecuta según política de protección y no queda bloqueada por límites ordinarios de nuevas operaciones | Decisión, motivo y fill | Tests de salida de protección | `NOT_RUN` |
| OPS-EXE-07 | Venta discrecional | Respeta gate y límites correspondientes | Motivo de decisión y estado | Tests de `portfolio_sell_gate` / `sell_gate` | `NOT_RUN` |
| OPS-EXE-08 | Venta parcial | Cantidad restante y base de coste coherentes; P&L realizado consistente | Posición antes/después y P&L | Test de posición + reconciliador | `NOT_RUN` |
| OPS-EXE-09 | Venta bloqueada por condición de seguridad | No se fuerza la venta; motivo y estado de seguridad declarados | Registro de bloqueo y saldos | Tests de gate de venta | `NOT_RUN` |
| OPS-EXE-10 | Posición abierta sin valoración disponible | No se inventa precio ni P&L; hueco declarado | `marks` nulos y gap | Test de mark faltante + reconciliador | `NOT_RUN` |

### 3.6 Bloque 6 — Cartera

| ID | Escenario | Resultado esperado | Evidencia | Herramienta / base | Estado inicial |
| --- | --- | --- | --- | --- | --- |
| OPS-PORT-01 | Capital de referencia y presupuesto | Los límites se calculan sobre el capital/política congelada; sin reinversión no autorizada | Configuración congelada y cálculos | Tests de política/capital | `NOT_RUN` |
| OPS-PORT-02 | Límite de exposición bruta y por nombre | Ninguna decisión supera los límites; el exceso heredado se declara | Exposición por día y motivo | Tests de cartera | `NOT_RUN` |
| OPS-PORT-03 | Correlación y concentración | Se aplican los límites de correlación/sector/valor con datos PIT | Matriz y vetos | Tests de correlación/cartera | `NOT_RUN` |
| OPS-PORT-04 | Rebalanceo/rotación | Cambios de pesos trazables y sujetos a costes y política; sin ventas no autorizadas | Órdenes, motivos y costes | Tests de rebalanceo | `NOT_RUN` |
| OPS-PORT-05 | Separación protección vs discrecional | Una salida de protección no queda bloqueada por límites de nuevas operaciones; una discrecional sí respeta su gate | Decisión y motivo por tipo de salida | Tests de `portfolio_sell_gate` y `opening_permission` | `NOT_RUN` |
| OPS-PORT-06 | Cuenta aislada | La cartera de una cuenta no mezcla posiciones, política ni resultados de otra | Estado por cuenta | Tests de aislamiento de cuenta | `NOT_RUN` |

### 3.7 Bloque 7 — Contabilidad

| ID | Escenario | Resultado esperado | Evidencia | Herramienta / base | Estado inicial |
| --- | --- | --- | --- | --- | --- |
| OPS-ACC-01 | Sin señales | Cero operaciones y motivo declarado; no silencio | Curva y notas de skip/veto | Simulación determinista | `NOT_RUN` |
| OPS-ACC-02 | Reconciliación diaria independiente | `Equity_t = Cash_t + MarketValue(Positions_t)` dentro de tolerancia declarada, calculado por código de referencia que no comparte funciones de contabilidad del motor | Informe diario de diferencias | `sim_walk_accounting_reconciliation.py` (pendiente) + test independiente | `NOT_RUN` |
| OPS-ACC-03 | P&L total y por movimiento | `P&L = Equity_final - Equity_inicial` coherente con caja, cantidades, precios, costes y liquidaciones | Reconciliación por movimiento | Reconciliador independiente | `NOT_RUN` |
| OPS-ACC-04 | P&L realizado vs no realizado | Se separan operaciones cerradas y posiciones abiertas valoradas a mercado | Lista de round-trips y posición final | Test de métricas/artefacto | `NOT_RUN` |
| OPS-ACC-05 | Costes aplicados una vez | Comisión, spread y slippage descuentan caja y P&L exactamente una vez | Movimiento de caja y asiento de ledger | Tests de costes + reconciliador | `NOT_RUN` |
| OPS-ACC-06 | Venta parcial y base de coste | Remanente y coste de adquisición correctos; P&L realizado consistente | Posición antes/después y P&L | Test de posición + reconciliador | `NOT_RUN` |
| OPS-ACC-07 | Posición abierta al final | Se valora a mercado si hay precio válido, pero no se presenta como operación cerrada | Posición final y round-trips cerrados | Test de métricas/artefacto | `NOT_RUN` |
| OPS-ACC-08 | Sin precio de valoración | No se inventa valor ni P&L; hueco declarado y campos nulos | Campos nulos y gap | Test de mark faltante + reconciliador | `NOT_RUN` |
| OPS-ACC-09 | Liquidaciones | Las liquidaciones se reflejan en caja/posiciones según política y sin duplicar asientos | Movimientos de liquidación y saldos | Tests de liquidación + reconciliador | `NOT_RUN` |
| OPS-ACC-10 | Ledger duplicado | Ningún fill, operación o apunte aparece dos veces tras reintento o reanudación | Conteos y hashes de ledger | Test de idempotencia | `NOT_RUN` |

### 3.8 Bloque 8 — Persistencia

| ID | Escenario | Resultado esperado | Evidencia | Herramienta / base | Estado inicial |
| --- | --- | --- | --- | --- | --- |
| OPS-PER-01 | Dos peticiones simultáneas para el mismo ámbito | Un run no se ejecuta dos veces; la segunda no crea otro activo | Un run activo y respuesta `created=false` o rechazo | Test API/repositorio + `sim_walk_run_lifecycle_audit.py` (pendiente) | `NOT_RUN` |
| OPS-PER-02 | Dos workers compitiendo por el mismo run | Solo uno obtiene lease/attempt | Un único ganador | Test de `claim_next` concurrente | `NOT_RUN` |
| OPS-PER-03 | Expiración de lease durante ejecución | El worker sin lease no persiste progreso ni cierre terminal | Progreso tardío rechazado | Test de fencing por `attempt` | `NOT_RUN` |
| OPS-PER-04 | Reinicio tras persistir un día | Reanudación idempotente; no duplica fills ni apuntes | Estado restaurado exactamente | Test de recuperación/repositorio | `NOT_RUN` |
| OPS-PER-05 | Reinicio entre resultado y cierre del run | Cierre terminal coherente; sin run colgado inconsistente | Resultado terminal una sola vez | Test de worker/repositorio | `NOT_RUN` |
| OPS-PER-06 | Cancelación durante el cálculo de una sesión | Cancelación cooperativa entre días; no se marca `completed` | Estado `cancelled` y resultado abortado | Test de `should_abort`/worker | `NOT_RUN` |
| OPS-PER-07 | Cancelación justo antes de marcar `completed` | Un run cancelado no aparece como completado | Estado terminal único | Test de carrera de cierre | `NOT_RUN` |
| OPS-PER-08 | Fallo de PostgreSQL durante escritura de progreso | El run falla o queda recuperable; sin estado parcial silencioso | Error registrado y lease/intento coherente | Test de error de persistencia | `NOT_RUN` |
| OPS-PER-09 | Pérdida de conexión durante persistencia del progreso | No hay avance no persistido ni duplicación al reconectar | Progreso y lease consistentes | Test de fallo de conexión/reintento | `NOT_RUN` |
| OPS-PER-10 | Repetición de una petición de creación | Idempotente; no se crean runs ni reservas duplicadas | Respuesta y conteo de runs | Test de idempotencia API/repositorio | `NOT_RUN` |
| OPS-PER-11 | Progreso monótono y `usedTradingDays` | El progreso nunca retrocede y coincide con los días persistidos | Histórico de progreso y curva | Test de repositorio/fencing | `NOT_RUN` |
| OPS-PER-12 | Polling UI durante run activo | El estado se refresca sin duplicar ni ocultar información | Datos mostrados y red | Test UI + E2E mock; E2E real en Gate 5 | `NOT_RUN` |

Invariantes de aceptación del bloque de persistencia:

- Un run no se ejecuta dos veces simultáneamente.
- Las reservas son idempotentes.
- El progreso nunca retrocede.
- `usedTradingDays` coincide con los días realmente persistidos.
- Un run cancelado no aparece como completado.
- Un run completado tiene resultado terminal coherente.
- Ningún reinicio duplica fills, operaciones o apuntes contables.

## 4. Grupos obligatorios de pruebas

### 4.1 Grupo A — Operaciones de entrada

| Escenario | Condición de entrada | Resultado esperado | Referencia |
| --- | --- | --- | --- |
| Entrada válida | Señal aprobada con datos PIT, liquidez, capital y límites suficientes | Orden virtual, fill diferido según reloj PIT y posición coherentes; trazabilidad completa | OPS-DEC-01, OPS-EXE-01 |
| Entrada rechazada por liquidez | ADV20 insuficiente o volumen inválido | Sin orden ni cambio de caja; motivo de liquidez explícito | OPS-DEC-02, OPS-DAT-04 |
| Entrada rechazada por falta de sector PIT | Sector ausente, sin procedencia o posterior a D | Falla cerrado; no se usa sector actual ni futuro | OPS-DEC-03, G0-PIT-02/03/04 |
| Capital insuficiente | Caja/presupuesto menor que el importe requerido | Sin sobrepasar capital; motivo declarado | OPS-DEC-04 |
| Exposición máxima alcanzada | Exposición bruta o por nombre en el límite | No se abre ni aumenta; motivo de límite | OPS-DEC-05, OPS-PORT-02 |
| Correlación excesiva | Correlación con posiciones existentes por encima de política | Veto o ajuste según política congelada; motivo | OPS-DEC-06, OPS-PORT-03 |
| Señal duplicada | Misma señal recibida o reintentada | No se duplica orden, posición ni apunte | OPS-DEC-07, OPS-PER-10 |
| Datos incompletos | OHLCV, divisa, mark o dato requerido ausente | No se opera con datos inválidos; motivo y saldo sin cambios | OPS-DAT-07, OPS-DEC-09 |

### 4.2 Grupo B — Operaciones de salida

| Escenario | Condición de entrada | Resultado esperado | Referencia |
| --- | --- | --- | --- |
| Salida de protección | Posición abierta con condición de protección activada | Se ejecuta según política de protección; no queda bloqueada por límites ordinarios de nuevas operaciones | OPS-EXE-06, OPS-PORT-05 |
| Salida discrecional | Condición discrecional y gate de venta aplicable | Se permite o bloquea según gate y límites declarados; motivo explícito | OPS-EXE-07, OPS-PORT-05 |
| Salida parcial | Cantidad a vender menor que la posición | Remanente y base de coste correctos; P&L realizado consistente | OPS-EXE-08, OPS-ACC-06 |
| Salida diferida | Decisión de venta que no se ejecuta en D | Se mantiene pendiente/ejecuta en D+1 según contrato; sin caja fantasma | OPS-EXE-04 |
| Posición abierta sin valoración disponible | Falta mark válido para una posición | No se inventa valor ni P&L; hueco declarado | OPS-EXE-10, OPS-ACC-08 |
| Venta bloqueada por condición de seguridad | Gate o control de seguridad impide la venta | Venta no ejecutada; motivo y estado declarados; sin forzar la operación | OPS-EXE-09 |

Criterio adicional obligatorio: debe comprobarse explícitamente que una **salida de protección** no quede bloqueada por los límites ordinarios de nuevas operaciones, de acuerdo con la política definida, y que esa excepción no se extienda a una venta discrecional.

### 4.3 Grupo C — Contabilidad independiente

La reconciliación no puede aceptar como verdad el P&L calculado por el propio simulador. El cálculo de referencia debe implementarse en tests o script independiente **sin importar las funciones de contabilidad del motor**.

Identidades mínimas a verificar por día y por movimiento:

```text
Equity_t = Cash_t + MarketValue(Positions_t)
P&L = Equity_final - Equity_inicial
```

Y, por movimiento o agregado según política:

- caja inicial + movimientos de caja = caja final;
- variación de cantidad = compras - ventas - ventas parciales;
- precio de ejecución conforme a la política de gaps;
- costes (comisión, spread, slippage) aplicados exactamente una vez;
- P&L realizado de operaciones cerradas separado de P&L no realizado de posiciones abiertas;
- posiciones abiertas valoradas a mercado cuando exista precio válido; si falta, hueco declarado;
- liquidaciones reflejadas sin duplicación de asientos;
- tolerancia numérica declarada y aprobada antes de la prueba (por diferencia de redondeo o precisión decimal);
- ninguna diferencia no explicada dentro de tolerancia.

Pruebas específicas:

| ID | Comprobación | Criterio |
| --- | --- | --- |
| ACCT-IND-01 | Independencia del cálculo | El código de referencia no importa ni reutiliza funciones de contabilidad de producción; se verifica por revisión de imports/estructura |
| ACCT-IND-02 | Cuadre diario | Diferencia `Equity - (Cash + MarketValue)` dentro de tolerancia en todos los días con datos completos |
| ACCT-IND-03 | Cuadre de caja | Cada movimiento de caja asociado a fill/liquidación coincide con la reconstrucción independiente |
| ACCT-IND-04 | Cuadre de P&L | `P&L` total coincide con suma de P&L realizado, no realizado y costes según política |
| ACCT-IND-05 | Costes | Comisión, spread y slippage aparecen una sola vez y en la misma magnitud en caja y P&L |
| ACCT-IND-06 | Venta parcial | Base de coste del remanente y P&L realizado coinciden con la referencia |
| ACCT-IND-07 | Posiciones abiertas | No se incluyen como operaciones cerradas; su P&L no realizado se informa separado |
| ACCT-IND-08 | Mark faltante | No se genera equity/P&L inventado; el hueco queda declarado |
| ACCT-IND-09 | Duplicados | No existen fills, operaciones ni asientos duplicados |
| ACCT-IND-10 | Reproducibilidad | Dos ejecuciones con mismas entradas producen el mismo informe normalizado |

### 4.4 Grupo D — Resistencia y recuperación

| ID | Escenario | Invariante exigida | Evidencia | Estado inicial |
| --- | --- | --- | --- | --- |
| RES-01 | Caída de PostgreSQL durante una ejecución | El run falla o queda recuperable; no hay estado parcial silencioso; lease/intento consistente | Error, estado y lease | `NOT_RUN` |
| RES-02 | Reinicio del worker | Reanudación idempotente; no duplica fills, operaciones ni apuntes | Estado restaurado y conteos | `NOT_RUN` |
| RES-03 | Dos workers intentando procesar el mismo trabajo | Solo un worker obtiene lease/attempt; el otro no persiste | Ganador único y fencing | `NOT_RUN` |
| RES-04 | Cancelación durante una sesión | Cancelación cooperativa; estado `cancelled`; no se marca `completed` | Estado y resultado abortado | `NOT_RUN` |
| RES-05 | Reanudación después de una interrupción | Progreso y curva continúan desde el último día persistido sin duplicar ni retroceder | `usedTradingDays` y curva | `NOT_RUN` |
| RES-06 | Pérdida de conexión durante persistencia del progreso | No se pierde ni duplica progreso; al reconectar el estado es coherente | Progreso antes/después | `NOT_RUN` |
| RES-07 | Repetición de una petición de creación | No se crean runs, reservas ni operaciones duplicadas | Respuesta y conteo | `NOT_RUN` |
| RES-08 | Expiración de lease | El worker sin lease no persiste progreso ni cierre terminal | Intento/progreso rechazado | `NOT_RUN` |
| RES-09 | Cancelación justo antes del cierre | No existe run cancelado presentado como completado | Estado terminal único | `NOT_RUN` |

Criterio de cierre del grupo: el resultado debe ser **idempotente**; reanudar o repetir una operación no puede duplicar compras, ventas ni asientos contables.

## 5. Mapeo de cobertura existente y huecos

### 5.1 Pruebas y scripts existentes

| Recurso | Cobertura actual | Límite declarado |
| --- | --- | --- |
| `packages/py/application/tests/test_dia_d_sim_pit_preflight.py` | Universo, sector ausente, 19 sesiones, divisa, observación posterior a t0 y procedencia | Fixtures; no acredita PIT real |
| `packages/py/application/tests/test_dia_d_sector_pit_import.py` | Lote válido, rechazos, duplicado/conflicto y bloqueo de lote | Fixtures; no sustituye export real |
| `packages/py/infrastructure/tests/test_instrument_identity_repository.py` | Resolución de ObjectId/ticker, ausencia/ambigüedad | No acredita correspondencia completa entre capas |
| `packages/py/application/tests/test_dia_d_sim_lab_pool.py` | Top-K, skips, fallback singleton, honestidad y fuente | No es competencia real con datos PIT |
| `packages/py/application/tests/test_dia_d_sim_lab_score.py` y `test_dia_d_sim_mode_b_s51.py` | Score PIT, lookahead, rebind semanal y feedback | No sustituye auditoría de competencia |
| `apps/api-python/tests/test_dia_d_sim_run_worker.py` | PIT congelado, fencing, cancelación, watcher, heartbeat y cierre | Fixtures/mocks; E2E real bloqueado |
| `apps/api-python/tests/test_dia_d_sim_value_run.py` | Mode A/B con trials, identidad durable y fallback singleton | No acredita worker real sin inyecciones |
| `packages/py/infrastructure/tests/test_dia_d_sim_run_repository_fencing.py` | Progreso/heartbeat/cierre con intento y progreso terminal atómico | Falta prueba de caída/reinicio PG real |
| `packages/py/application/tests/test_portfolio_auto_v2_fases_1_2.py` | Política y módulos de cartera de la rama local | No es campaña integral con run real |
| `apps/api-python/scripts/sim_walk_pit_integrity_audit.py` | Auditoría PIT de solo lectura | Requiere datos; con PIT incompleto no puede dar PASS real |
| `apps/api-python/scripts/sim_walk_identity_audit.py` | Auditoría de identidad de solo lectura | PASS limitado a 81 instrumentos examinados |
| `apps/api-python/scripts/sim_walk_causality_audit.py` | Auditoría de causalidad e invariancia | Motor solo con `--pack`; estado actual `NOT_RUN` en DB y `--pack` |

### 5.2 Scripts pendientes de implementación (declarados como huecos)

Los siguientes scripts aparecen en la matriz de aceptación como necesarios, pero **no existen todavía** en la base local:

- `sim_walk_accounting_reconciliation.py`: reconstrucción independiente de caja, posiciones, fills, equity y P&L.
- `sim_walk_artifact_integrity.py`: hashes, manifiestos y reproducibilidad de artefactos.
- `sim_walk_run_lifecycle_audit.py`: estados terminales, leases, heartbeats, `attempt`, progreso y cancelaciones.
- `sim_walk_strategy_competition_audit.py`: tamaño del pool, top-K, candidatos, empates, ranking PIT y fuentes.
- `sim_walk_side_effects_audit.py`: ausencia de cambios en operativa real, política activa, órdenes, posiciones y journal real.

Ninguno de estos huecos puede declararse cubierto por los tests unitarios existentes.

### 5.3 Estado inicial de los gates

| Gate | Estado de partida | Condición para superarlo |
| --- | --- | --- |
| Gate 0 — PIT, identidad y causalidad | `BLOCKED` (PIT), identidad con PASS limitado, causalidad `NOT_RUN` | Export PIT verificable 81/81, preflight del universo exacto y auditorías en verde real |
| Gate 1 — Contabilidad | `NOT_RUN` | Reconciliación independiente y pruebas de ejecución/cartera completas |
| Gate 2 — Persistencia | `NOT_RUN` | Pruebas de concurrencia, reinicio, cancelación e idempotencia en entorno aislado |
| Gate 3 — Estrategia | `NOT_RUN` | Competencia y selección PIT verificadas sin inyecciones |
| Gate 4 — UI/E2E | `NOT_RUN` | Batería de la especificación UI y pruebas E2E |
| Gate 5 — E2E real | `NOT_RUN` (bloqueado) | Gate 0 PASS, worker real aislado y datos PIT reales |

## 6. Golden tests y separación sintético/real

- Los **golden tests** comparan artefactos normalizados contra resultados esperados versionados; un cambio de formato no puede ocultar un cambio de semántica.
- Los fixtures sintéticos pueden acreditar comportamiento del código, estados de UI, cálculos contables y recuperación.
- Un test sintético no puede marcar Gate 0, ni acreditar rentabilidad o robustez histórica, ni sustituir el E2E con datos PIT reales.
- Todo resultado debe indicar `profile` (`synthetic` o `real`) y la limitación correspondiente.
- Un test omitido, bloqueado o no ejecutado no suma como superado; se agrega como `NOT_RUN`, `INCONCLUSIVE` o `BLOCKED` según corresponda.

## 7. Criterios de cierre del Plan B

El Plan B se considera cerrado solo cuando:

1. Gate 0 sea `PASS` con el export PIT real del universo exacto (81/81) y preflight del universo exacto.
2. Los ocho bloques tengan evidencia ejecutada en perfil `real` sobre entorno aislado, sin inyecciones.
3. La reconciliación contable independiente cuadre dentro de la tolerancia declarada en todos los días y movimientos.
4. Las pruebas de resistencia e idempotencia sean `PASS` con PostgreSQL real y workers reales aislados.
5. No exista ningún check obligatorio `FAIL`, `INCONCLUSIVE`, `NOT_RUN` o `BLOCKED`.
6. El dictamen final sea reproducible mediante el Campaign Runner y quede archivado con hashes y límites declarados.

Mientras Gate 0 permanezca bloqueado, este plan solo puede prepararse y automatizarse con datos sintéticos aislados; no puede declararse aceptada la operativa real.
