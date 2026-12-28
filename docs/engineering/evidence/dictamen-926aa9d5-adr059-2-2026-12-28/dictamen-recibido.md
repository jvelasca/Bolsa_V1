# Dictamen de auditoría — CONSISTENTE / MEJORA EMPÍRICA NO DEMOSTRADA (2026-12-28)

## CONSISTENTE — según la evidencia comunicada

## MEJORA EMPÍRICA NO DEMOSTRADA

La fase diagnóstica parece cumplir su objetivo: identificar qué parámetros del
compilador experimental producen cambios reales en las decisiones y cuáles son
meramente nominales, sin alterar los componentes protegidos ni abrir el
hold-out.

## Evaluación

| Control | Resultado |
| --- | --- |
| Enumeración del espacio de parámetros | 66 valores + 13 combinaciones; 53 configuraciones únicas |
| Trazabilidad | Detecta el rechazo de thresholds: [50, 50] pese a estar declarado |
| Sensibilidad | Distingue cambios efectivos, solo de voto, de identidad e inertes |
| Reproducibilidad | JSON idéntico en dos ejecuciones |
| Aislamiento | Sin hold-out, red, ledger ni escrituras en BD |
| Verificación global | 44 pruebas PASS; reauditoría 7/7 |
| Gobernanza | activationAllowed=false |

## Hallazgos que requieren atención

1. **Error de trazabilidad en thresholds: [50, 50].** Es una inconsistencia
   entre el registro de parámetros y el validador. Debe resolverse antes de
   considerar completo el contrato del espacio experimental.
2. **analysis_pack_v3 no aporta una palanca efectiva en las series evaluadas.**
   Su clasificación identity_only/inert evita confundir un cambio de identidad
   con una mejora analítica.
3. **No deben tratarse los cambios vote_only como palancas demostradas.**
   RSI 7, RSI 21 y pack_v3_rsi_7 pueden modificar votos sin demostrar una mejora
   en el dictamen final.
4. **Las 44 configuraciones elegibles son candidatas para investigación, no
   mejoras confirmadas.** Superar la puerta de palanca solo demuestra capacidad
   de modificar decisiones, no mayor veracidad, expectancy ni robustez.

## Estado y siguiente paso

El resultado permite pasar de campañas parcialmente ciegas a experimentos con
palancas previamente identificadas. No justifica todavía ejecutar otra campaña
confirmatoria ni modificar el compilador.

Mi recomendación es conservar esta evidencia como diagnóstico v1 y preparar una
revisión específica del error de trazabilidad, seguida de una validación
independiente de las 44 palancas: que cada una produzca el cambio declarado, que
no existan efectos colaterales no registrados y que los cinco criterios de
evaluación sigan siendo comparables con la línea base.

No daría por demostrado aprendizaje ni mejora empírica. Mantendría
activationAllowed=false, el protocolo sellado y todos los componentes operativos
intactos. Tampoco consideraría cerrado el asunto de trazabilidad hasta resolver
formalmente la discrepancia thresholds: [50, 50].

La valoración es documental, basada en los resultados que has comunicado; no he
inspeccionado directamente el árbol de trabajo ni reproducido las pruebas.
