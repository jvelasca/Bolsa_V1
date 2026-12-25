# Dictamen recibido — aprendizaje ADR-058 — 2026-12-23

Texto recibido para contraste. El dictamen declara que la clasificación se refiere al alcance de la evidencia comunicada, no a una inspección independiente del repositorio.

La revisión permite llegar a una conclusión importante: ADR-058 ha avanzado sustancialmente en la medición y evaluación de los análisis, pero todavía no cumple íntegramente el requerimiento original de autoaprendizaje y optimización automática de la IA.

Hay que separar tres cuestiones que inicialmente estaban agrupadas: generar buenos análisis, medir si se cumplen y aprender de los resultados para mejorar los análisis futuros.

## 1. Matriz de cumplimiento de los requerimientos originales

Esta es la valoración contrastando los requisitos iniciales con el estado comunicado y la evidencia histórica disponible.

| Requerimiento original | Estado | Valoración |
| --- | --- | --- |
| Priorizar una única dirección operativa | Cumplido | La ficha propone una dirección y no funciona como un sistema de órdenes automáticas. |
| Proponer umbral de invalidación | Cumplido | Está integrado en el contrato de la ficha. |
| Proponer objetivos de precio | Cumplido | T1/T2 se calculan mediante los niveles pivot. |
| Medir si se alcanza el objetivo | Cumplido | Se evalúa sobre velas posteriores a la publicación. |
| Medir si se conserva el umbral | Cumplido | Existe seguimiento mediante cierres posteriores. |
| Detectar invalidación | Cumplido | Se contempla la regla de dos cierres consecutivos adversos. |
| Definir estados NEUTRO, EN CURSO y SIN OBJETIVO | Cumplido | El contrato actual resuelve los estados que originalmente estaban pendientes de definición. |
| Utilizar el pack multindicador ADR-058 | Cumplido | Según la evidencia comunicada, el motor calcula el pack y dispone de goldens independientes. |
| Obtener porcentajes de indicadores y medias | Cumplido | Se agrupan los votos por familias. |
| Evitar doble contabilización de precio/media | Cumplido | Los ratios se publican, pero no votan. |
| Utilizar los cuatro métodos pivot | Cumplido | Standard, Camarilla, Woodie y Fibonacci. |
| Evaluar la evolución de la tasa de acierto | Parcial | Hay medición histórica, pero no está demostrado que mejore de manera sostenida. |
| Autoaprendizaje permanente después de cada análisis | No cumplido | No existe todavía el bucle completo de aprendizaje y optimización descrito originalmente. |
| Adaptarse automáticamente a cada activo y régimen | No cumplido | No hay selección y optimización individual de indicadores acreditada. |
| Proponer mejoras, simularlas y validarlas | Parcial | Existe un laboratorio de propuestas y pruebas de umbrales, pero no el proceso completo de aprendizaje multivariable. |
| Integrar automáticamente mejoras validadas | No cumplido | La integración requiere puertas de control y ACK humano. |
| Evaluar canales de noticias y fundamentales mediante IA | No acreditado | Los goldens técnicos no demuestran la existencia de este subsistema. |
| Separar acierto técnico de rentabilidad económica | Cumplido | Se distingue la veracidad del análisis de la rentabilidad y del money management. |

La clasificación se refiere al alcance de la evidencia comunicada, no a una inspección independiente del repositorio.

## 2. El principal incumplimiento: autoaprendizaje

Este es el punto más importante de toda la revisión.

El requerimiento original decía:

> Todos los análisis (validados o invalidados) alimentan un motor de simulación. Este motor simula diferentes sugerencias de mejoras enviadas por la APP. Una vez validados los elementos, se integran en la operativa.

Eso describe un sistema de aprendizaje continuo con varias capacidades.

El bucle aprobado actualmente, por lo comunicado, se limita a probar umbrales, someter las propuestas a puertas de validación y exigir ACK humano.

No equivale al sistema solicitado.

### Qué debería hacer el sistema completo

1. Alimentación continua. Todos los análisis y sus resultados. Aciertos, errores, invalidaciones, objetivos, neutros e inconclusos.
2. Aprendizaje y diagnóstico. Identificación de patrones de error por activo, régimen, horizonte, dirección y familia de indicadores.
3. Generación de propuestas. Nuevos parámetros, interpretaciones y ponderaciones. Propuestas justificadas a partir de evidencia, no cambios arbitrarios.
4. Simulación comparativa. Motor de simulación histórico y fuera de muestra. Comparación con la versión vigente, costes, estabilidad y distintos regímenes.
5. Validación y supervisión. Puertas de calidad y ACK humano. Ninguna propuesta se promociona por superar una sola métrica.
6. Nueva versión controlada. Integración de mejoras aprobadas. Identidad inmutable, trazabilidad, comparación y posibilidad de rollback.

