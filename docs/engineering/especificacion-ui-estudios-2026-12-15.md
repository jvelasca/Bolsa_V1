# Especificación funcional del centro de estudios en la UI

- **Fecha:** 2026-12-15
- **Naturaleza:** especificación funcional y de presentación. **Solo documentación: no implementa pantallas, endpoints, componentes ni cambios de navegación. No modifica código ni el plan.**
- **Base local de referencia:** `2c12e364`, árbol dirty.
- **Prerrequisito:** Gate 0 **NO SUPERADO**; PIT **BLOCKED** por ausencia de los 81 registros sectoriales históricos verificables.
- **Ámbito:** mostrar estudios detallados de estrategias, metodología, resultados, calidad de datos, comparaciones, evidencias y limitaciones en la UI.

## 1. Principios de producto

1. **Centro de investigación, comparación y auditoría:** los estudios no son solo una tabla de rentabilidades ni un gráfico de capital.
2. **Fiabilidad primero:** la primera información visible es el estado de los datos, del prerrequisito PIT y de la validez del estudio; el retorno no puede tapar un bloqueo.
3. **Separación de productos dentro de AUTO:**
   - **LABORATORIO:** investigación de estrategias, selección, experimentos, walk-forward, comparaciones y robustez.
   - **SIMULADOR DÍA-D:** reproducción de decisiones, operaciones, evolución diaria, cartera, costes y resultados.
   - **VIGILANCIA / EVIDENCIAS:** calidad PIT, auditorías, integridad, estado de campañas, incidencias y aceptación.
   La UI de estudios debe distinguir visualmente estas tres responsabilidades aunque las pantallas sean accesibles desde un mismo espacio.
4. **Honestidad de datos:** ausencia de dato no es cero; colección vacía medida no es ausencia; un estudio bloqueado no es una simulación completada correctamente; una estrategia no evaluada no tiene ranking.
5. **Comparabilidad explícita:** solo se comparan estudios con mismo universo, periodo, benchmark, condiciones de ejecución y costes, o se advierte y detalla la diferencia.
6. **Trazabilidad:** todo resultado mostrado tiene identidad de estudio, código, versión, política, estrategia, datos y evidencias asociadas.
7. **Exportación fiel:** el JSON exportado coincide con el estudio mostrado e incluye identidad, hashes, fuentes y huecos.
8. **Aislamiento por cuenta:** cambiar de cuenta no puede mostrar datos, estudios ni políticas de la cuenta anterior.
9. **Sin activación implícita:** la UI informa; no activa AUTO/PAPER ni autoriza operativa real.

## 2. Ubicación propuesta y navegación

Ubicación provisional: dentro de `/auto/analisis` como nueva pestaña o vista de **Estudios**, accesible mediante parámetro de URL (por ejemplo `?tab=estudios`).

- No se modifica todavía `apps/web/src/features/auto/auto-nav.ts`.
- Si posteriormente se decide añadir una entrada propia a la navegación, será una decisión de producto separada.
- Las rutas propuestas para las pantallas de detalle son orientativas y deben quedar enlazables y compartibles; no se implementan en esta fase:

```text
/auto/analisis?tab=estudios                  -> Pantalla 1: Centro de estudios
/auto/analisis?tab=estudios&study=<id>       -> Pantalla 2: Análisis detallado
/auto/analisis?tab=estudios&compare=<ids>    -> Pantalla 3: Comparador
/auto/analisis?tab=estudios&study=<id>&view=walk-forward -> Pantalla 4
/auto/analisis?tab=estudios&study=<id>&view=evidence     -> Pantalla 5
```

La UI no debe mezclar los estudios con la operativa real ni con el seguimiento de cartera; los datos del estudio son de solo lectura para el usuario salvo acciones de ejecución/cancelación/reanudación expresamente aprobadas en fase posterior.

## 3. Pantalla 1 — Centro de estudios

### 3.1 Propósito

Presentar las campañas/estudios realizados y su estado de validación, sin que un estudio bloqueado o incompleto parezca una simulación satisfactoria.

### 3.2 Contenido mínimo

Tabla principal con:

