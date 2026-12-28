# Dictamen de auditoría del diseño experimental v1 de palancas ADR-059.2 — 2026-12-28

**Commit evaluado:** `dea637aa3ecf616ddfdceebee6d987e4f28644b4`  
**Rama:** `feat/adr-059-2-demo-empirica`  
**Push:** no realizado  
**`main`:** `04796120`  
**Veredicto:** **DISEÑO EXPERIMENTAL PASS** según evidencia comunicada · fase de diseño v1 cerrada · **MEJORA EMPÍRICA NO DEMOSTRADA**

## Contenido

- [`dictamen-recibido.md`](dictamen-recibido.md): dictamen íntegro recibido.
- [`verificador-readonly.txt`](verificador-readonly.txt): salida del verificador
  independiente de solo lectura `tools/adr059_2_reaudit.py` con la ampliación
  documental limitada a `check_5_panel_api`.

## Evaluación de resultados

| Control | Resultado |
| --- | --- |
| Palancas recompiladas | 44 |
| Ventanas de desarrollo | 2.889 |
| Reproducción de `decisionChanged` | Exacta |
| Grupos estructurales | 13 |
| Clases de equivalencia | 28 |
| Pares analizados | 946 |
| Pares redundantes | 167 |
| Representantes en unidades de contraste | 28 |
| Borradores de hipótesis | 28 |
| Hipótesis selladas | 0 |
| Reproducción determinista | PASS |
| Reauditoría | 7 PASS / 0 PARTIAL / 0 FAIL |

El dictamen considera que la clasificación de pares y la reducción por
equivalencia evitan presentar configuraciones equivalentes como experimentos
independientes. La fase de diseño v1 se archiva en el expediente
[`adr059-2-lever-design-v1-2026-12-28`](../adr059-2-lever-design-v1-2026-12-28/README.md)
con `artifactHash`
`162efd095553b51a01039b8ede8783496e96c6b6d3f57520e50be9fe1c2524ec`.

## Observaciones conservadas

### A. unit_01 y la contención de `thresholds`

Los 23 representantes de `unit_01` no deben interpretarse como 23 evidencias
independientes; el análisis debe respetar las dependencias estructurales y la
unidad estadística real. Nota factual del expediente: el dictamen cifra
`thresholds` en 961/963 ventanas; la cifra exacta del artefacto congelado es
**961 de 2.889 ventanas** de desarrollo (313 en el ciclo 1, 328 en el ciclo 2 y
320 en el ciclo 3, sobre 963 por ciclo). La observación se mantiene: `thresholds`
contiene la firma de casi todas las demás palancas y domina el contraste.

### B. Corrección por comparaciones múltiples

`adjustedAlpha=0.001786` es coherente con Bonferroni sobre 28 contrastes
(0,05 / 28). Debe mantenerse vinculado al conjunto definitivo de hipótesis: si
cambia el número de contrastes, se recalcula antes del sellado.

### C. Separación de resultados

Se mantienen separadas `technical_veracity` (calidad del dictamen técnico) y
`reference_expectancy` (resultado económico de referencia). Una mejora en
aciertos no compensa automáticamente una expectancy negativa ni viceversa.

## Estado de gobernanza

| Elemento | Estado |
| --- | --- |
| Commit | `dea637aa` |
| Rama | `feat/adr-059-2-demo-empirica` |
| Push | No realizado |
| `main` | `04796120` |
| Diseño de experimentos | CERRADO |
| Prerregistro | NO SELLADO |
| Hold-out | NO ABIERTO |
| Mejora empírica | NO DEMOSTRADA |
| `usedHoldout` | `false` |
| `holdoutBarsLoaded` | `0` |
| Hipótesis selladas | 0 |
| Escrituras en ledger / BD | 0 |
| Compilador y perfil operativo | Sin cambios |
| `activationAllowed` | `false` |
| Verificador | 7 PASS / 0 PARTIAL / 0 FAIL |

La ampliación documental de `check_5_panel_api` mantiene exactamente los siete checks y conserva `dictamen-recibido.md` sin alteraciones.

## Dictamen sobre el cierre

Según la evidencia comunicada, el diseño experimental v1 de palancas queda
técnicamente cerrado. Es un **PASS de diseño experimental**, no un PASS de
mejora del sistema: `improvementDemonstrated=false`, `activationAllowed=false`,
`usedHoldout=false`, sin escrituras en ledger/BD, sin cambios de compilador ni
perfil operativo y sin push a `main`.

El dictamen recomienda no sellar automáticamente los 28 borradores y revisar
antes independencia estadística, identificabilidad y potencia/cobertura. Esa
revisión de diseño v1 se archiva en el expediente
[`adr059-2-lever-design-review-v1-2026-12-28`](../adr059-2-lever-design-review-v1-2026-12-28/README.md)
con `artifactHash`
`f0c0c226b36bef95f8b24e12cf6bae2485569581dbce435c241cf3232adad5a0` y
`designReviewVersion` `lever_design_review_v1`, sin sellar hipótesis.

La valoración del auditor es documental: no reprodujo directamente las 127.116
evaluaciones ni inspeccionó el commit.

## Referencias

- [Diseño experimental v1 de palancas](../adr059-2-lever-design-v1-2026-12-28/README.md)
- [Revisión de diseño v1 de palancas](../adr059-2-lever-design-review-v1-2026-12-28/README.md)
- [Validación independiente de palancas v1](../adr059-2-lever-validation-v1-2026-12-28/README.md)
- [Dictamen de auditoría sobre `c0265ec1`](../dictamen-c0265ec1-adr059-2-2026-12-28/README.md)
- [Ficha ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md)
- [Verificador read-only](../../../../tools/adr059_2_reaudit.py)
