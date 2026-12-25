# Protocolo de comparación y selección de estrategias

- **Fecha:** 2026-12-15
- **Naturaleza:** protocolo de investigación y aceptación. **Solo documentación: no implementa código, no ejecuta estudios, no modifica estrategias, políticas, workers ni el plan.**
- **Base local de referencia:** `2c12e364`, árbol dirty.
- **Prerrequisito duro:** Gate 0 **NO SUPERADO**; PIT **BLOCKED** por ausencia de los 81 registros sectoriales históricos verificables.
- **Principio rector:** que la aplicación supere sus tests no demuestra que una estrategia tenga ventaja estadística. Un resultado favorable no activa AUTO automáticamente.

## 1. Objetivo

Definir un protocolo reproducible para:

1. comparar estrategias candidatas bajo condiciones idénticas y congeladas;
2. evaluar su comportamiento fuera de muestra mediante walk-forward;
3. incorporar costes reales simulados y distintos regímenes de mercado;
4. validar estadísticamente los resultados;
5. emitir un dictamen explícito: estrategia prometedora, no concluyente, descartada o **ninguna estrategia validada**.

## 2. Condiciones de comparabilidad

Un estudio debe congelar antes de ejecutarse:

| Elemento | Contenido mínimo | Regla |
| --- | --- | --- |
| Universo | Lista explícita de instrumentos con identidad canónica y disponibilidad PIT | Mismo universo para todas las candidatas del estudio |
| Periodo | `t0`, `t1` y calendario de mercado | Mismas fechas y sesiones para todas las candidatas |
| Benchmark | Referencia declarada (por ejemplo, buy-and-hold del universo o benchmark explícito) | Mismo benchmark y método de cálculo |
| Condiciones de negociación | Horario de decisión, reloj PIT, ejecución D+1, política de gaps, liquidez y participación máxima | Idénticas para todas las candidatas |
| Costes | Comisiones, spread, slippage y política de costes | Idénticos y explícitos; nunca asumir coste cero |
| Política de cartera | Capital, exposición, correlación, concentración, cupos y reinversión | Congelada y trazable por hash |
| Datos | Export PIT, barras OHLCV, ADV20, divisas, huecos y procedencia | Versionados con hash y manifiesto |

Reglas de comparación:

- Dos estrategias solo pueden compararse directamente si comparten universo, periodo, benchmark, condiciones de ejecución y costes.
- Si existe alguna diferencia, debe declararse explícitamente y el comparador debe mostrarla; nunca se presenta como comparación homogénea.
- No se mezclan resultados de cuentas, políticas o estudios distintos.
- Las estrategias no evaluadas no reciben ranking ni posición.
- Un estudio bloqueado o incompleto no se presenta como simulación terminada correctamente.

## 3. Identidad y congelación de candidatas

Cada candidata debe registrar antes de la evaluación:

- identificador único y nombre visible;
- versión de estrategia y versión de paquete;
- indicadores y parámetros exactos congelados;
- fecha de creación y fecha de congelación;
- hash de configuración de la candidata;
- hash de la política de cartera aplicable;
- SHA del código evaluado y estado dirty/limpio;
- fuente y versión de los datos PIT;
- cualquier regla de selección o filtro aplicado.

Una vez iniciado el estudio, la candidata no puede modificarse. Cualquier cambio exige una nueva versión de candidata y un nuevo estudio; no se reutilizan resultados de la versión anterior como si fueran de la nueva.

## 4. Protocolo walk-forward

### 4.1 Regla de oro

El entrenamiento o selección de cada ventana usa **exclusivamente información disponible antes de la ventana de evaluación**. El periodo de test no se utiliza para ajustar parámetros, indicadores, umbrales, ranking ni selección de la candidata. No se reutilizan resultados futuros para mejorar retroactivamente una ventana pasada.

### 4.2 Ventanas

Se usan ventanas crecientes o deslizantes predefinidas en el manifiesto del estudio. Ejemplo conceptual (no representa resultados reales):

