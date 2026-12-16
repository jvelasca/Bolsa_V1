# Matriz de pruebas UI del centro de estudios (Vitest y Playwright)

- **Fecha:** 2026-12-15
- **Naturaleza:** matriz de planificación y aceptación de pruebas. **Solo documentación: no implementa tests, no ejecuta pruebas, no modifica código ni el plan.**
- **Base local de referencia:** `2c12e364`, árbol dirty.
- **Prerrequisito:** Gate 0 **NO SUPERADO**; PIT **BLOCKED** por ausencia de los 81 registros sectoriales históricos verificables.
- **Alcance:** demostrar que la UI del centro de estudios interpreta correctamente los datos, no engaña con resultados incompletos o bloqueados, exporta evidencia fiel y se comporta de forma accesible y utilizable.

## 1. Estrategia de pruebas por capas

| Capa | Herramienta | Qué acredita | Límite |
| --- | --- | --- | --- |
| Parser y modelo | Vitest | Distinción ausencia/null/cero/colección vacía, fechas, métricas, hashes, comparabilidad | No acredita render ni integración |
| Componentes | Vitest + Testing Library | Estados, mensajes, tablas, gráficos, exportación, aislamiento por cuenta | Datos de fixture; no acredita worker real |
| E2E mock | Playwright con API interceptada | Flujos de interacción, polling, navegación, responsividad, accesibilidad | Datos fabricados; no acredita correspondencia con backend real |
| E2E real | Playwright contra backend aislado con worker real | Flujo extremo a extremo con datos PIT reales | **Bloqueado** hasta Gate 0 `PASS` y entorno aislado |

Reglas transversales:

- Separar siempre fixtures `synthetic` de aceptación `real`; un E2E mock no puede marcar Gate 5 ni declarar aceptada la operativa real.
- Un test omitido, bloqueado o no ejecutado no suma como superado.
- Las pruebas de UI no escriben órdenes reales, posiciones reales, política activa ni journal real.
- Todo test de importes debe declarar la divisa esperada y no inferirla del navegador.
- Los estados visuales deben comprobar texto comprensible, no solo color o icono.

## 2. Matriz Vitest — contrato de datos y estados