La característica fundamental es que el sistema debe aprender también de sus errores, no solamente de los análisis acertados.

Además, el aprendizaje debe ser silencioso en el sentido de que se ejecute en segundo plano sin exigir intervención continua del usuario. Eso no significa que pueda cambiar la estrategia activa sin autorización.

## 3. Los indicadores: ¿se está utilizando realmente lo solicitado?

Aquí conviene distinguir cuatro niveles:

| Nivel | Situación comunicada |
| --- | --- |
| Cálculo matemático de indicadores | Acreditado mediante goldens |
| Publicación de valores y ratios | Acreditada |
| Agrupación y ponderación por familias | Acreditada |
| Selección y optimización automática por activo y régimen | Pendiente |

Esto es especialmente importante porque el pack incluye indicadores que pueden medir fenómenos similares.

Por ejemplo:

- RSI, Stochastic y Williams %R: momentum y sobrecompra/sobreventa.
- MACD, TRIX, DEMA y TEMA: tendencias y momentum suavizado.
- Directional Movement, Aroon, Vortex, SuperTrend y PSAR: dirección y fortaleza de tendencia.
- SMA y EMA: estructura de medias y tendencia.

No sería correcto permitir que cinco indicadores correlacionados otorgasen cinco votos independientes sin controlar su redundancia.

La agrupación por familias es una decisión adecuada. Pero el siguiente nivel debe ser averiguar qué familias y qué combinaciones funcionan mejor para cada activo y régimen, sin optimizar sobre los mismos datos con los que se evalúan.

## 4. La tasa de éxito: una precisión fundamental

El requisito original es correcto: la tasa de acierto técnico no equivale a rentabilidad.

La APP debe mantener dos evaluaciones independientes:

A. Veracidad técnica

- ¿Acertó la dirección?
- ¿Se alcanzó T1?
- ¿Se conservó el umbral?
- ¿Se invalidó el análisis?
- ¿Qué fiabilidad tiene el análisis según el activo y el régimen?

B. Resultado económico

- Rentabilidad neta.
- Expectancy.
- Ratio beneficio/riesgo.
- Drawdown.
- Costes y deslizamientos.
- Exposición y duración.

Una estrategia con un 35 % de aciertos puede ser rentable y otra con un 90 % puede perder dinero.

Por eso, el aprendizaje debe intentar mejorar la calidad y consistencia del análisis, pero nunca perseguir una tasa de acierto aislada.

Tampoco debe prometerse que la tasa mejorará siempre: debe demostrarse mediante validación temporal fuera de muestra.

## 5. Qué falta realmente para completar el requerimiento

Los cuatro pendientes identificados siguen teniendo sentido, pero no todos tienen la misma importancia respecto al objetivo original.

| Prioridad funcional | Trabajo | Qué desbloquea |
| --- | --- | --- |
| 1 | Selección y optimización de indicadores | Adaptación real por activo y régimen |
| 2 | P2-A | Completar la validación técnica pendiente |
| 3 | Identidad inmutable y ACK | Trazabilidad de las mejoras aprobadas |
| 4 | Contrato temporal ZigZag y pivots | Evitar información retrospectiva y asegurar disponibilidad temporal |

Hay además una cuestión que no dejaría perder: el análisis fundamental mediante noticias. No lo daría por cumplido por el simple hecho de disponer de indicadores técnicos. Debe tener su propio contrato de fuentes, fechas de publicación y disponibilidad, interpretación y validación histórica.

## 6. Dictamen global

Cumplimiento parcial sustancial.

La ficha ADR-058 cumple el objetivo de medición técnica según la evidencia comunicada. El pack multindicador dispone de validación numérica independiente comunicada. Sin embargo, el requerimiento original de autoaprendizaje permanente, adaptación automática y optimización integral todavía no está implementado.

No confundir:

- Motor de análisis: desarrollado.
- Motor de medición: desarrollado.
- Motor de aprendizaje y optimización: incompleto.
- Integración controlada de mejoras: pendiente de completar.
- Análisis fundamental mediante noticias: no acreditado.

### Recomendación

No reabriría P0/P1 ni modificaría las fórmulas, los umbrales 60/40, T1 o AUTO.

Pero sí cambiaría la forma de plantear el siguiente gran objetivo: dejar de acumular validaciones del cálculo y empezar a construir y acreditar el motor de autoaprendizaje de ADR-058.

Ese motor debería tener un requisito rector:

> La APP debe aprender de cada análisis, identificar dónde falla, proponer mejoras, probarlas contra la versión vigente y demostrar que generalizan a datos no utilizados durante el aprendizaje. Solo entonces podrá solicitar autorización humana para integrarlas.

Así se respeta la premisa original: una IA que se adapta a los mercados y a cada activo, pero cuya evolución permanece bajo supervisión del usuario. Debe convertirse en un sistema de trading automático supervisado y gestionado por el usuario.
