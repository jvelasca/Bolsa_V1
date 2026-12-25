# Matriz de aceptación DÍA-D por valor y auditoría UI

- **Fecha:** 2026-12-15
- **Naturaleza:** documento de planificación y verificación. No implementa cambios de producto, no ejecuta pruebas y no modifica el plan, los controles de seguridad, los workers ni la PR #132.
- **Alcance:** DÍA-D por valor (`/api/dia-d-sim/runs`, `ValueDiaDSimulator`, Sim Walk Modo A/Mode B), preflight PIT, reconciliación contable, recuperación y evidencia exportable.

## 1. Línea base y estado de cierre

La referencia local para este documento es la rama `feat/dia-d-por-valor-simulador` en `2c12e364c38ab34d1fbb1ca2896fa4f25f09f8a0`, con cambios locales sin acreditar en la PR, incluidas las migraciones `077`–`078`, el importador PIT de sector y el preflight. La revisión externa previa indicó como último SHA publicado en la PR #132 `41532bd1d48a99bd4ac3d5a82ebadc8826f12094`; no debe asumirse que el código publicado contiene las correcciones locales posteriores.

Se mantiene establecida la siguiente separación de aceptación:

| Frente | Estado de partida | Condición |
| --- | --- | --- |
| Técnico | PASS condicionado | Exclusivamente a ejecutar `lint-imports` en Linux/CI y archivar la evidencia. |
| Datos PIT | BLOQUEADO | Hasta disponer del export externo verificable y superar el preflight del universo exacto. |
| #132 funcional | NO APROBADA | Hasta completar Mode B y Mode A con el worker real, sin inyecciones, y verificar sus resultados. |
| Workers AUTO/PAPER | Sin cambios | No se activan ni se modifican en esta campaña. |
| Merge / activación | No autorizados | Ninguna prueba o PASS parcial implica autorización de merge o de dinero real. |

Órdenes de desbloqueo fijado:

1. Datos PIT y preflight.
2. Ejecución contable y recuperación (gates internos de producto).
3. Estrategia Mode A/Mode B.
4. E2E de aceptación con worker real y datos PIT reales, sin inyecciones.
5. `lint-imports` como gate técnico independiente; no bloquea ni sustituye la aceptación funcional.

## 2. Reglas de decisión de la matriz

Cada comprobación debe registrarse con uno de cuatro estados:

- **PASS:** se ejecutó en las condiciones exigidas, produjo la evidencia completa y cumplió el resultado esperado.
- **FAIL:** se ejecutó y violó una condición exigida.
- **INCONCLUSIVE:** se ejecutó, pero la evidencia, la cobertura o el entorno son insuficientes (mocks con datos fabricados, worker ausente, procedencia incompleta, resultado parcial).
- **NOT_RUN:** no se ejecutó o su prerrequisito no se ha cumplido.

Regla de agregación de un gate o informe:

1. Si alguna comprobación obligatoria es `FAIL`, el gate es `FAIL`.
2. Si no hay `FAIL` pero alguna es `INCONCLUSIVE`, el gate es `INCONCLUSIVE`.
3. Si no hay `FAIL` ni `INCONCLUSIVE` pero alguna es `NOT_RUN`, el gate es `NOT_RUN`.
4. Solo es `PASS` si todas las comprobaciones obligatorias son `PASS`.

No se admite un `PASS` global si existen comprobaciones `INCONCLUSIVE` o `NOT_RUN`. Un resultado de test unitario con fixtures no acredita la operativa real; un E2E mock no acredita la correspondencia con el worker real.

Los informes distinguen siempre:

- run, cuenta, universo, fechas D y fin;
- SHA/versión del código y del paquete;
- hash de entradas y versión de esquema;
- estrategia y política congeladas;
- fuente y cobertura de datos PIT;
- comprobación ejecutada, resultado y evidencia;
- incidencias y campos no medidos.

Toda la campaña se ejecuta en entorno aislado con datos virtuales. Ninguna auditoría ni prueba puede escribir órdenes reales, posiciones reales, política activa ni activar workers AUTO/PAPER.

## 3. Matriz por gates

### Gate 0 — Integridad de datos PIT y preflight

Prerrequisito de todo lo demás. El estado de partida del gate es **BLOQUEADO** hasta recibir el export externo verificable. El importador existente (`apps/api-python/scripts/dia_d_sector_pit_import.py`) debe validarse en `--dry-run` antes de cualquier aplicación controlada; los scripts de auditoría son de solo lectura y no deben ejecutar migraciones automáticas.

**Actualización 2026-12-16 (solo documental):** el cierre técnico de la captura sectorial PIT —restricción única `(instrument_id, as_of)`, `ON CONFLICT DO NOTHING`, savepoint atómico y rollback exterior, con 6 pruebas PostgreSQL reales reproducidas— **no cambia** el estado `NOT_RUN`/`BLOCKED` de G0-PIT-01..11 ni sustituye el export histórico externo verificable para `t0=2026-11-02`. Tampoco acredita la aceptación funcional de la PR #132 ni activa AUTO/PAPER. Ver [`valoracion-cierre-tecnico-captura-pit-2026-12-16.md`](./valoracion-cierre-tecnico-captura-pit-2026-12-16.md) y [`plan-cobertura-historica-sector-pit-gate0-2026-12-16.md`](./plan-cobertura-historica-sector-pit-gate0-2026-12-16.md).