| ID | Grupo | Escenario | Comportamiento esperado | Fixture / datos | Herramienta |
| --- | --- | --- | --- | --- | --- |
| UI-DATA-01 | Ausencia vs cero | Estudio sin datos / campo ausente / `null` | Mostrar «Sin datos»; no rentabilidad `0` ni gráfico como resultado válido | Payload sin `metrics`, con `metrics: null`, con campos ausentes | Vitest |
| UI-DATA-02 | Cero medido | Métrica o colección medida con valor `0` / `{}` / `[]` | Mostrar `0` o «0 posiciones/fills/vetos»; distinguir de ausencia | `positions: {}`, `fills: []`, `vetoReasonCodes: []`, métricas `0` | Vitest |
| UI-DATA-03 | Valores inválidos | `NaN`, infinito, string numérico inválido, tipo incorrecto | No renderizar como número válido; tratar como no disponible con advertencia en detalle técnico | Payloads corruptos | Vitest |
| UI-DATA-04 | Estudio incompleto | Faltan barras, sector PIT, métricas o checks | Mostrar información disponible y lista explícita de faltantes; estado incompleto | `StudyViewModel` parcial | Vitest |
| UI-DATA-05 | Estrategia no evaluada | Estrategia sin estudio ejecutado o `validationStatus: NOT_RUN` | Mostrar «No evaluada»; sin ranking, posición ni medalla | Lista con estrategias evaluadas y no evaluadas | Vitest |
| UI-DATA-06 | PIT bloqueado | Estudio con `validationStatus: BLOCKED` y motivo PIT | Mostrar «Bloqueado» y motivo; indicar controles afectados; no mostrar como completado | Estudio bloqueado con `sectorPitGaps` | Vitest |
| UI-DATA-07 | Causalidad no ejecutada | Check de causalidad `NOT_RUN` | Mostrar «Causalidad no ejecutada»; no afirmar «sin lookahead verificado» | Check `NOT_RUN` | Vitest |
| UI-DATA-08 | Comparación de periodos distintos | Dos estudios con `t0`/`t1`, universo, benchmark o costes diferentes | Advertencia visible «No son directamente comparables» y panel de diferencias | Dos estudios con periodos distintos | Vitest |
| UI-DATA-09 | Posiciones abiertas | Estudio con posiciones abiertas y operaciones cerradas | Separar P&L realizado y no realizado; no presentar posición abierta como operación cerrada | Posiciones abiertas + round-trips cerrados | Vitest |
| UI-DATA-10 | Sin precio de valoración | Posición sin mark válido | Mostrar «Sin dato» en valoración/P&L no realizado y hueco declarado; no inventar valor | `marks` ausentes/`null` | Vitest |
| UI-DATA-11 | Cambio de cuenta | Cambio de cuenta activa con estudio cargado o polling activo | Limpiar/aislar datos y política antes de renderizar; nunca mostrar datos de la cuenta anterior | Cuenta A → cuenta B | Vitest |
| UI-DATA-12 | Exportación JSON | Descargar/exportar estudio visible | JSON coincide con la evidencia mostrada; incluye identidad, hashes, inputs, frozen, divisa, gaps y `notMeasured` | Estudio completo y estudio parcial | Vitest |
| UI-DATA-13 | Curva vacía | Run `completed` con `dailyCurve: []` y métricas/errores | Mostrar resumen terminal, advertencia de resultado incompleto y exportación; no ocultar datos | Run completed con curva vacía | Vitest |
| UI-DATA-14 | Modo B sin competencia | `mode_b_without_research_trials` o `lab_pool_singleton_no_competition` | Advertencia principal junto al resultado y en exportación; no presentar como validación competitiva normal | Gaps de Modo B | Vitest |
| UI-DATA-15 | Modo B competitivo | Pool competitivo N>1 | Mostrar etiqueta/competencia con honestidad; no confundir con LAB CPCV/PBO completo | Estudio con pool competitivo | Vitest |
| UI-DATA-16 | Divisa | Estudio con divisa EUR / sin divisa | EUR visible en cabecera, curva, caja, equity, precios, comisiones y exportación; si falta, «Sin dato» | `currency: "EUR"` y `currency: null` | Vitest |

## 3. Matriz Vitest — pantallas y componentes

| ID | Pantalla | Escenario | Comportamiento esperado |
| --- | --- | --- | --- |
| UI-S1-01 | Centro de estudios | Lista de estudios con estados `PASS`, `BLOCKED`, `INCONCLUSIVE`, `NOT_RUN`, `running` | Cada estado se muestra con etiqueta comprensible; bloqueado no parece completado |
| UI-S1-02 | Centro de estudios | Conteo de pruebas | Superadas, fallidas, inconclusas, no ejecutadas y bloqueadas se muestran separadas; omitidas no cuentan como superadas |
| UI-S1-03 | Centro de estudios | Sin estudios | Estado vacío «Sin datos» con explicación; sin filas ficticias ni ceros |
| UI-S1-04 | Centro de estudios | Fecha de ejecución | Se muestra con zona horaria declarada; si falta, «Sin dato» |
| UI-S2-01 | Análisis detallado | Métricas principales | Rentabilidad neta, CAGR, drawdown, Sharpe, Sortino, Profit Factor, operaciones y exposición con «Sin dato» cuando no disponibles |
| UI-S2-02 | Análisis detallado | Gráficos equity/drawdown/exposición | Tres gráficos sincronizados por cursor temporal; huecos marcados, sin interpolación inventada |
| UI-S2-03 | Análisis detallado | Periodos y regímenes | Mensual, anual, regímenes, días sin operaciones y periodos sin datos suficientes; `null` no se muestra como `0` |
| UI-S2-04 | Análisis detallado | Tabla de operaciones | Fecha entrada/salida, instrumento, estrategia, precio, cantidad, costes, P&L bruto/neto, motivos traducidos y resultado |
| UI-S2-05 | Análisis detallado | Diagnóstico | Motivos de veto, señales no ejecutadas, operaciones diferidas, errores de valoración, huecos, liquidez e incidencias de persistencia |
| UI-S2-06 | Análisis detallado | Códigos internos | Primer nivel traducido; código original accesible en «Datos técnicos» plegable |
| UI-S3-01 | Comparador | Selección de varias estrategias | Tabla comparativa con guiones/«Sin dato» para no disponibles; nunca `0` |
| UI-S3-02 | Comparador | Estrategia no evaluada | No recibe ranking ni posición |
| UI-S3-03 | Comparador | Curvas superpuestas | Leyenda, divisa, huecos y series incompletas distinguidas |
| UI-S3-04 | Comparador | Diferencias de condiciones | Panel de diferencias y advertencia de no comparabilidad |
| UI-S4-01 | Walk-forward | Ventanas de entrenamiento/test | Diagrama o tabla accesible con periodos, candidata, rentabilidad OOS, drawdown, operaciones, costes, calidad y cambios de candidata |
| UI-S4-02 | Walk-forward | Estudio bloqueado o sin ventanas | Estado bloqueado/sin datos; no mostrar ventanas ficticias como resultados reales |
| UI-S5-01 | Evidencias | Evidencia completa | Manifiesto de barras, hashes, procedencia de sector, `as_of`/`retrieved_at`, ADV20, divisa, huecos, parámetros congelados, hashes de estrategia/política y auditorías |
| UI-S5-02 | Evidencias | Evidencia incompleta | Lista de campos faltantes; estado no validado; no presentar resultado económico como estudio validado |
| UI-S5-03 | Evidencias | Hash/JSON visible y exportado | Coincidencia exacta entre lo mostrado y el JSON exportado; sin secretos |