| Columna | Datos |
| --- | --- |
| Estudio | Identificador único visible y nombre si existe |
| Fecha de ejecución | Fecha/hora con zona horaria declarada; «Sin dato» si no existe |
| Periodo | `t0`–`t1` y calendario |
| Universo | Número de instrumentos y enlace al detalle; «Sin dato» si falta |
| Estado | `PASS`, `FAIL`, `INCONCLUSIVE`, `NOT_RUN`, `BLOCKED`, `cancelled`, `running`, `queued` |
| Validación | Estado de gate y de PIT/causalidad; motivo del bloqueo si procede |
| Calidad de datos | Resumen de cobertura PIT, ADV20, divisa y huecos |
| Estrategia y política | Identidad/versión/hash resumida; enlace a evidencias |
| Pruebas | Superadas / fallidas / inconclusas / no ejecutadas / bloqueadas |
| Acciones | Ver detalle, comparar (si aplica), exportar JSON, abrir evidencias |

Cada estudio debe mostrar o enlazar a:

- identificador único;
- fecha de ejecución;
- commit y versión del paquete;
- universo y periodo;
- estrategia y política congeladas;
- calidad de datos;
- estado de validación;
- número de pruebas superadas y fallidas;
- motivo de bloqueo, si existe.

### 3.3 Estados y presentación

- Un estudio `BLOCKED` debe mostrar de forma destacada «Bloqueado» y el motivo (por ejemplo, «Gate 0 PIT bloqueado: faltan los 81 registros sectoriales históricos verificables»). No puede mostrarse como «Completado» ni con una rentabilidad presentada como resultado válido.
- Un estudio `INCONCLUSIVE` o `NOT_RUN` tampoco se presenta como aceptado.
- Un estudio `queued`/`running` no muestra métricas de resultado como si estuvieran completas.
- Si no existen estudios: estado vacío «Sin datos» con explicación de que aún no hay campañas o que el prerrequisito está bloqueado. No se rellena con ceros ni estudios ficticios.
- Las pruebas «superadas» solo cuentan checks `PASS`; las omitidas, no ejecutadas o bloqueadas se informan aparte y no se suman a superadas.

## 4. Pantalla 2 — Análisis detallado de una estrategia

La pantalla tiene cinco zonas.

### 4.1 Resultado general

Métricas: rentabilidad neta, CAGR, drawdown máximo, Sharpe, Sortino, Profit Factor, número de operaciones, exposición media.

- Cada métrica indica si está medida o no disponible («Sin dato»).
- Se muestra el periodo, universo, costes y versión de política/estrategia aplicables.
- Se distingue rentabilidad bruta y neta; no se presenta una sin la otra sin declararlo.
- Si el estudio está bloqueado o incompleto, las métricas no disponibles no se sustituyen por `0`.

### 4.2 Evolución del capital

Tres gráficos sincronizados con el mismo cursor temporal:

1. Equity curve.
2. Drawdown.
3. Exposición de cartera.

Requisitos:

- Huecos de datos marcados; no se interpola ni se oculta un hueco.
- Cursor temporal único que mueva las tres series a la vez.
- Curva vacía o parcial: se muestra estado «Sin datos» o resultado incompleto sin ocultar el resumen terminal, errores ni gaps.
- Rendimiento utilizable con curvas de 250, 1.000 y 2.000 días sin bloquear la interfaz.
- Importes con divisa declarada; si falta, «Sin dato» (nunca inferir divisa del navegador).

### 4.3 Resultados por periodo

- Rentabilidad mensual.
- Rentabilidad anual.
- Resultados por régimen: tendencia alcista, bajista, lateral y alta volatilidad cuando exista muestra suficiente.
- Días sin operaciones.
- Periodos sin datos suficientes: marcados como no disponibles, no como cero.

### 4.4 Operaciones

Tabla detallada con:

- fecha de entrada y salida;
- instrumento con identidad canónica/visible;
- estrategia;
- precio;
- cantidad;
- costes;
- P&L bruto y neto;
- motivo de entrada (traducido; código original en detalle técnico);
- motivo de salida (traducido; código original en detalle técnico);
- resultado de la operación;
- estado de posición abierta/cerrada y distinción entre P&L realizado y no realizado.

Debe ser utilizable con 1.000 operaciones (paginación, virtualización o mecanismo equivalente acordado en implementación) sin colgar la UI.

### 4.5 Diagnóstico

Sección con:

- motivos de veto traducidos y agrupados;
- señales no ejecutadas;
- operaciones diferidas;
- errores de valoración;
- huecos de datos;
- problemas de liquidez;
- incidencias de persistencia;
- pruebas omitidas o no ejecutadas;
- advertencia destacada de Modo B sin pool competitivo (`mode_b_without_research_trials`, `lab_pool_singleton_no_competition`) cuando aplique.

Los códigos internos se muestran traducidos en el primer nivel y el código original queda accesible en «Datos técnicos».

## 5. Pantalla 3 — Comparador de estrategias

### 5.1 Propósito

Permitir seleccionar varias estrategias/estudios y compararlas en condiciones homogéneas, mostrando explícitamente lo que no se puede comparar.

### 5.2 Tabla comparativa

Indicadores mínimos por estrategia:

- rentabilidad neta;
- drawdown máximo;
- Sharpe;
- Profit Factor;
- operaciones;
- costes;
- periodos independientes;
- estado de validación;
- calidad de datos.

Reglas:

- Un dato no disponible se muestra con un guion o «Sin dato», nunca con `0`.
- Una estrategia no evaluada no recibe ranking ni posición.
- Solo se comparan estudios con mismo universo, periodo, benchmark, condiciones de ejecución y costes; si difieren, la UI muestra una advertencia visible («No son directamente comparables») y un panel de diferencias con universo, periodo, benchmark, política, costes y datos.
- No se mezclan resultados de cuentas distintas.
- Un estudio bloqueado o incompleto puede seleccionarse para inspección, pero no se presenta como candidato válido ni se ordena como ganador.

### 5.3 Gráficos y análisis

- Equity curves superpuestas con leyenda, divisa y huecos marcados.
- Drawdown comparativo.
- Resultados por régimen.
- Estabilidad temporal.
- Diferencias de exposición.
- Comparación de costes.

Todos los gráficos deben distinguir series con datos completos, parciales y ausentes y no inventar puntos.

## 6. Pantalla 4 — Walk-forward

### 6.1 Propósito

Mostrar gráficamente las ventanas de entrenamiento y evaluación fuera de muestra para detectar estrategias que funcionan en entrenamiento pero fracasan en datos no vistos.

### 6.2 Contenido

- Representación de ventanas (diagrama temporal o tabla equivalente accesible) con ventana de entrenamiento y ventana de test.
- Ejemplo de etiquetas: «Ventana 1: entrenamiento 2021–2022, test 2023», etc.; debe quedar claro que es una ilustración si los datos son de ejemplo.
- Por cada ventana: estrategia seleccionada antes de la evaluación, identidad/hash, periodo de entrenamiento, periodo de test, rentabilidad fuera de muestra, drawdown, número de operaciones, costes, resultado y calidad de datos.
- Indicador de si la candidata cambió entre ventanas y motivo.
- Advertencia si el muestreo es insuficiente para concluir o si la estrategia no es comparable entre ventanas.
- Estado `BLOCKED` cuando Gate 0 no permite ejecutar el walk-forward real; no mostrar ventanas ficticias como resultados reales.

## 7. Pantalla 5 — Evidencias y calidad de datos

### 7.1 Propósito

Evitar conclusiones engañosas: un resultado económico sin evidencia de datos y metodología no puede presentarse como estudio validado.

### 7.2 Contenido obligatorio

- Manifiesto de barras.
- Hash de los datos.
- Procedencia y versión de los sectores.
- Fechas `as_of` y `retrieved_at`.
- ADV20 y divisa.
- Huecos y datos excluidos.
- Parámetros congelados.
- Hash de estrategia.
- Hash de política.
- Resultados de auditorías PIT y causalidad.
- Incidencias y pruebas omitidas.
- Identidad del código: commit SHA, versión de paquete, estado dirty/limpio, migración/esquema.
- Enlace o descarga del JSON de evidencia y de la exportación UI.

### 7.3 Reglas

- Si falta evidencia obligatoria, el estudio se muestra como incompleto/no validado y se enumeran los campos faltantes.
- Un estudio bloqueado por PIT muestra el motivo y los controles afectados; no se presenta como evidencia completa.
- Los códigos técnicos originales quedan disponibles en un detalle plegable, con etiqueta comprensible en el primer nivel.
- Los hashes y manifiestos se muestran sin secretos.

## 8. Contrato de datos para la UI

Propuesta de modelo de vista para estudios (a implementar en fase posterior; no se crea código en esta fase):