| ID | Escenario | Datos de entrada / fixture | Prueba o script | Resultado exigido | Evidencia | Estado inicial |
| --- | --- | --- | --- | --- | --- | --- |
| G0-PIT-01 | Sector anterior a D | Observación con `as_of < D` y política de vigencia válida | Importador + preflight + `sim_walk_pit_integrity_audit.py` | Puede utilizarse si cumple vigencia y procedencia | Observación con as_of, fuente, referencia, versión y fecha de recuperación | NOT_RUN (bloqueado) |
| G0-PIT-02 | Sector posterior a D | Solo existe observación con `as_of > D` | Preflight y worker PIT; ampliar `test_dia_d_sim_pit_preflight.py` | Rechazo explícito; nunca se usa el dato posterior | Informe con `sector_after_t0` | NOT_RUN |
| G0-PIT-03 | Sector sin procedencia | Falta `source`, `source_reference` o `source_version`, o `retrieved_at` inválido/futuro | Importador, preflight y worker | Rechazo explícito del lote o instrumento | Motivos de rechazo por fila | NOT_RUN |
| G0-PIT-04 | Sector actual disfrazado de histórico | `source` equivalente a `instruments.sector` o catálogo actual | Importador PIT | Rechazo con motivo `backdating_from_current_catalog_forbidden` | Informe del rechazo | NOT_RUN |
| G0-PIT-05 | Dos observaciones mismo día | Mismo instrumento y `as_of`, distinto sector o procedencia | Importador y test de conflicto | Conflicto; nunca sobrescritura silenciosa y el lote no se aplica | Informe `conflicts` y bloqueo | NOT_RUN |
| G0-PIT-06 | ADV20 incompleto | Menos de 20 sesiones válidas con cierre y volumen positivos y finitos `<= D` | `compute_ohlcv_liquidity_context`, preflight, auditor de integridad | Declarar insuficiencia según contrato; no completar artificialmente ni usar valor por defecto | `validSessions < 20`, `liquidityNotional = null` | NOT_RUN |
| G0-PIT-07 | OHLCV futuro | Barras posteriores al instante de decisión D | Tests de causalidad + `sim_walk_causality_audit.py` | No deben influir en señales, liquidez, régimen ni selección | Curva y resultado idénticos antes/después de mutar futuro | NOT_RUN |
| G0-PIT-08 | Divisas mixtas | Universo con activos en EUR y USD | Preflight, worker y auditor de integridad | Rechazo si el contrato exige una única divisa | Gap `currency_mixed:...` | NOT_RUN |
| G0-PIT-09 | Mutación del futuro | Ejecutar una simulación y después añadir/modificar observaciones o barras posteriores a D | Test de invariancia + `sim_walk_causality_audit.py` | El resultado histórico completo permanece idéntico (curva, fills, selección y métricas) | Comparación de hashes y artefactos antes/después | NOT_RUN |
| G0-PIT-10 | Identidad de instrumento | Ticker mayúsculas/minúsculas, ObjectId mayúsculas/minúsculas, inexistentes, duplicados/ambiguos, colisión ticker-ID | `resolve_canonical_instruments` + `sim_walk_identity_audit.py` | Una única identidad canónica; resolución inexistente o ambigua falla cerrada | Mapa clave lógica → instrument_id canónico y motivo de rechazo | NOT_RUN |
| G0-PIT-11 | Correspondencia entre capas | Mismo instrumento en OHLCV, sector PIT, `research_trials`, propuestas, bindings, fills y evidencias; clave lógica distinta de identidad canónica | Auditor de identidad y contrato de artefactos | El mismo instrumento termina asociado a la misma identidad canónica en todas las capas; una ambigüedad no produce una simulación aparentemente correcta de otro valor | Informe por instrumento y referencias cruzadas | NOT_RUN |

Base existente relacionada:

- `packages/py/application/tests/test_dia_d_sim_pit_preflight.py`: universo completo, sector ausente, 19 sesiones, divisa desconocida, divisas mixtas, observación posterior a t0 y procedencia.
- `packages/py/application/tests/test_dia_d_sector_pit_import.py`: batch válido con ID canónico, rechazo de procedencia/fechas/desconocido/backdating, duplicado/conflicto y bloqueo de lote.
- `packages/py/infrastructure/tests/test_instrument_identity_repository.py`: resolución de ObjectId en minúsculas, clave en mayúsculas/ticker y fallo cerrado ante ausencia/ambigüedad.
- `apps/api-python/tests/test_dia_d_sim_run_worker.py`: congelado PIT con sector y OHLCV `<= t0`, ignorando observaciones futuras y fallando cerrado si falta sector o liquidez.

### Gate 1 — Ejecución y contabilidad