| Ventana | Entrenamiento | Evaluación fuera de muestra |
| --- | --- | --- |
| 1 | 2021–2022 | 2023 |
| 2 | 2022–2023 | 2024 |
| 3 | 2023–2024 | 2025 |
| 4 | 2024–2025 | 2026 |

Requisitos:

- Las ventanas de evaluación no se solapan entre sí y son posteriores a su entrenamiento.
- Debe existir al menos un mínimo declarado de ventanas y de muestra por ventana; si no se alcanza, el resultado es `INCONCLUSIVE` o `NOT_RUN`, no `PASS`.
- Para cada ventana se registra: candidata seleccionada antes de la evaluación, identidad y hash, periodo de entrenamiento, periodo de test, rentabilidad fuera de muestra, drawdown, operaciones, costes, calidad de datos y resultado.
- Si la candidata cambia entre ventanas, se registra el cambio y el motivo; no se oculta ni se reescribe la historia.
- Para series con solapamiento temporal debe declararse la política de embargo/purga si aplica y respetarse en la evaluación.
- No se permite seleccionar retrospectivamente la ventana o el pliegue que mejor resultado da.

### 4.3 Relación con la infraestructura existente

- `scripts/research/auto_replay_battery.py` implementa el replay OOS `statistical_oos_v1` y la calibración walk-forward `walk_forward_calibration_v1` sobre ciclos PAPER; es una base reutilizable para el protocolo estadístico fuera de muestra, pero no sustituye la campaña DÍA-D ni acredita el estudio por sí solo.
- El Modo B de Sim Walk es una reselección semanal PIT de un pool top-K de `research_trials` con `trial_score_cpcv_v1` (CPCV ligera) y penalización K; **no es** el laboratorio completo de optimización, CPCV ni PBO. Debe declararse esta diferencia y no presentar Modo B como validación walk-forward competitiva normal si el pool es singleton.
- Las vistas `optimize-walk-forward-report.tsx` y `optimize-cpcv-report.tsx` del área de backtests son antecedentes de presentación; el centro de estudios debe reutilizar su semántica sin duplicar cálculos ni mezclar estudios de backtest con estudios DÍA-D.
- El protocolo es independiente de que la infraestructura anterior esté aprobada para producción; no autoriza su activación operativa.

## 5. Costes y condiciones de ejecución

Toda métrica debe calcularse después de costes según la política congelada del estudio:

- comisiones explícitas por operación;
- spread de compra/venta cuando aplique;
- slippage según modelo declarado;
- participación máxima y liquidez ADV20;
- política de gaps y precio de ejecución;
- costes de salida y de venta parcial;
- diferenciación entre costes de referencia del simulador (`REFERENCE_COSTS`, `net_reference_costs`) y costes reales de broker; no presentar los primeros como costes reales de un broker.

Reglas:

- El coste por operación debe informarse y ser trazable por fill.
- Un estudio sin costes declarados no puede declarar rentabilidad neta ni comparar con otro que sí los incluya.
- Los costes se aplican una sola vez y coinciden con la conciliación contable.

## 6. Periodos y regímenes

Se evalúan, cuando exista muestra suficiente:

- rentabilidad por periodo mensual y anual;
- resultados por régimen: tendencia alcista, tendencia bajista, lateral y alta volatilidad;
- días sin operaciones;
- periodos sin datos suficientes;
- concentración temporal y dependencia de un único régimen.

Reglas:

- El régimen debe definirse con datos disponibles en la fecha de decisión, sin usar información futura.
- Si un régimen no tiene muestra suficiente, la métrica se marca como no disponible (`null` o ausencia declarada), nunca como cero.
- Una estrategia que obtiene rentabilidad superior concentrada en un único régimen debe quedar reflejada como tal en el dictamen; no puede ocultarse por el resultado agregado.
- La estabilidad entre periodos y regímenes forma parte de la regla de selección, no es un informe opcional.

## 7. Métricas