## 4. Matriz Vitest — fechas, cuenta, acceso y rendimiento

| ID | Grupo | Escenario | Comportamiento esperado |
| --- | --- | --- | --- |
| UI-DATE-01 | Fechas | Cambio de día con pantalla abierta | La fecha de referencia se actualiza o se receba del servidor; no queda obsoleta |
| UI-DATE-02 | Fechas | UTC vs hora local | El payload y la UI usan la fecha de referencia del servidor con zona horaria declarada; no dependen del reloj UTC del navegador |
| UI-DATE-03 | Fechas | Año bisiesto / fecha imposible | Validación correcta; no se genera una fecha inválida ni se desplaza el día |
| UI-ACC-01 | Accesibilidad | Teclado | Tabs, tablas, selects, botones y gráficos navegables por teclado con foco visible |
| UI-ACC-02 | Accesibilidad | Lector de pantalla | Roles, etiquetas ARIA, nombres accesibles en controles y estados anunciados; no depender solo del color |
| UI-ACC-03 | Accesibilidad | Contraste y foco | Contraste suficiente y foco visible en todos los controles interactivos |
| UI-ACC-04 | Accesibilidad | Tablas y controles | Cabeceras de tabla correctas, controles etiquetados y estados deshabilitados explicados |
| UI-RESP-01 | Responsive | 1366×768, 1600×900, 1920×1080 y tablet | Sin solapamientos, cortes ni controles inaccesibles; tablas y gráficos utilizables |
| UI-PERF-01 | Rendimiento | 1.000 operaciones | Tabla usable (paginación/virtualización o equivalente) sin bloquear la interfaz |
| UI-PERF-02 | Rendimiento | 2.000 días de curva | Gráficos renderizan y responden sin bloquear la interfaz; cursor y polling no degradan la experiencia |
| UI-PERF-03 | Rendimiento | Curvas de 250, 1.000 y 2.000 días | Comparación estable, sin errores ni cuelgues; tiempos dentro del presupuesto acordado antes de implementar |

Nota de rendimiento: el presupuesto numérico (por ejemplo, tiempo de render o tamaño máximo de payload) debe fijarse y ratificarse antes de implementar las pruebas para evitar umbrales arbitrarios o inestables en CI.

## 5. Matriz Playwright — E2E mock y flujos prioritarios

