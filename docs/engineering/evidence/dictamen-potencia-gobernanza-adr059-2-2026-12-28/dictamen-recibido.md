Dictamen de auditoría ADR-059.2
POTENCIA Y GOBERNANZA: PASS TÉCNICO
 PRERREGISTRO BLOQUEADO


Este hito aporta una comprobación decisiva: la potencia estimada durante el diseño no se sostiene cuando se aplica la estructura real de los pliegues walk-forward, la purga de 20 velas y el mínimo de 10 episodios cerrados por pliegue.
1. Resultado de potencia real
Hipótesis	Mínimo por pliegue	Máximo	Cobertura
H-DESIGN-24	1	8	at_risk
H-DESIGN-25	1	8	at_risk
H-DESIGN-27	0	4	not_evaluable
H-DESIGN-28	6	15	at_risk
Resultado global
0
Evaluables

3
En riesgo

1
No evaluable


Ninguna hipótesis satisface actualmente las condiciones de potencia y cobertura.

La consecuencia es clara: no se puede resolver la limitación aumentando simplemente el número de configuraciones o de evaluaciones por ventana. La unidad experimental y los episodios independientes disponibles siguen siendo insuficientes.
2. Observaciones estadísticas
H-DESIGN-24 frente a H-DESIGN-25

El solapamiento residual en CMO merece atención:
- Jaccard residual: 0.423913.
- Coeficiente de solapamiento: 0.8125.
- Firma completa: 0.301587 y 0.626374.
Aunque no se supera el umbral formal de redundancia de 0,5, el coeficiente de solapamiento indica una dependencia relevante. Exigiría una justificación humana explícita para conservar ambos contrastes.

Multiplicidad

Los valores propuestos son correctos:
Familia definitiva	Alpha ajustado
3 contrastes	0.016667
4 contrastes	0.0125
28 borradores históricos	0.001786
Debe mantenerse el valor histórico sin reinterpretarlo retroactivamente.
3. Mi recomendación sobre las opciones de gobernanza
No autorizaría ninguna hipótesis en el estado actual.

La decisión más prudente es mantener pendiente la autorización humana y exigir que cualquier alternativa elegida resuelva explícitamente:
1. La insuficiencia de episodios por pliegue.
2. El tratamiento de H-DESIGN-27, que no es evaluable.
3. La dependencia entre H-DESIGN-24 y H-DESIGN-25.
4. La composición definitiva de la familia de contrastes y su alpha.
5. La prohibición de utilizar el hold-out para corregir retrospectivamente el diseño.
No recomendaría relajar MIN_FOLD_CLOSED=10 simplemente para conseguir un resultado evaluable. Eso convertiría una restricción metodológica en una variable ajustada al resultado.
4. Estado de gobernanza
Invariante	Estado
usedHoldout	false
holdoutBarsLoaded	0
improvementDemonstrated	false
activationAllowed	false
Hipótesis autorizadas	0
Hipótesis selladas	0
Escrituras ledger/BD	Ninguna
Cambios compilador/perfil	Ninguno
Las 28 pruebas, las 17 pruebas específicas, Ruff y la reproducción determinista respaldan la consistencia técnica comunicada. No equivalen a demostrar suficiencia estadística.
Dictamen final
Considero completado el hito técnico de potencia y gobernanza, pero no superada la puerta de autorización experimental.

La conclusión científica permanece:
- No hay evidencia suficiente para iniciar la campaña confirmatoria.
- No hay hipótesis autorizadas para prerregistro.
- No debe abrirse el hold-out.
- No existe mejora empírica demostrada.
El siguiente paso debe ser exclusivamente una decisión humana documentada sobre el diseño y sus limitaciones, no una modificación automática de umbrales, pliegues o criterios para obtener un PASS.

La valoración es documental: no he inspeccionado los archivos ni reproducido las ejecuciones comunicadas.
