# Dictamen recibido — MEJORA EMPÍRICA NO DEMOSTRADA sobre `3cab643b` (2026-12-28)

Este resultado es importante porque supone el primer intento sistemático de demostrar empíricamente que el autoaprendizaje mejora la veracidad de los análisis. Y la conclusión negativa está correctamente conservada: no se ha encontrado una mejora que supere los criterios de aceptación.

## Dictamen

**MEJORA EMPÍRICA NO DEMOSTRADA**

**0 / 8**

Hipótesis confirmadas

| Resultado | Número |
| --- | --- |
| CONFIRMADA | 0 |
| REFUTADA | 8 |
| INCONCLUSA | 0 |

- Perfiles promovidos: 0
- ACK emitidos: 0
- `improvementDemonstrated=false`
- `activationAllowed=false`

## 1. Valoración de la campaña

| Control | Mi valoración |
| --- | --- |
| Protocolo sellado antes de evaluar | PASS comunicado |
| Ocho experimentos preregistrados | PASS comunicado |
| Tres ciclos independientes | PASS comunicado |
| Corpus congelados con SHA-256 | PASS comunicado |
| Prerregistro anterior a cada evaluación | PASS comunicado |
| Puertas de desarrollo y walk-forward | PASS comunicado |
| Hold-out no abierto ante candidatos rechazados | PASS; decisión correcta |
| Corrección Bonferroni | PASS comunicado |
| Reproducibilidad | PASS comunicado |
| Ausencia de promoción y ACK | PASS |

Hay cuatro aspectos especialmente positivos:

1. No se ha forzado una confirmación. Las ocho hipótesis han sido rechazadas porque no alcanzaron los requisitos de cobertura, robustez y mejora.

2. No se ha consumido el hold-out innecesariamente. Evitar abrirlo cuando el desarrollo no supera las puertas preserva su valor para futuras investigaciones.

3. Se han probado distintas dimensiones del análisis. Ponderaciones, periodos RSI, umbrales y `analysis_pack_v3` permiten investigar si el problema está en la combinación de indicadores, sus parámetros o el propio paquete analítico.

4. La reproducibilidad se ha separado de la validez científica. Reproducir un resultado negativo demuestra consistencia del experimento, no que la configuración evaluada sea mejor.

## 2. Qué significa para la IA de Bolsa V1

La conclusión debe interpretarse con precisión:

- No se ha demostrado que las ponderaciones nuevas mejoren la veracidad.
- No se ha demostrado que RSI 21 mejore respecto a la configuración de referencia.
- No se ha demostrado que los umbrales 65/35 sean superiores.
- No se ha demostrado que `analysis_pack_v3` produzca mejores análisis.
- Tampoco se ha demostrado que el sistema sea incapaz de aprender.

Se ha demostrado que estas ocho hipótesis concretas no consiguieron superar el protocolo de aceptación.

Esto es compatible con mantener el motor de investigación funcionando sin modificar el perfil de referencia.

## 3. Estado de gobernanza

Sin promoción ni activación.

| Elemento | Estado |
| --- | --- |
| Rama | `feat/adr-059-2-demo-empirica` |
| Commit | `3cab643b` |
| Punto de partida | `b755a97a` |
| `main` | `04796120` |
| Superficie congelada | Sin cambios |
| Ledger vivo | Sin escrituras |
| Base de datos | Sin escrituras |
| AUTO/PAPER/LIVE | Deshabilitados |

## 4. Mi recomendación para el siguiente paso

No modificaría los parámetros ni el perfil de referencia a partir de estos resultados.

Antes de iniciar otra campaña, establecería una revisión de las ocho refutaciones para identificar:

1. Si los candidatos fallaron por falta de mejora o por insuficiencia estadística.
2. Qué dimensión falló en cada puerta: veracidad, expectancy, cobertura o robustez.
3. Si varias hipótesis fallaron por una misma causa estructural.
4. Si existen nuevas hipótesis justificadas por esos diagnósticos, sin reutilizar el hold-out ni ajustar retrospectivamente el protocolo.
5. Si los tres ciclos aportan evidencia suficientemente independiente para la siguiente investigación.

No recomendaría simplemente aumentar el número de experimentos. Primero hay que entender por qué fallaron los anteriores.

## 5. Dictamen global actualizado

La evolución del proyecto queda así:

1. **ADR-059.1 — Medición y diagnóstico**

   Alimentación y diagnóstico de desenlaces implementados.

2. **ADR-059.2 — Mecanismo de investigación**

   Cierre funcional verificado: 7 PASS / 0 PARTIAL / 0 FAIL.

3. **Campaña empírica — Primer intento de mejora**

   Ocho hipótesis refutadas. Mejora no demostrada.

4. **Siguiente etapa — Investigación posterior**

   Requiere nuevas hipótesis justificadas y protocolo gobernado.

Conclusión: considero que la campaña ha cumplido su objetivo experimental aunque el resultado científico sea negativo. Bolsa V1 ya dispone de un mecanismo reproducible que puede investigar, contrastar y rechazar propuestas de mejora sin contaminar el hold-out ni modificar el perfil operativo.

El siguiente avance que realmente importa no es conseguir más experimentos confirmados, sino conseguir una mejora que sobreviva a validación independiente y demuestre que la IA interpreta mejor el mercado con el paso del tiempo.

Hasta entonces, `improvementDemonstrated=false` y `activationAllowed=false` deben permanecer intactos.