| ID | Escenario | Qué verificar | Prueba o script | Resultado exigido | Evidencia | Estado inicial |
| --- | --- | --- | --- | --- | --- | --- |
| G1-ACC-01 | Sin señales | Cero operaciones y explicación de por qué | Simulación determinista + test de artefacto | Cero fills/posiciones y motivo declarado, no silencio | Curva y notas de skip/veto | NOT_RUN |
| G1-ACC-02 | Señal válida de compra | Decisión, orden virtual, fill y posición coherentes | Tests de `run_mode_a`/`run_mode_b` | Cadena coherente y trazable | Decisión, fill, caja y posición | NOT_RUN |
| G1-ACC-03 | Señal de compra vetada | No hay fill ni movimiento de caja | Test de cupo/veto | Sin fill, sin cambio de caja y motivo de veto | Registro de veto y saldos iguales | NOT_RUN |
| G1-ACC-04 | Fill diferido D+1 | La decisión de D no se contabiliza como fill en D | Test de reloj PIT/fill en apertura D+1 | Decisión en D y fill en apertura D+1 | Fechas `decisionDay` y fillDay | NOT_RUN |
| G1-ACC-05 | Gap de apertura | El precio de ejecución respeta la política de gaps | Test de gap/stop | Precio de ejecución según política declarada, sin ocultar gap | Barra de apertura y precio de fill | NOT_RUN |
| G1-ACC-06 | Spread y slippage | Costes aplicados una sola vez | Test de costes + reconciliador | Fricción aplicada exactamente una vez y visible | Desglose de costes por fill | NOT_RUN |
| G1-ACC-07 | Comisión | Caja, P&L y ledger coinciden | Reconciliación independiente | Comisión descuenta caja y P&L una sola vez | Movimiento de caja y asiento de ledger | NOT_RUN |
| G1-ACC-08 | Venta parcial | Cantidad restante y coste de adquisición coherentes | Test de posición + reconciliador | Remanente y base de coste correctos; P&L realizado consistente | Posición antes/después y P&L | NOT_RUN |
| G1-ACC-09 | Venta de protección | No queda bloqueada por un límite discrecional | Test de salida de protección | La salida se ejecuta según política de protección | Decisión, motivo y fill | NOT_RUN |
| G1-ACC-10 | Venta discrecional | Respeta el gate y los límites correspondientes | Test de `sell_gate` / `portfolio_sell_gate` | Se bloquea o permite según gate y límites declarados | Motivo de decisión y estado | NOT_RUN |
| G1-ACC-11 | Posición abierta al final | Se valora a mercado, pero no se presenta como operación cerrada | Test de métricas y artefacto | Valoración MTM y round-trips cerrados separados | Posición final y lista de operaciones cerradas | NOT_RUN |
| G1-ACC-12 | Sin precio de valoración | No se inventa valor ni P&L | Test de mark faltante + reconciliador | Hueco declarado; sin equity/P&L inventado | Campos nulos y gap declarado | NOT_RUN |
| G1-ACC-13 | Reconciliación contable independiente | `Equity_t = Cash_t + MarketValue(Positions_t)` y por movimiento caja, cantidad, precio, costes, P&L realizado y no realizado | `sim_walk_accounting_reconciliation.py` + test independiente | Cuadre exacto dentro de tolerancia declarada; el cálculo de referencia no comparte código con producción | Informe de diferencias por día y por movimiento | NOT_RUN |

El reconciliador debe implementar su propio cálculo de referencia en tests o script independiente, sin importar las funciones de contabilidad del motor, para evitar que ambos compartan el mismo error.

### Gate 2 — Concurrencia, persistencia y recuperación

| ID | Escenario | Invariante / resultado exigido | Prueba o script | Evidencia | Estado inicial |
| --- | --- | --- | --- | --- | --- |
| G2-LIFE-01 | Dos peticiones simultáneas para el mismo ámbito de ejecución | Un run no se ejecuta dos veces; la segunda petición no crea otro activo | Test de API/repositorio + `sim_walk_run_lifecycle_audit.py` | Un solo run activo y respuesta `created=false` o rechazo | NOT_RUN |
| G2-LIFE-02 | Dos workers intentando adquirir el mismo run | Solo uno obtiene el lease/attempt | Test de `claim_next` concurrente | Un único ganador | NOT_RUN |
| G2-LIFE-03 | Expiración del lease durante una ejecución | El worker sin lease no persiste progreso ni cierre terminal | Test de fencing por `attempt` | Progreso tardío rechazado | NOT_RUN |
| G2-LIFE-04 | Reinicio después de persistir un día | Reanudación idempotente; no duplica fills ni apuntes | Test de recuperación/repositorio | Estado restaurado exactamente | NOT_RUN |
| G2-LIFE-05 | Reinicio entre escritura del resultado y cierre del run | El cierre terminal es coherente y no queda un run colgado inconsistente | Test de worker/repositorio | Resultado terminal coherente una sola vez | NOT_RUN |
| G2-LIFE-06 | Cancelación durante el cálculo de una sesión | Cancelación cooperativa entre días; no se marca completado | Test de `should_abort`/worker | Estado cancelado y resultado abortado coherente | NOT_RUN |
| G2-LIFE-07 | Cancelación justo antes de marcar completed | Un run cancelado no aparece como completado | Test de carrera de cierre | Estado terminal único y consistente | NOT_RUN |
| G2-LIFE-08 | Reanudación de polling desde la UI | El estado se refresca sin duplicar ni ocultar información | Test UI + E2E mock; E2E real en Gate 5 | Sin datos duplicados y estado actualizado | NOT_RUN |
| G2-LIFE-09 | Fallo de PostgreSQL durante la escritura del progreso | El run falla o permanece recuperable; no hay estado parcial silencioso | Test de error de persistencia | Error registrado y lease/intento consistente | NOT_RUN |
| G2-LIFE-10 | Repetición de una operación ya reservada | Reservas idempotentes; no se duplica la operación | Test de idempotencia | Una sola reserva/fill/apunte | NOT_RUN |

Invariantes de aceptación del gate:

- Un run no se ejecuta dos veces simultáneamente.
- Las reservas son idempotentes.
- El progreso nunca retrocede.
- `usedTradingDays` coincide con los días realmente persistidos.
- Un run cancelado no aparece como completado.
- Un run completado tiene resultado terminal coherente.
- Ningún reinicio duplica fills, operaciones o apuntes contables.

Base existente relacionada:

- `packages/py/infrastructure/tests/test_dia_d_sim_run_repository_fencing.py`: progreso/heartbeat/cierre con intento, progreso monótono y progreso terminal atómico.
- `apps/api-python/tests/test_dia_d_sim_run_worker.py`: `fail_exhausted`, fencing, cancelación, watcher, errores de heartbeat, consistencia de progreso con la curva y cierre terminal.
- `packages/py/infrastructure/src/bolsa_infrastructure/database/repositories/dia_d_sim_run_repository.py`: implementación a endurecer con pruebas PG reales cuando corresponda.

### Gate 3 — Estrategia Mode A / Mode B

| ID | Escenario | Qué verificar | Prueba o auditoría | Resultado exigido | Estado inicial |
| --- | --- | --- | --- | --- | --- |
| G3-STR-01 | Cinco candidatos PIT distintos | Pool, ranking y selección walk-forward | Tests de lab pool/score/Mode B + `sim_walk_strategy_competition_audit.py` | Top-K respetado, candidatos trazables y selección PIT | NOT_RUN |
| G3-STR-02 | Menos candidatos que topK | Pool incompleto | Tests de pool | Se declara el tamaño real del pool; no se rellena artificialmente | NOT_RUN |
| G3-STR-03 | Un solo candidato | Existencia de pool singleton | Tests + UI + auditor | Se identifica como ejecución sin competencia efectiva (`lab_pool_singleton_no_competition`); no es validación walk-forward competitiva normal | NOT_RUN |
| G3-STR-04 | Ningún candidato | Pool vacío | Tests de resolución | Falla cerrado o fallback declarado según contrato; nunca preselección silenciosa | NOT_RUN |
| G3-STR-05 | Candidatos inválidos | Payload o trial inválido | Tests de parseo/pool | Se omiten o rechazan con motivo y traza | NOT_RUN |
| G3-STR-06 | Dos candidatos con puntuación igual | Empate | Test de orden determinista | Orden reproducible y declarado; sin aleatoriedad no sembrada | NOT_RUN |
| G3-STR-07 | Cambio de ranking al avanzar una semana | Nueva información PIT `<= D` | Test de reselección semanal | Se reselecciona según datos disponibles hasta D | NOT_RUN |
| G3-STR-08 | Observaciones futuras sin alterar ranking histórico | Mutación posterior a D | Test de causalidad + auditor | Ranking histórico invariante | NOT_RUN |
| G3-STR-09 | Falla la consulta de `research_trials` | Error de repositorio | Test de worker/Mode B | Fallback declarado o fallo cerrado según contrato; nunca fuente falsamente atribuida | NOT_RUN |
| G3-STR-10 | Propuesta durable sin pool competitivo | Existe propuesta durable, no pool competitivo | Test de resolución Mode B + UI | Resultado marcado con `mode_b_without_research_trials` y sin presentarse como competencia validada | NOT_RUN |
| G3-STR-11 | Mode A con worker real | Estrategia congelada y trazable, sin selección hindsight presentada como walk-forward | E2E real del Gate 5 | Identidad y política congeladas, etiqueta hindsight correcta | NOT_RUN |
| G3-STR-12 | Mode B con worker real sin inyecciones | Resolución completa en servidor | E2E real del Gate 5 | Sin `preset`, `executables`, `barsBySymbol` ni `labCandidates` inyectados por el cliente | NOT_RUN |

Base existente relacionada:

- `packages/py/application/tests/test_dia_d_sim_lab_pool.py`: top-K, skips, fallback singleton, honestidad y fuente.
- `packages/py/application/tests/test_dia_d_sim_lab_score.py` y `test_dia_d_sim_mode_b_s51.py`: score PIT, lookahead, rebind semanal y feedback.
- `apps/api-python/tests/test_dia_d_sim_value_run.py`: resolución Mode B con trials, Mode A con identidad durable, Mode B durable singleton y fallo `strategy_not_resolved`.
- `apps/api-python/tests/test_dia_d_sim_run_worker.py`: adjuntado de pool desde `research_trials` y rechazo de fuente forjada.

### Gate 4 — UI, evidencia y experiencia operativa

Las pruebas de este gate se detallan en la sección 6. Bases actuales:

- `apps/web/src/features/auto-sim-walk/value-dia-d-simulator.test.tsx`
- `apps/web/src/features/auto-sim-walk/sim-walk-model.test.ts`
- `apps/web/e2e/gp-e2e-value-dia-d-sim-mock.spec.ts`

El E2E mock actual acredita el flujo de interacción y reproducción con datos fabricados. No acredita la correspondencia de las métricas con el worker real; esa separación debe seguir siendo explícita.

### Gate 5 — E2E completo de aceptación

| ID | Escenario | Prerrequisitos | Resultado exigido | Evidencia | Estado inicial |
| --- | --- | --- | --- | --- | --- |
| G5-E2E-01 | Mode B real con datos PIT reales | Gate 0 PASS, preflight del universo exacto, worker real en entorno aislado | Run completado, selección PIT verificable, resultado y evidencia exportada coherentes | Run ID, input hash, binding context, curva, métricas y export JSON | NOT_RUN (bloqueado) |
| G5-E2E-02 | Mode A real con datos PIT reales | Gate 0 PASS, worker real en entorno aislado | Run completado, estrategia congelada, etiqueta hindsight y resultados verificados | Igual que G5-E2E-01 | NOT_RUN (bloqueado) |
| G5-E2E-03 | Sin inyecciones | Aplicación y API reales; solo campos permitidos en POST | El POST por valor no incluye preset, ejecutables, barras ni candidatos | Payload capturado y logs | NOT_RUN |
| G5-E2E-04 | Verificación de resultados | Resultado del worker real | Reconciliación contable, integridad PIT, artefactos y efectos laterales PASS | Informes JSON de scripts de auditoría | NOT_RUN |