```ts
type StudyValidationStatus =
  | "PASS"
  | "FAIL"
  | "INCONCLUSIVE"
  | "NOT_RUN"
  | "BLOCKED";

type StudyRunStatus =
  | "queued"
  | "running"
  | "completed"
  | "failed"
  | "cancelled";

type StudyMetric = number | null;

type StudyViewModel = {
  schemaVersion: "dia-d-study-view-v1";
  studyId: string;
  createdAt: string | null;
  code: {
    sha: string | null;
    packageVersion: string | null;
    dirty: boolean | null;
  } | null;
  period: { t0: string | null; t1: string | null; timezone: string | null } | null;
  universe: string[] | null; // null = no disponible; [] = medido y vacío
  validationStatus: StudyValidationStatus;
  runStatus: StudyRunStatus;
  validationReason: string | null;
  dataQuality: {
    barsManifestHash: string | null;
    sectorPitStatus: StudyValidationStatus | null;
    sectorPitGaps: string[] | null;
    adv20Coverage: StudyMetric;
    currency: string | null;
  } | null;
  metrics: Record<string, StudyMetric>;
  positions: Record<string, number> | null; // null != {}
  fills: unknown[] | null; // null != []
  diagnostics: {
    vetoReasonCodes: string[] | null;
    skippedSignals: number | null;
    deferredOperations: number | null;
    valuationErrors: string[] | null;
    dataGaps: string[] | null;
    persistenceIncidents: string[] | null;
    omittedTests: string[] | null;
    declaredGaps: string[] | null;
  } | null;
  evidence: {
    checks: StudyCheck[];
    notMeasured: string[];
    manifest: Record<string, unknown> | null;
  } | null;
};
```

Reglas del contrato:

1. **Ausencia frente a cero:** un campo ausente o `null` significa «Sin dato»; `0` significa cero medido; `[]`/`{}` significan colección medida vacía.
2. **Métricas no calculables:** `null`; nunca se convierten en `0` en el parser ni en el render.
3. **Fecha de referencia:** la fecha de referencia del servidor debe ser explícita, con zona horaria y calendario de mercado; el cliente no fija el final histórico con el reloj UTC del navegador.
4. **Cuenta:** todo estado de estudio está aislado por cuenta; un cambio de cuenta limpia o re-keya los datos antes de renderizar los de la nueva cuenta.
5. **Curva vacía:** un run `completed` con curva vacía debe mostrar resumen terminal, advertencia de resultado incompleto y exportación; no ocultar métricas, errores, gaps ni exportación.
6. **Modo B:** las advertencias `mode_b_without_research_trials` y `lab_pool_singleton_no_competition` deben ser visibles junto al resultado y en la exportación; no se presenta como validación walk-forward competitiva normal.
7. **Exportación:** el JSON exportado es la misma evidencia mostrada, con identidad completa, `inputHash`, `bindingContext`, `bindingContextDigest`, estrategia, política, divisa, gaps y `notMeasured`.
8. **Divisa:** se muestra la divisa declarada del study/run en cabecera, curva, caja, equity, precios, comisiones y exportación; si falta, «Sin dato».

## 9. Reutilización y estado actual de componentes existentes

La implementación futura debe reutilizar y corregir, no duplicar:

- `apps/web/src/features/auto-sim-walk/sim-walk-model.ts`: lectores fail-closed; hoy convierte ausencias en `[]`/`{}` en varios puntos y no conserva `inputs`, `bindingContext`, `bindingContextDigest`, `inputHash`, manifiestos ni parte de `marks`/`queuedFills`/cupos. Debe evolucionar conforme a la sección 8.
- `apps/web/src/features/auto-sim-walk/value-dia-d-simulator.tsx`: reproductor y resumen terminal; deben separarse para que una curva vacía no oculte métricas/errores, y debe aislarse por cuenta y recibir fecha de referencia del servidor.
- `apps/web/src/features/auto-sim-walk/sim-walk-compare.tsx`: antecedente de comparador; hoy usa claves `totalReturn`/`maxDrawdown` frente a `netReturnPct`/`maxDrawdownPct` del backend. El comparador de estudios debe usar el contrato correcto y no heredar esta desalineación.
- `apps/web/src/features/backtests/optimize-walk-forward-report.tsx` y `optimize-cpcv-report.tsx`: antecedentes de presentación walk-forward/CPCV; reutilizar semántica sin mezclar estudios de backtest con estudios DÍA-D.
- `apps/web/src/features/research/`: paneles de laboratorio y trials; sirven de contexto para el producto LABORATORIO, pero los estudios DÍA-D deben mantener su propia identidad, periodo, política y estado de validación.