| Métrica | Qué mide | Regla de presentación |
| --- | --- | --- |
| Rentabilidad neta | Resultado después de todos los costes | `null` si no hay datos o costes completos |
| CAGR | Crecimiento anualizado compuesto | Requiere periodo válido y equity inicial > 0 |
| Maximum Drawdown | Peor caída desde máximos | `null` si no hay curva válida |
| Sharpe | Rentabilidad ajustada por volatilidad (rf declarada) | Declarar `rf`; `null` si muestra insuficiente |
| Sortino | Rentabilidad ajustada por volatilidad negativa | `null` si no hay muestra suficiente |
| Profit Factor | Ganancias brutas / pérdidas brutas | `null` si no hay operaciones cerradas o denominador inválido |
| Expectancy | Resultado medio por operación | `null` sin operaciones suficientes |
| Win Rate | Porcentaje de operaciones ganadoras | `null` sin muestra suficiente |
| Exposición media | Capital realmente comprometido | Requiere curva/posiciones válidas |
| Turnover | Rotación de cartera | Declarar definición y periodo |
| Coste por operación | Impacto de ejecución | Agregado y trazable por fill |
| Estabilidad | Consistencia entre periodos y regímenes | Criterio preregistrado, no impresión visual |

No se rellena con cero una métrica no calculable. Un valor medido igual a cero se muestra como `0`; un valor ausente se muestra como «Sin dato» en la UI y como `null`/ausencia en el artefacto.

## 8. Validación estadística

Se exige como mínimo, cuando la muestra lo permita:

1. **Muestras independientes:** separación clara entre entrenamiento y evaluación; no contar el mismo periodo dos veces como muestras distintas.
2. **Autocorrelación:** evaluar dependencia serial de retornos/resultados; no tratar observaciones solapadas como independientes.
3. **Tamaño efectivo de muestra:** declarar tamaño nominal, tamaño efectivo y método de cálculo; usar el efectivo para la inferencia.
4. **Intervalos de confianza:** intervalos bootstrap o método declarado para métricas clave (por ejemplo, Sharpe, retorno, drawdown o expectancy), con nivel y número de remuestreos fijados antes del estudio.
5. **Cobertura:** declarar cobertura de los intervalos cuando se evalúen; no presentar un intervalo como concluyente si la muestra es insuficiente.
6. **Múltiples pruebas:** si se comparan muchas candidatas o variantes, corregir o declarar el riesgo de sobreajuste; valorar CPCV/PBO ya disponibles en el laboratorio como evidencia complementaria, declarando su método y límites.
7. **Muestra mínima:** fijar antes del estudio el mínimo de ventanas, operaciones cerradas y observaciones por régimen; por debajo, el veredicto es no concluyente.

## 9. Regla de selección preregistrada

La regla y sus umbrales deben quedar congelados en el manifiesto del estudio antes de ejecutarlo. No pueden rebajarse después de ver resultados; si no se aprueban previamente, no se emite selección.

Propuesta inicial de criterios, a ratificar antes del primer estudio real:

| Dimensión | Criterio propuesto | Si no se cumple |
| --- | --- | --- |
| Muestra | Al menos 2 ventanas OOS independientes y 32 operaciones cerradas OOS por candidata, salvo mínimo justificado y congelado | No concluyente; no apta para selección |
| Rentabilidad neta | Rentabilidad neta OOS > 0 después de costes | Descartada o no concluyente según evidencia |
| Riesgo | Maximum Drawdown OOS dentro del límite congelado de la política (propuesta: no superar el límite de riesgo declarado para la cartera; a fijar antes del estudio) | Descartada |
| Sharpe / Sortino | Sharpe OOS > 0 y cota inferior del intervalo de confianza al 95% > 0 (Sortino coherente como apoyo) | No concluyente o descartada |
| Profit Factor / Expectancy | Profit Factor > 1,2 y Expectancy > 0 en OOS | Descartada |
| Estabilidad | Al menos 60% de ventanas OOS con rentabilidad neta positiva y sin dependencia exclusiva de un único régimen o instrumento | No concluyente |
| Costes | Coste por operación calculado y aplicado; resultado neto verificable | No evaluable / no concluyente |
| Comparación | Supera al benchmark y a las alternativas bajo las mismas condiciones, o se declara explícitamente por qué no es comparable | No concluyente |