### Gate técnico independiente

| ID | Escenario | Comando / entorno | Resultado exigido | Evidencia | Estado inicial |
| --- | --- | --- | --- | --- | --- |
| GT-LINT-01 | Fronteras de importación Python | `uv run lint-imports --config packages/py/.importlinter` en Linux/CI | Código de salida 0 sobre el commit exacto evaluado | Salida completa, SHA y job de CI | PASS condicionado — evidencia pendiente |
| GT-LINT-02 | Calidad técnica complementaria | Ruff, mypy y typecheck web según CI | Sin regresiones introducidas por la campaña | Salida de CI | NOT_RUN (no sustituye a `lint-imports`) |

## 4. Contrato de scripts de auditoría

Los scripts propuestos se ubican en `apps/api-python/scripts/`. Todos son de solo lectura y generan un informe JSON; ninguno escribe en tablas de operativa real, política activa, libro durable ni órdenes. No deben llamar a rutas que ejecuten migraciones automáticamente. Las pruebas de mutación del futuro o escenarios sintéticos se ejecutan en memoria o con fixtures aislados, nunca modificando la base auditada.

| Script | Función | Comprobaciones principales | Entradas mínimas |
| --- | --- | --- | --- |
| `sim_walk_pit_integrity_audit.py` | Auditar cobertura PIT por instrumento | Sector `<= D`, procedencia, veto de catálogo actual, conflicto mismo día, barras, ADV20 (sesiones válidas), divisa, fechas y huecos | `--t0`, `--universe`, conexión de lectura, `--out` |
| `sim_walk_identity_audit.py` | Comparar identidad entre tablas | Ticker, ObjectId canónico, claves lógicas, ausencia/ambigüedad/colisión, correspondencia en OHLCV, sector, trials, propuestas, bindings, fills y evidencias | `--run-id` o `--universe`, `--t0`, `--out` |
| `sim_walk_accounting_reconciliation.py` | Reconstruir caja, posiciones, fills y equity | `Equity = Cash + MarketValue`; caja, cantidad, precio, costes, P&L realizado/no realizado; fills duplicados; posiciones abiertas; precios faltantes | `--run-id` o artefacto de resultado, `--out` |
| `sim_walk_causality_audit.py` | Detectar datos posteriores a D y probar invariancia | Barras/observaciones `> D`; comparación de resultado histórico antes/después de mutar futuro en fixture aislado; ranking PIT invariante | `--run-id` o `--t0/--t1/--universe`, `--out` |
| `sim_walk_run_lifecycle_audit.py` | Revisar estados y ciclo de vida | Estados terminales, leases, heartbeats, `attempt`, progreso monótono, `usedTradingDays` vs curva, cancelaciones, duplicados y carreras | `--run-id` o `--account-id`, `--out` |
| `sim_walk_strategy_competition_audit.py` | Verificar competencia efectiva Mode B | Tamaño del pool, topK, candidatos válidos, empates, ranking PIT, fuente `research_trials`/durable/fallback, gaps declarados | `--run-id` o `--t0/--universe`, `--out` |
| `sim_walk_artifact_integrity.py` | Verificar hashes y reproducibilidad | `inputHash`, manifiesto/hash de barras, identidad de política y estrategia, `bindingContextDigest`, versión de esquema, reproceso determinista | `--run-id` o `--artifact`, `--out` |
| `sim_walk_side_effects_audit.py` | Comprobar ausencia de efectos laterales | Cambios en tablas de operativa real, política activa, órdenes, posiciones y journal; el run solo toca su propia tabla de simulación | `--run-id`, ventana de auditoría, `--out` |

Contrato común sugerido:

```text
uv run --no-sync python apps/api-python/scripts/<script>.py \
  --run-id <id> --t0 <YYYY-MM-DD> --t1 <YYYY-MM-DD> \
  --universe <A,B> --out <informe.json>
```

Los argumentos concretos pueden variar por script, pero el informe debe conservar siempre esta estructura mínima:

```json
{
  "schemaVersion": "dia-d-sim-audit-v1",
  "audit": "pit_integrity",
  "runId": "run-id-o-null",
  "code": {
    "sha": "git-sha",
    "packageVersion": "2.11.x",
    "dirty": false
  },
  "inputs": {
    "inputHash": "sha256-o-null",
    "accountId": "cuenta",
    "universe": ["OR"],
    "t0": "YYYY-MM-DD",
    "t1": "YYYY-MM-DD",
    "schemaVersion": "dia-d-sim-walk-v6"
  },
  "frozen": {
    "mode": "A | B",
    "strategyIdentity": {},
    "policyIdentity": {},
    "bindingContextDigest": "sha256-o-null"
  },
  "pit": {
    "barsSource": "postgres:ohlcv_bars | client_supplied | null",
    "sectorSources": [],
    "liquidity": {},
    "currency": "EUR | null",
    "gaps": []
  },
  "checks": [
    {
      "id": "G0-PIT-07",
      "status": "PASS | FAIL | INCONCLUSIVE | NOT_RUN",
      "expected": "descripción",
      "observed": "descripción",
      "evidence": {},
      "reason": null
    }
  ],
  "issues": [],
  "notMeasured": [],
  "overall": "PASS | FAIL | INCONCLUSIVE | NOT_RUN"
}
```

Reglas del informe:

- `overall` aplica la regla de agregación de la sección 2.
- `notMeasured` no se puede omitir: todo campo o comprobación no medida debe declararse y afecta al estado.
- Los hashes y manifiestos se calculan sobre datos normalizados y se registran sin secretos.
- La salida debe ser determinista para mismas entradas; diferencias de reloj o entorno se declaran fuera del hash.
- El script devuelve código 0 solo si `overall` es `PASS`; `FAIL`/`INCONCLUSIVE`/`NOT_RUN` devuelven código distinto de cero para impedir un falso verde en CI.

Orden de implementación recomendado:

1. PIT, identidad y causalidad (`sim_walk_pit_integrity_audit.py`, `sim_walk_identity_audit.py`, `sim_walk_causality_audit.py`).
2. Contabilidad y artefactos (`sim_walk_accounting_reconciliation.py`, `sim_walk_artifact_integrity.py`).
3. Ciclo de vida, competencia y efectos laterales (`sim_walk_run_lifecycle_audit.py`, `sim_walk_strategy_competition_audit.py`, `sim_walk_side_effects_audit.py`).

## 5. Auditoría UI de DÍA-D por valor

Revisión estática de la rama local en `apps/web/src/features/auto-sim-walk/value-dia-d-simulator.tsx`, `sim-walk-model.ts`, sus tests y `apps/web/e2e/gp-e2e-value-dia-d-sim-mock.spec.ts`. La base funcional está bien planteada, pero debe evolucionar de reproductor de resultados a herramienta de diagnóstico operativo.

### 5.1 Hallazgos priorizados

| ID | Prioridad | Hallazgo verificado | Archivo afectado | Mejora exigida | Criterio de aceptación |
| --- | --- | --- | --- | --- | --- |
| UI-P1-01 | P1 | El parser convierte ausencia en `[]`/`{}`: `parseNumberRecord` devuelve `{}` sin campo, y `parseDailyRow` usa `[]` si falta la colección. La UI no distingue “cero medido” de “sin dato”. | `sim-walk-model.ts` | Preservar `null` para ausencia y `[]`/`{}` para colección medida vacía; añadir flags o tipos `null` en el contrato de lectura. | `positions` ausente muestra “Sin dato”; `positions = {}` muestra “0 posiciones”; igual para fills, vetos, decisiones y cupos. Tests con `null`, ausente, `[]`, `{}`, cero, `NaN` y valores inválidos. |
| UI-P1-02 | P1 | `mode_b_without_research_trials` y `lab_pool_singleton_no_competition` solo aparecen al final en “Huecos declarados”. | `value-dia-d-simulator.tsx` | Advertencia principal junto al resultado: “Modo B ejecutado sin pool competitivo; no se ha podido validar la selección entre estrategias”. No presentarlo como validación walk-forward competitiva normal. | Advertencia visible sin llegar al final del reproductor y presente en la exportación de evidencia; test para pool competitivo, singleton y fallback durable. |
| UI-P1-03 | P1 | `isoToday()` usa `new Date().toISOString().slice(0, 10)` y está memorizado al montar. Además el `t1` se envía desde el navegador; no hay fecha de referencia ni zona/calendario explícitos del servidor. | `value-dia-d-simulator.tsx` y contrato API `/dia-d-sim/runs` | Recibir del servidor una fecha de referencia explícita con zona horaria y calendario de mercado declarados; no fijar el final histórico con el reloj UTC del navegador; validar en servidor `t0 < t1 <= fecha de referencia`. | Cambio de día con pantalla abierta sin fecha obsoleta; prueba de UTC vs hora local, año bisiesto y fecha imposible; el payload no depende del reloj del navegador. |
| UI-P1-04 | P1 | El parser no conserva `inputs`, `bindingContext`, `bindingContextDigest`, `inputHash` ni manifiestos. La evidencia visible no da protagonismo a la procedencia de datos y la exportación tampoco la incluye completa. | `sim-walk-model.ts`, `value-dia-d-simulator.tsx` | Mostrar fuente de barras, manifiesto/hash, cobertura PIT, versión/referencia del sector, sesiones ADV20, divisa y huecos. La evidencia descargada debe conservar esa misma información. | Bloque “Calidad de los datos” con OHLCV, Sector PIT, ADV20, divisa y periodo; el JSON exportado contiene identidad completa, hashes, bindingContext y gaps visibles. |
| UI-P1-05 | P1 | Si `curve` llega vacía, `ValueDiaDMovie` retorna antes de construir el resumen; un run `completed` con métricas/errores puede quedar oculto. | `value-dia-d-simulator.tsx` | Separar el resumen terminal del reproductor. Una curva ausente no debe hacer desaparecer métricas, errores, gaps ni exportación. | Run `completed` con `dailyCurve=[]` y métricas muestra resumen terminal, advertencia de resultado incompleto y exportación; no lo presenta como simulación normal completa. |
| UI-P1-06 | P1 | El cambio de cuenta durante un run en curso puede dejar estado/resultado de la cuenta anterior visible hasta que se aplica el efecto de limpieza y el polling se redirige. | `value-dia-d-simulator.tsx` | Limpiar/aislar por cuenta antes de renderizar datos de la anterior, cancelar o re-key del polling y no mostrar política guardada de otra cuenta. | E2E: cuenta A → cuenta B con run en curso no muestra información de A ni política guardada de A; Vitest para carga, polling y política seleccionada. |
| UI-P2-01 | P2 | Caja, equity, precios, fills y comisiones no muestran una divisa visible; el componente no aporta contexto de divisa. | `value-dia-d-simulator.tsx`, `sim-walk-model.ts` | Mostrar la divisa declarada del run en cabecera, curva, caja, equity, precios, comisiones y exportación; no inferirla del navegador. | Si divisa es EUR se muestra EUR en todos los importes; si falta, “Sin dato”, nunca una divisa inferida. |
| UI-P2-02 | P2 | La tarjeta diaria agrupa métricas, operaciones, vetos, fills, cupos y motivos en bloques pequeños; los códigos internos se muestran crudos (`liquidity_unknown`, `max_positions`, etc.). | `value-dia-d-simulator.tsx` | Separar “Resumen del día”, “Operaciones”, “Decisiones y vetos” y “Datos técnicos”; traducir códigos internos y dejar el código original disponible en un detalle técnico. | La tarjeta muestra etiquetas comprensibles; el código original aparece en un detalle técnico plegable; no se rompen testids existentes. |
| UI-P2-03 | P2 | Falta cubrir accesibilidad, foco, contraste, tablas, responsive y rendimiento de curvas largas en la batería específica. | Frontend DÍA-D | Añadir pruebas de teclado, lector de pantalla, contraste, foco, tablas/controles, 1366×768, 1600×900, 1920×1080 y tablet; medir curvas de 250, 1.000 y 2.000 días, polling y cambios de cursor. | Batería de la sección 6 en verde y sin regresiones visuales o de foco. |