| ID | Escenario | Precondición | Acciones | Comportamiento esperado |
| --- | --- | --- | --- | --- |
| E2E-UI-01 | Estudio sin datos | API mock devuelve lista vacía o estudio sin resultados | Abrir centro de estudios | «Sin datos»; ninguna rentabilidad `0` ni gráfico como resultado válido |
| E2E-UI-02 | Estudio bloqueado por PIT | API mock devuelve estudio `BLOCKED` con motivo PIT | Abrir detalle y evidencias | Estado bloqueado visible junto al resultado; motivo y controles afectados; no aparece como completado correctamente |
| E2E-UI-03 | Estudio incompleto con estado `completed` | Run `completed` con `dailyCurve: []`, métricas/errores parciales y gaps | Abrir detalle y exportar | Resumen terminal visible; advertencia de resultado incompleto; no se presenta como simulación normal completa; export incluye huecos |
| E2E-UI-04 | Comparación de periodos distintos | Dos estudios mock con periodos/universo distintos | Seleccionar ambos en comparador | Advertencia «No son directamente comparables» y diferencias visibles |
| E2E-UI-05 | Cambio de cuenta durante run en curso | Cuenta A con run activo; cambiar a cuenta B | Cambiar cuenta mientras hay polling | No aparece información de A ni política guardada de A; polling/estado se aísla o re-keya |
| E2E-UI-06 | Modo B singleton | Estudio mock con `lab_pool_singleton_no_competition` | Abrir detalle y exportar | Advertencia principal de ausencia de competencia; presente en exportación |
| E2E-UI-07 | Posiciones abiertas | Estudio con posiciones abiertas y operaciones cerradas | Abrir análisis y exportar | P&L realizado y no realizado separados; posiciones abiertas no se listan como operaciones cerradas |
| E2E-UI-08 | Exportación JSON | Estudio completo | Pulsar exportar y comparar archivo con evidencia mostrada | JSON descargado coincide con lo mostrado; contiene identidad, hashes, inputs, frozen, divisa y gaps |
| E2E-UI-09 | 1.000 operaciones y 2.000 días | Fixture grande | Abrir análisis y navegar | UI utilizable; sin bloqueo prolongado; gráficos y tabla responden |
| E2E-UI-10 | Accesibilidad | Vitest/Playwright con axe si está disponible | Navegar por teclado y ejecutar comprobación de accesibilidad | Sin violaciones críticas; foco y nombres accesibles correctos |
| E2E-MOCK-BASE | Flujo existente de Sim Walk | Mock actual | Ejecutar `gp-e2e-value-dia-d-sim-mock.spec.ts` | Mantener cobertura de interacción y reproducción; declarar explícitamente que no corresponde a worker real |

## 6. Dos pruebas E2E prioritarias

### 6.1 E2E-PRI-01 — Ejecutar, cancelar y reanudar un estudio

- **Precondición:** entorno aislado de validación con API y worker de simulación de estudios disponibles; datos de fixture o PIT real según perfil; cuenta de validación dedicada; workers AUTO/PAPER en `OFF`.
- **Acciones:**
  1. Crear/iniciar un estudio desde la UI.
  2. Comprobar estado en cola/activo y progreso sin duplicar datos.
  3. Cancelar durante la ejecución.
  4. Verificar estado `cancelled`/coherente; nunca `completed`.
  5. Reanudar o relanzar según contrato aprobado y esperar finalización.
  6. Comparar el estado/resultado mostrado con el proceso persistido en backend.
- **Comportamiento esperado:**
  - la cancelación no deja el estudio marcado como completado;
  - la reanudación no duplica compras, ventas, fills ni asientos;
  - el resultado mostrado coincide con el artefacto persistido y con la exportación JSON;
  - el estudio con `profile: "synthetic"` se etiqueta como tal y no acredita PIT real;
  - con Gate 0 bloqueado, el perfil real no se ejecuta y permanece bloqueado.
- **Evidencia:** capturas, estado de red, identificador de estudio, artefacto persistido y exportación.

### 6.2 E2E-PRI-02 — Estudio terminado con resultados incompletos

- **Precondición:** API mock o entorno de prueba que devuelva un estudio con `runStatus: "completed"` pero con resultados incompletos (por ejemplo `dailyCurve: []`, métricas ausentes, checks `NOT_RUN`/`INCONCLUSIVE`, gaps PIT o de datos).
- **Acciones:**
  1. Abrir el centro de estudios y localizar el estudio.
  2. Abrir el análisis detallado y la pantalla de evidencias.
  3. Exportar la evidencia.