Umbrales numéricos:

- Los valores anteriores son una **propuesta de partida**, no una validación ni una invitación a relajar controles. Deben ser aprobados y congelados antes de ejecutar el primer estudio real.
- No se permite cambiar el umbral a posteriori para convertir una candidata en ganadora.
- Si ninguna candidata supera todos los criterios aplicables, el dictamen del estudio es **«ninguna estrategia validada»**. No se elige la «menos mala» por defecto.
- La estrategia ganadora debe superar riesgo, robustez, muestra y estabilidad fuera de muestra; una rentabilidad superior con drawdown desproporcionado o dependencia de un único régimen no basta.

## 10. Dictamen y salida del estudio

El dictamen por candidata solo admite:

- **Prometedora:** cumple todos los criterios preregistrados con evidencia completa; queda pendiente de revisión humana y no activa AUTO.
- **No concluyente:** existe señal pero la evidencia, muestra, cobertura o estabilidad es insuficiente.
- **Descartada:** incumple un criterio eliminatorio (por ejemplo, rentabilidad neta negativa o riesgo fuera de límite).
- **No evaluada:** no se ejecutó o no cumple prerrequisito; sin ranking.

Y el dictamen global del estudio puede ser una estrategia prometedora, ninguna estrategia validada, no concluyente o bloqueado. En ningún caso un dictamen de estudio activa AUTO/PAPER, autoriza merge o habilita dinero real.

El informe debe incluir:

- manifiesto del estudio con condiciones congeladas;
- identidad y hash de cada candidata;
- ventanas walk-forward y resultados por ventana;
- métricas agregadas y por régimen/periodo;
- costes y trazabilidad;
- validación estadística;
- comparación con benchmark y alternativas;
- limitaciones, datos faltantes y pruebas no ejecutadas;
- veredicto conforme a la regla preregistrada.

## 11. Evidencias y relación con el Campaign Runner

Los estudios se ejecutan como suite de estrategia dentro del Campaign Runner descrito en [contrato del Campaign Runner](contrato-campaign-runner-dia-d-2026-12-15.md):

- `profile: "real"` exige Gate 0 `PASS`; con Gate 0 bloqueado el estudio permanece `BLOCKED`.
- `profile: "synthetic"` puede probar el instrumento y los cálculos, pero no demuestra ventaja histórica ni sustituye al PIT real.
- Las evidencias son inmutables y se enlazan con el centro de estudios de la UI.
- Los resultados deben ser reproducibles a partir de datos, configuración y código congelados; cualquier diferencia de reloj o entorno queda fuera de los hashes de reproducibilidad.

## 12. Límites y no-goals

- Este documento no implementa el laboratorio de investigación ni modifica el Modo B, el simulador, la política de cartera o los workers.
- No declara que ninguna estrategia existente tenga ventaja; no hay estrategia validada mientras Gate 0 esté bloqueado y no exista estudio real ejecutado.
- No rebaja controles ni umbrales para obtener un resultado favorable.
- No autoriza activación de AUTO/PAPER, merge de la PR #132, ni operativa con dinero real.
- No sustituye la revisión humana de los resultados.

## 13. Referencias

- [Matriz de aceptación DÍA-D](matriz-aceptacion-dia-d-2026-12-15.md)
- [Contrato del Campaign Runner](contrato-campaign-runner-dia-d-2026-12-15.md)
- [Matriz de pruebas integrales](matriz-pruebas-integrales-dia-d-2026-12-15.md)
- [Replay/walk-forward AUTO](../../scripts/research/auto_replay_battery.py)
- [Informe walk-forward UI](../../apps/web/src/features/backtests/optimize-walk-forward-report.tsx)
- [Informe CPCV UI](../../apps/web/src/features/backtests/optimize-cpcv-report.tsx)
- [ADR-056 DÍA-D Sim Walk](../adr/056-dia-d-sim-walk.md)