### 5.2 Jerarquía visual objetivo

No se cambia la arquitectura del componente compartido. Se mejora la jerarquía para que la primera pantalla responda a cuatro preguntas: ¿qué simulación estoy viendo?, ¿son fiables los datos?, ¿qué resultado ha producido?, ¿por qué ha tomado esas decisiones?

```text
DÍA-D · SIMULACIÓN VIRTUAL
OR · 2 nov -> 15 dic
Ejecución completada · [advertencia de calidad o competencia si procede]
Cuenta · Run ID · Política congelada · Divisa EUR

Calidad de los datos
  OHLCV        Disponible / [Sin dato]      Sesiones válidas y hash
  Sector PIT   Disponible / [No disponible] Procedencia pendiente
  ADV20        20 sesiones                  Divisa y periodo declarados
  Estrategia   Identidad declarada          Origen y versión PIT

Evolución de la cartera
  [Equity final] [Sin dato hasta disponer de una valoración válida]
  [Curva de equity y caja, huecos marcados]
  Reproductor diario: DÍA-D -> cursor -> HOY
  Anterior / Play-Pausa / Siguiente
  Día seleccionado · Equity · Caja · Posiciones · Variación

Actividad del día
  Compras / ventas     0 / 0
  Fills ejecutados     0
  Vetos                Sin dato
  Posiciones abiertas  Sin dato

Diagnóstico y trazabilidad
  Motivos de veto traducidos · Identidad de estrategia · Política congelada
  Procedencia PIT · Manifiesto/hash · Huecos · Detalle técnico

Esquema ilustrativo; no son datos reales de OR.
```

Principios de presentación:

- Lo primero que se ve es el estado de fiabilidad de los datos y de la competencia Mode B, no solo el retorno.
- Un `null` no se renderiza como `0`; un vacío medido sí se muestra como cero explícito.
- Los identificadores internos se traducen; el original queda accesible en “Datos técnicos”.
- Los importes llevan divisa declarada; si falta, se muestra “Sin dato”.
- La evidencia exportada es idéntica a la visible y conserva identidad, hashes, datasource y gaps.

### 5.3 Batería de pruebas UI

| Grupo | Pruebas requeridas | Herramienta |
| --- | --- | --- |
| Datos incompletos | Ausente, `null`, vacío, cero, `NaN`, valores inválidos; distinguir “Sin dato” de “0”. | Vitest |
| Fechas | Cambio de día con pantalla abierta, UTC vs local, año bisiesto, fecha imposible, fecha de referencia del servidor. | Vitest |
| Cuenta | Cambio de cuenta durante carga, durante polling y con política seleccionada; sin fuga de datos de la cuenta anterior. | Vitest + Playwright |
| Runs | En cola, activo, cancelado, fallido, completado, conflicto de símbolo. | Vitest + Playwright |
| Resultados | Curva vacía, curva parcial, métricas ausentes, gaps intermedios, resumen terminal visible con curva vacía. | Vitest |
| Mode B | Pool competitivo, pool singleton y fallback durable; advertencia principal y exportación con gaps. | Vitest + Playwright |
| Exportación | JSON descargado idéntico a la evidencia visible y con identidad completa (run, SHA/version, inputHash, bindingContext, estrategia, política, divisa, gaps). | Vitest |
| Accesibilidad | Teclado, lector de pantalla, contraste, foco, tablas y controles. | Vitest + Playwright/axe si está disponible |
| Responsive | 1366×768, 1600×900, 1920×1080 y tablet. | Playwright |
| Rendimiento | Curvas de 250, 1.000 y 2.000 días; polling y cambios de cursor. | Vitest + Playwright |

Los dos E2E de mayor valor:

1. **Cambio de cuenta con run en curso:** cuenta A → cuenta B durante la ejecución; no debe aparecer información de la cuenta A ni una política guardada perteneciente a otra cuenta.
2. **Resultado incompleto con estado `completed`:** la UI debe advertir que el resultado está incompleto y no presentar una simulación aparentemente normal.

La cobertura mock actual (`gp-e2e-value-dia-d-sim-mock.spec.ts`) se mantiene como prueba de interacción y reproducción con datos fabricados, marcada explícitamente como no acreditativa de la correspondencia con el worker real.

## 6. Secuencia de ejecución de la campaña