El centro de estudios no debe presentar como equivalentes el walk-forward de calibración de ciclos PAPER, el Modo B de Sim Walk y un estudio de comparación de estrategias completo.

## 10. Matriz de mensajes de estado

| Situación | Mensaje de primer nivel | No debe mostrarse |
| --- | --- | --- |
| Estudio sin datos | «Sin datos» | Rentabilidad `0` o gráfico vacío como resultado válido |
| Estudio incompleto | «Estudio incompleto: falta X, Y» | «Completado correctamente» |
| Estrategia no evaluada | «No evaluada» | Ranking, posición o medalla |
| PIT bloqueado | «PIT bloqueado: faltan registros sectoriales históricos verificables» + controles afectados | «Simulación superada» |
| Causalidad no ejecutada | «Causalidad no ejecutada» | «Sin lookahead verificado» |
| Comparación de periodos distintos | «No son directamente comparables» + diferencias | Tabla comparativa sin advertencia |
| Posiciones abiertas | P&L realizado y no realizado separados | Mezclar ambos en un único P&L sin desglose |
| Cambio de cuenta | Datos de la cuenta activa o «Cargando» | Datos o política de la cuenta anterior |
| Estudio bloqueado por Gate 0 | «Bloqueado» + motivo + fecha de referencia | Rentabilidad histórica presentada como válida |
| Exportación JSON | «Exportar evidencia» | Export distinto de lo mostrado |

## 11. Accesibilidad, idioma y presentación

- Navegación completa por teclado en pestañas, tablas, selects, botones y gráficos con alternativa textual/tabular.
- Roles y etiquetas ARIA coherentes con los patrones existentes de `auto-analisis-page.tsx`; foco visible y gestión de foco al cambiar de pestaña.
- Contraste suficiente y sin depender solo del color para indicar estados (texto/icono/etiqueta).
- Los importes incluyen divisa declarada; los porcentajes indican si son netos o brutos.
- Los códigos internos se traducen a lenguaje comprensible; el código original queda en «Datos técnicos» plegable.
- Responsive verificado en 1366×768, 1600×900, 1920×1080 y tablet.
- Estado vacío, carga, error y parcial claramente diferenciados; nunca un esqueleto de carga confundido con datos.

## 12. Criterios de aceptación de la especificación

La especificación se considera lista para implementación cuando:

1. Las cinco pantallas tienen contenido, estados, mensajes y reglas de comparación definidos.
2. Los contratos distinguen `null`/ausente de cero y de colección vacía.
3. Un estudio bloqueado o incompleto no puede presentarse como completado correctamente.
4. La advertencia de Modo B sin pool competitivo es visible junto al resultado y en la exportación.
5. El cambio de cuenta no mezcla datos ni políticas.
6. La exportación JSON coincide con la evidencia mostrada.
7. La fecha de referencia no depende del reloj del navegador.
8. Se documenta explícitamente qué componentes actuales deben corregirse y no duplicarse.

No se implementa ninguna pantalla, endpoint ni cambio de navegación en esta fase.

## 13. Referencias

- [Matriz de aceptación DÍA-D](matriz-aceptacion-dia-d-2026-12-15.md)
- [Matriz de pruebas integrales](matriz-pruebas-integrales-dia-d-2026-12-15.md)
- [Protocolo de comparación de estrategias](protocolo-comparacion-estrategias-2026-12-15.md)
- [Contrato del Campaign Runner](contrato-campaign-runner-dia-d-2026-12-15.md)
- [Sim Walk model](../../apps/web/src/features/auto-sim-walk/sim-walk-model.ts)
- [Simulador DÍA-D](../../apps/web/src/features/auto-sim-walk/value-dia-d-simulator.tsx)
- [Comparador Sim Walk](../../apps/web/src/features/auto-sim-walk/sim-walk-compare.tsx)
- [Página Análisis AUTO](../../apps/web/src/features/auto/auto-analisis-page.tsx)