- **Comportamiento esperado:**
  - la UI no presenta el estudio como satisfactorio ni como simulación normal completa;
  - muestra advertencia de resultado incompleto y el estado real de validación;
  - las métricas ausentes se muestran como «Sin dato», no como `0`;
  - los errores, gaps y campos en `notMeasured` son visibles y aparecen en la exportación;
  - el estudio no recibe ranking ni etiqueta de estrategia validada.
- **Evidencia:** capturas, texto de advertencia, exportación JSON y comprobación de ausencia de mensajes de éxito engañosos.

## 7. Separación sintético/real y límites

- Las pruebas Vitest y Playwright mock con datos fabricados acreditan interpretación de datos, estados de UI, cálculos de presentación y flujos de interacción.
- No acreditan la correspondencia de métricas con el worker real, ni la validez del PIT, ni la rentabilidad/robustez histórica.
- Las pruebas E2E reales que impliquen un estudio completo con worker real y datos PIT reales quedan `NOT_RUN`/`BLOCKED` hasta Gate 0 `PASS` y entorno aislado; se corresponden con Gate 5 de la matriz de aceptación.
- Las pruebas de UI no pueden escribir en operativa real, política activa ni journal real, ni activar workers AUTO/PAPER.
- Un test omitido, saltado o bloqueado no puede mostrarse como superado.

## 8. Base existente y huecos

Pruebas/componentes existentes relacionados:

- `apps/web/src/features/auto-sim-walk/value-dia-d-simulator.test.tsx`
- `apps/web/src/features/auto-sim-walk/sim-walk-model.test.ts`
- `apps/web/src/features/auto-sim-walk/sim-walk-honesty.test.ts`
- `apps/web/src/features/auto-sim-walk/sim-walk-panel.test.tsx`
- `apps/web/src/features/auto-sim-walk/sim-walk-promote.test.tsx`
- `apps/web/src/features/auto/auto-analisis-page.tsx`
- `apps/web/e2e/gp-e2e-value-dia-d-sim-mock.spec.ts`
- `apps/web/e2e/gp-e2e-v28865-auto-axe-mock.spec.ts`

Huecos declarados:

- No existe todavía la pantalla de estudios ni sus tests específicos.
- Los parsers actuales deben corregirse para distinguir ausencia de cero/colección vacía y conservar evidencia completa; los tests de esta matriz deben cubrir esa corrección antes de dar por válida la pantalla.
- El E2E real de estudios con datos PIT y worker real no puede ejecutarse mientras Gate 0 permanezca bloqueado.
- La comparación de estudios requiere contrato de datos y API de estudios que aún no existen.

## 9. Criterios de cierre del Plan E (pruebas)

El Plan E se considera cerrado cuando:

1. La especificación funcional del centro de estudios está aprobada.
2. Existen y pasan las pruebas Vitest de contrato de datos, estados, pantallas, accesibilidad, responsive y rendimiento de la matriz.
3. Las pruebas Playwright mock cubren los flujos de estados y las dos pruebas E2E prioritarias; ninguna presenta un estudio bloqueado o incompleto como satisfactorio.
4. La exportación JSON coincide con la evidencia mostrada.
5. El cambio de cuenta está aislado y probado.
6. Las pruebas E2E reales quedan ejecutadas solo tras Gate 0 `PASS`, en entorno aislado y con evidencias completas; mientras tanto permanecen declaradas como pendientes/bloqueadas, no como superadas.

## 10. Referencias

- [Especificación funcional del centro de estudios](especificacion-ui-estudios-2026-12-15.md)
- [Matriz de aceptación DÍA-D](matriz-aceptacion-dia-d-2026-12-15.md)
- [Matriz de pruebas integrales](matriz-pruebas-integrales-dia-d-2026-12-15.md)
- [Protocolo de comparación de estrategias](protocolo-comparacion-estrategias-2026-12-15.md)
- [Contrato del Campaign Runner](contrato-campaign-runner-dia-d-2026-12-15.md)
- [E2E mock existente](../../apps/web/e2e/gp-e2e-value-dia-d-sim-mock.spec.ts)