1. **Gate de integridad de datos PIT y preflight**
   - Recibir y validar el export externo verificable.
   - Ejecutar importador en `--dry-run`; resolver conflictos/rechazos.
   - Aplicar solo en entorno controlado si corresponde y ejecutar `dia_d_sim_pit_preflight.py` sobre el universo exacto.
   - Ejecutar scripts de integridad PIT, identidad y causalidad.
2. **Gate de ejecución contable**
   - Simulaciones deterministas, reconciliación independiente y pruebas de fills/caja/posiciones.
   - Implementar y ejecutar `sim_walk_accounting_reconciliation.py` y `sim_walk_artifact_integrity.py`.
3. **Gate de recuperación**
   - Concurrencia, leases, reinicios, cancelación, idempotencia y progreso persistido.
   - Ejecutar `sim_walk_run_lifecycle_audit.py`.
4. **Gate de estrategia**
   - Mode A y Mode B, competencia real, ranking PIT, selección y huecos declarados.
   - Ejecutar `sim_walk_strategy_competition_audit.py`.
5. **Auditoría y mejoras UI**
   - Primero ausencia frente a cero, fechas, advertencias de Mode B, cambio de cuenta y trazabilidad.
   - Después divisa, jerarquía visual, accesibilidad, responsive y rendimiento.
6. **E2E completo de aceptación**
   - Repetición con datos PIT reales, worker real sin inyecciones y comprobación de Mode B y Mode A hasta la evidencia exportada.
   - Ejecutar `sim_walk_side_effects_audit.py` sobre cada run real.
7. **Gate técnico independiente**
   - Ejecutar `lint-imports` en Linux/CI y archivar salida, exit code y SHA.
   - Mantenerlo separado de la aceptación funcional y de datos.

## 7. Referencias principales

- [value-dia-d-simulator.tsx](../../apps/web/src/features/auto-sim-walk/value-dia-d-simulator.tsx)
- [value-dia-d-simulator.test.tsx](../../apps/web/src/features/auto-sim-walk/value-dia-d-simulator.test.tsx)
- [sim-walk-model.ts](../../apps/web/src/features/auto-sim-walk/sim-walk-model.ts)
- [sim-walk-model.test.ts](../../apps/web/src/features/auto-sim-walk/sim-walk-model.test.ts)
- [gp-e2e-value-dia-d-sim-mock.spec.ts](../../apps/web/e2e/gp-e2e-value-dia-d-sim-mock.spec.ts)
- [dia_d_sim.py](../../apps/api-python/src/bolsa_api/api/v1/routes/dia_d_sim.py)
- [dia_d_sim_run_worker.py](../../apps/api-python/src/bolsa_api/background/dia_d_sim_run_worker.py)
- [dia_d_sim_runs.py](../../packages/py/application/src/bolsa_application/dia_d_sim_runs.py)
- [dia_d_sim_pit_preflight.py](../../packages/py/application/src/bolsa_application/dia_d_sim_pit_preflight.py)
- [dia_d_sector_pit_import.py](../../packages/py/application/src/bolsa_application/dia_d_sector_pit_import.py)
- [dia_d_sim_pit_preflight.py (CLI)](../../apps/api-python/scripts/dia_d_sim_pit_preflight.py)
- [dia_d_sector_pit_import.py (CLI)](../../apps/api-python/scripts/dia_d_sector_pit_import.py)
- [test_dia_d_sim_pit_preflight.py](../../packages/py/application/tests/test_dia_d_sim_pit_preflight.py)
- [test_dia_d_sector_pit_import.py](../../packages/py/application/tests/test_dia_d_sector_pit_import.py)
- [test_dia_d_sim_run_worker.py](../../apps/api-python/tests/test_dia_d_sim_run_worker.py)
- [test_dia_d_sim_value_run.py](../../apps/api-python/tests/test_dia_d_sim_value_run.py)
- [test_dia_d_sim_run_repository_fencing.py](../../packages/py/infrastructure/tests/test_dia_d_sim_run_repository_fencing.py)
- [test_instrument_identity_repository.py](../../packages/py/infrastructure/tests/test_instrument_identity_repository.py)
- [test_dia_d_sim_walk.py](../../packages/py/application/tests/test_dia_d_sim_walk.py)
- [test_dia_d_sim_lab_pool.py](../../packages/py/application/tests/test_dia_d_sim_lab_pool.py)
- [test_dia_d_sim_lab_score.py](../../packages/py/application/tests/test_dia_d_sim_lab_score.py)
- [test_dia_d_sim_mode_b_s51.py](../../packages/py/application/tests/test_dia_d_sim_mode_b_s51.py)
- [ADR-056](../adr/056-dia-d-sim-walk.md)

## 8. Límites de alcance y no-goals

- Este documento no modifica código de producción, tests, migraciones, configuración, workers, PR ni el plan.
- No activa ni desactiva workers AUTO/PAPER ni autoriza dinero real.
- No autoriza merge de la PR #132 ni ninguna activación derivada.
- No presenta Mode B singleton como competencia efectiva ni Mode A hindsight como validación forward.
- No acepta resultados de mocks como acreditación del worker real.
- No ejecuta escrituras en órdenes reales, posiciones reales, política activa ni tablas de operativa.
- El estado técnico `PASS condicionado` sigue condicionado exclusivamente a la ejecución de `lint-imports` en Linux/CI; el estado de datos PIT sigue bloqueado hasta el export verificable y el preflight; el estado funcional de #132 sigue no aprobado hasta el E2E real de Mode B y Mode A.
