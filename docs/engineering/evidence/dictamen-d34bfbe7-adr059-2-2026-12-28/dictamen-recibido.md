Dictamen de auditoría
REVISIÓN DE DISEÑO: PASS — según evidencia comunicada
PRERREGISTRO NO AUTORIZADO

La revisión v1 ha detectado una limitación importante del diseño anterior: los 28 borradores no representan 28 observaciones independientes. La reducción a 6 unidades independientes efectivas cambia sustancialmente la interpretación estadística de la campaña futura.

1. Evaluación de los resultados

| Dimensión | Resultado | Valoración |
| --- | --- | --- |
| Reproducción de firmas | 28/28 | PASS |
| Evaluaciones representante-ventana | 80.892 | PASS |
| Observaciones independientes efectivas | 6 | Limitación identificada |
| Identificables | 3 | Candidatos |
| Diluidos | 5 | No priorizar |
| No identificables | 19 | Excluir del prerregistro actual |
| Evaluable según potencia/cobertura | 3 | Insuficiente para ampliar la campaña |
| Reauditoría | 7/7 | PASS |

2. Los tres candidatos

H-DESIGN-24 — Revisión humana — 48945b0b. Identificable y evaluable según el diagnóstico comunicado.

H-DESIGN-25 — Revisión humana — ab6588a5. Identificable y evaluable según el diagnóstico comunicado.

H-DESIGN-28 — thresholds — Revisión humana — 49ac785f. Eje propio, con 961 de 2.889 ventanas y 127 episodios.

La selección para revisión humana está justificada. No equivale a autorización para prerregistrar ni a confirmación de eficacia.

3. Multiplicidad: observación relevante

La propuesta de pasar de 28 borradores a 4 contrastes definitivos permite plantear:

\[
\alpha_{\text{ajustado}} = 0.05/4 = 0.0125
\]

Es correcto conservar 0.001786 en el artefacto histórico y recalcular el umbral antes de sellar el conjunto definitivo. No debe aplicarse retroactivamente el nuevo umbral a resultados ya observados.

4. Condiciones antes del prerregistro

Recomiendo exigir:

1. Justificación de por qué los cuatro contrastes definitivos son identificables y no redundantes.
2. Resolución de la limitación de potencia: S4 exige 10 episodios por pliegue.
3. Definición previa de los criterios de aceptación y rechazo para cada contraste.
4. Congelación de las configuraciones, corpus de desarrollo, código y hashes.
5. Autorización humana explícita antes del sellado.

Hay un punto que no debe pasarse por alto: seis unidades independientes efectivas no significan automáticamente seis réplicas estadísticas suficientes. La potencia debe justificarse con la unidad experimental real, no con las 80.892 evaluaciones representante-ventana.

5. Dictamen final

Considero cerrada la revisión de diseño v1, según los resultados comunicados.

El estado correcto queda así:

- Revisión de diseño: PASS.
- Tres hipótesis recomendadas para revisión humana.
- Cero hipótesis autorizadas o selladas.
- Hold-out cerrado.
- improvementDemonstrated=false.
- activationAllowed=false.
- Sin cambios en compilador, perfil operativo, ledger ni base de datos.

Mi recomendación: no iniciar todavía una campaña experimental. La siguiente actuación debería ser una decisión humana documentada sobre los contrastes definitivos y la suficiencia de potencia. No hay motivo para tocar main, hacer push o modificar los componentes operativos.

La valoración es documental; no he inspeccionado directamente d34bfbe7 ni reproducido el artefacto.
