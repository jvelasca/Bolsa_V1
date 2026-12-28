# Dictamen recibido — MEJORA EMPÍRICA NO DEMOSTRADA sobre `cf23b393` (2026-12-28)

Este commit aporta algo más valioso que una simple ampliación documental: identifica por qué fracasó la primera campaña empírica y descubre una limitación funcional del compilador experimental.

Mi dictamen sobre los resultados comunicados es:

## MEJORA EMPÍRICA NO DEMOSTRADA

**8/8**

Hipótesis que incumplen al menos una condición de aceptación

| Diagnóstico | Hipótesis |
| --- | --- |
| Sin efecto discriminante | 3 |
| Degradación real | 3 |
| Mejora insuficiente | 2 |

Expectancy, robustez por activo, robustez por pliegue y comparaciones múltiples: fallo universal.

`improvementDemonstrated=false`

`activationAllowed=false`

## 1. El hallazgo más importante: el compilador experimental

Las tres hipótesis no discriminantes revelan un problema que merece prioridad.

- RSI 21: métricas idénticas a la línea base.
- `analysis_pack_v3`: métricas idénticas a la línea base.
- Las 963 fichas examinadas mantienen dirección y estado sin cambios.

Esto indica que determinados cambios experimentales no llegan a producir diferencias ejecutables en el análisis.

No es simplemente que esos parámetros no mejoren el sistema: el compilador actual no parece trasladarlos al comportamiento analítico evaluado.

Por tanto, antes de probar más configuraciones de ese tipo, hay que comprobar la cadena completa:

Configuración experimental → compilador → ficha generada → indicadores calculados → dictamen → resultado medido

Si un parámetro no modifica ningún elemento observable de esa cadena, el experimento no está contrastando realmente la hipótesis.

## 2. Interpretación de las otras cinco hipótesis

### Degradación real: 3/8

Las configuraciones de momentum y umbrales 65/35 redujeron la cobertura operable y empeoraron la expectancy.

No recomendaría recuperarlas mediante ajustes retrospectivos. Deben conservarse como resultados negativos.

### Mejora insuficiente: 2/8

`ma_smooth=1.25` presenta una señal interesante: mejora del hit rate de 1,54 y 2,42 puntos porcentuales.

Pero simultáneamente:

- Reduce cobertura.
- Empeora expectancy.
- No supera las comparaciones múltiples.

Esto es precisamente por lo que no debe confundirse una mejora del porcentaje de aciertos con una mejora global de la calidad analítica.

## 3. Independencia experimental

Hay una limitación que debe quedar muy visible en los informes futuros:

| Concepto | Resultado |
| --- | --- |
| Experimentos registrados | 8 |
| Configuraciones únicas | 5 |
| Configuraciones replicadas en dos ciclos | 3 |
| Configuraciones replicadas en tres ciclos | 0 |

No describiría estos resultados como ocho evidencias completamente independientes.

La replicación aporta información sobre estabilidad, pero compartir configuraciones y posiblemente condiciones de mercado limita la independencia estadística. Los futuros informes deberían distinguir explícitamente:

- Número de experimentos.
- Número de configuraciones únicas.
- Número de replicaciones.
- Número de ciclos y ventanas independientes.
- Dependencia temporal y entre activos.

## 4. Qué recomiendo hacer ahora

No abriría todavía una segunda campaña de optimización de parámetros.

Priorizaría una fase diagnóstica técnica, separada de la investigación empírica:

1. Auditar el compilador: demostrar que cada parámetro experimental modifica el componente previsto.
2. Añadir pruebas de sensibilidad: cada configuración debe producir una diferencia observable cuando la hipótesis implica un cambio.
3. Separar cambios inertes de cambios efectivos: no contabilizar como experimentos discriminantes las configuraciones que generan exactamente la línea base.
4. Investigar la expectancy: determinar por qué todas las hipótesis fallaron en esta dimensión.
5. Revisar la robustez: identificar si el deterioro procede de determinados activos, pliegues o condiciones de mercado.
6. Diseñar nuevas hipótesis solamente después del diagnóstico, con prerregistro y sin reutilizar el hold-out.

No modificaría el perfil de referencia ni las ponderaciones operativas.

## 5. Estado de gobernanza

| Elemento | Estado |
| --- | --- |
| Commit | `cf23b393` |
| Rama | `feat/adr-059-2-demo-empirica` |
| Push | No realizado |
| `main` | `04796120` |
| Verificador | 7 PASS / 0 PARTIAL / 0 FAIL |
| Reproducibilidad | PASS comunicado |
| Hold-out | No abierto |
| Perfil promovido | Ninguno |
| Ledger y base de datos | Sin cambios |

La ampliación de `check_5_panel_api` mantiene los siete controles existentes. El nuevo diagnóstico queda vinculado documentalmente al dictamen de campaña.

## Dictamen final

Considero `cf23b393` un avance importante de diagnóstico.

La conclusión más relevante es que hay dos problemas diferentes:

- Problema de efectividad: las configuraciones que sí alteran el comportamiento no han producido mejoras suficientemente robustas.
- Problema de capacidad experimental: algunas configuraciones ni siquiera modifican el análisis generado, por lo que no permiten evaluar correctamente sus hipótesis.

El segundo problema debería investigarse antes de seguir optimizando el primero.

Mi recomendación es cerrar esta primera campaña como resultado negativo válido y no iniciar otra hasta verificar que el compilador experimental tiene capacidad real para producir y medir los cambios que se le solicitan.

La meta continúa siendo mejorar la veracidad de los análisis, no maximizar artificialmente el hit rate ni la rentabilidad simulada. Las restricciones `improvementDemonstrated=false` y `activationAllowed=false` deben permanecer intactas.
