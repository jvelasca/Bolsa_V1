Dictamen de auditoría
DISEÑO EXPERIMENTAL: PASS — según evidencia comunicada
MEJORA EMPÍRICA NO DEMOSTRADA


El commit dea637aa completa coherentemente la fase de diseño de experimentos posterior a la validación de palancas. La secuencia de ADR-059.2 queda ahora mejor estructurada: diagnóstico → validación causal → diseño de contrastes → futuro prerregistro.
1. Evaluación técnica
Control	Resultado
Palancas recompiladas	44
Ventanas de desarrollo	2.889
Reproducción de decisionChanged	Exacta
Grupos estructurales	13
Clases de equivalencia	28
Pares analizados	946
Pares redundantes	167
Representantes en unidades de contraste	28
Borradores de hipótesis	28
Hipótesis selladas	0
Reproducción determinista	PASS
Reauditoría	7 PASS / 0 PARTIAL / 0 FAIL
La clasificación de pares y la reducción por equivalencia son elementos importantes: evitan que varias configuraciones que representan esencialmente el mismo contraste se presenten como experimentos independientes.
2. Observaciones que conservaría
A. unit_01 y la contención de thresholds

Los 23 representantes de esa unidad requieren especial atención. Si thresholds cambia la decisión en 961/963 ventanas, puede dominar el contraste y reducir la capacidad de atribuir efectos a otras palancas.

La unidad no debería interpretarse como 23 evidencias independientes. El análisis deberá respetar las dependencias estructurales y la unidad estadística real.

B. Corrección por comparaciones múltiples

adjustedAlpha=0.001786 es coherente con una corrección Bonferroni sobre 28 contrastes:
\[
\alpha_{\text{ajustado}}=\frac{0.05}{28}
\]

Debe mantenerse vinculado al conjunto definitivo de hipótesis. Si cambia el número de contrastes, hay que recalcularlo antes del sellado.

C. Separación de resultados

Es correcto mantener separados:
- technical_veracity: calidad del dictamen técnico.
- reference_expectancy: resultado económico de referencia.
Una mejora en aciertos no debe compensar automáticamente una expectancy negativa ni viceversa.
3. Estado de gobernanza
Diseño de experimentos
CERRADO

Prerregistro
NO SELLADO

Hold-out
NO ABIERTO

Mejora empírica
NO DEMOSTRADA

- usedHoldout=false
- holdoutBarsLoaded=0
- 0 hipótesis selladas.
- 0 escrituras en ledger/BD.
- Sin cambios de compilador ni perfil operativo.
- activationAllowed=false.

4. Mi recomendación para la siguiente fase
No sellaría automáticamente los 28 borradores. Antes realizaría una revisión de diseño con tres controles:
1. Independencia estadística: documentar qué contrastes comparten ventanas, activos, señales o efectos y evitar presentar observaciones correlacionadas como evidencia independiente.
2. Identificabilidad: comprobar que cada hipótesis puede distinguir el efecto de su palanca frente a thresholds y otras palancas dominantes.
3. Potencia y cobertura: justificar que los criterios S1–S5, R1–R2 e I1–I2 pueden evaluarse con el tamaño y distribución de las muestras disponibles.
Solo después seleccionaría y sellaría las hipótesis autorizadas, manteniendo el hold-out cerrado hasta que se cumplan las puertas preregistradas.

Conclusión: según lo comunicado, considero técnicamente cerrado el diseño v1 de palancas. Es un PASS de diseño experimental, no un PASS de mejora del sistema. Mantendría main intacto, sin push, sin activar AUTO/PAPER y sin modificar los contratos operativos.
