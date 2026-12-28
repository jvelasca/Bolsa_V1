Dictamen de auditoría
VALIDACIÓN DE PALANCAS: PASS — según evidencia comunicada
La fase supone un avance importante: ya no solo se sabe qué configuraciones pueden modificar decisiones, sino que se ha contrastado que las 44 palancas producen el efecto declarado y respetan los límites de su contrato durante el desarrollo.
Evaluación de resultados
Control	Resultado
Palancas evaluadas	44/44
Evaluaciones palanca-ventana	127.116
Efectos no observados	0
Efectos colaterales	0
Errores de trazabilidad	0
Equivalencia de línea base	2.889/2.889
Criterios comparables	5/5
Controles negativos conservados	8/8
Reproducción determinista	PASS
Reauditoría	7 PASS / 0 PARTIAL / 0 FAIL
Observación técnica importante
Hay una distinción que debe conservarse en los siguientes dictámenes:
- 43 palancas mantienen la clasificación effective_lever en los tres ciclos.
- 44 palancas son efectivas en al menos un ciclo.
- indicatorPeriods.williamsR=21 cambia el voto objetivo en todas las ventanas, aunque en el tercer ciclo la puerta v2 lo clasifica como indicator_only.
No lo considero una contradicción automática: demuestra que la clasificación de la puerta y la observación del efecto deben mantenerse como dimensiones separadas. La documentación no debería convertir indicator_only en sinónimo de «sin efecto».
Estado de la investigación
Fases y alcance
1. Diagnóstico del compilador
   CERRADO
   Registro v2 reproducible; 52 configuraciones válidas.
2. Validación independiente de palancas
   CERRADO
   44/44 cumplen el contrato causal declarado en desarrollo.
3. Demostración de mejora empírica
   NO DEMOSTRADA
   No se acredita mayor veracidad, expectancy ni robustez.
4. Hold-out y promoción
   NO ABIERTOS
   Sin selección para prerregistro, ACK ni perfiles promovidos.

Dictamen sobre el cierre
Considero razonable declarar cerrada la validación técnica de lever_validation_v1, según los resultados aportados. El commit c0265ec1 deja además archivado el dictamen v2 y mantiene la separación entre evidencia histórica, contrato de validación y motor experimental.

No recomendaría modificar ahora el compilador ni el perfil operativo. La siguiente decisión ya no es de diagnóstico: es de diseño experimental. Antes de abrir otra campaña habría que definir cómo seleccionar y agrupar palancas, evitar comparaciones redundantes y preregistrar hipótesis con criterios de éxito y rechazo inequívocos.

Se mantienen las restricciones correctas: improvementDemonstrated=false, activationAllowed=false, usedHoldout=false, sin escrituras en ledger/BD y sin promoción.

Mi valoración es documental; no he reproducido directamente las 127.116 evaluaciones ni inspeccionado el commit.
