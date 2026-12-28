# Diseño experimental v1 de palancas validadas ADR-059.2 — 2026-12-28

**Versión:** `lever_design_v1`  
**Artefacto:** [`lever-design.json`](lever-design.json)  
**Artifact hash:** `162efd095553b51a01039b8ede8783496e96c6b6d3f57520e50be9fe1c2524ec`  
**Certificado SHA-256 del archivo:** `b6c007a6c7d54b20416e335e488231607be5a1e4bb0d1771972b420e6ffaecba`  
**Referencia de validación:** [`lever-validation.json`](../adr059-2-lever-validation-v1-2026-12-28/lever-validation.json) v1 (`artifactHash` `d44e4eb39352be4836d732fca31fe6621c9bc48bc44ed36c7b75797af9c6aa79`)  
**Referencia de sensibilidad:** [`compiler-sensitivity.json`](../adr059-2-compiler-sensitivity-v2-2026-12-28/compiler-sensitivity.json) v2 (`artifactHash` `5bcab290e4ba49219491edc0991e6b3252e9cdf8cf4ad984a4cbd813de1ed9a8`)

## Propósito y límites

Esta fase responde a la siguiente decisión tras cerrar `lever_validation_v1`:
definir cómo seleccionar y agrupar las 44 palancas validadas, evitar
comparaciones redundantes y redactar hipótesis con criterios de éxito, rechazo e
inconclusión inequívocos antes de abrir otra campaña.

Es una **propuesta metodológica reproducible de solo lectura**. No es un
prerregistro sellado, no selecciona candidatas definitivas para promoción, no
abre el hold-out, no modifica el compilador operativo, los perfiles, el ledger
ni la base de datos. Se mantienen `improvementDemonstrated=false`,
`activationAllowed=false`, `usedHoldout=false`, `profilesPromoted=0` y
`ackEmitted=0`.

## Separación de dimensiones

El artefacto conserva separadas tres dimensiones que no deben confundirse:

1. **Clasificación de la puerta v2:** `effective_lever`, `indicator_only`,
   `vote_only`, `inert`...
2. **Veredicto de validación del efecto declarado:** `validada` en las 44
   palancas.
3. **Cambio de decisión observado en desarrollo:** ventanas de cada ciclo en las
   que cambia `direction` o `status` respecto a la línea base.

En particular, `indicatorPeriods.williamsR=21` (`configHash`
`641e32777f71ef954414bdf4616db1138293f576ab85b7162e608efed2fb3d73`) es
`effective_lever` en los ciclos 1 y 2 e `indicator_only` en el ciclo 3, pero su
veredicto de validación es `validada`, su voto objetivo cambia en las 2.889
ventanas y la decisión cambia en 38 ventanas de desarrollo. `indicator_only` no
se trata en ningún punto como «sin efecto».

## Método

- **Recompilación de desarrollo:** se recompilan las 44 palancas sobre las
  ventanas de desarrollo de los tres ciclos (963 ventanas por ciclo, 2.889 por
  palanca, 127.116 evaluaciones palanca-ventana), nunca sobre hold-out.
- **Firma de comportamiento:** para cada palanca y ventana se registra si la
  ficha candidata cambia `direction` o `status` frente a la línea base. La firma
  global es el conjunto de ventanas con cambio de decisión, identificadas por
  `(ciclo, activo, fecha, número de barras)`. Sus recuentos por ciclo y totales
  reproducen exactamente los `decisionChanged` del artefacto de validación.
- **Agrupación estructural:** por eje y parámetro (`thresholds`,
  `familyWeights.<grupo>`, `indicatorPeriods.<indicador>`).
- **Equivalencia de comportamiento:** palancas con firma idéntica forman una
  clase; se conserva un representante determinista (prefiere
  `v2EffectiveInAllCycles`, luego `parameterKey` y `configHash` menores) y el
  resto queda como equivalente excluido.
- **Comparación de pares:** para los 946 pares se calculan intersección, unión,
  Jaccard, coeficiente de solapamiento y contención; se clasifican como
  `equivalent`, `containment`, `high_overlap` (Jaccard >= 0,5), `partial_overlap`
  o `disjoint`. Los tres primeros son comparaciones redundantes.
- **Unidades de contraste:** los representantes conectados por una comparación
  redundante se agrupan transitivamente en una sola unidad de contraste con un
  primario; los representantes sin redundancia con otros quedan independientes.
- **Borradores de hipótesis:** uno por representante (28), estado `draft` y
  `sealed=false`, con métrica primaria de veracidad técnica
  (`technical_veracity`) separada de la expectancy de referencia
  (`reference_expectancy`), evidencia de desarrollo por ciclo y criterios
  explícitos construidos con las constantes vigentes: `MIN_CLOSED_OPERABLE=20`,
  `ALPHA=0.05`, `adjustedAlpha=0.001786` (`adjusted_alpha` para 28 hipótesis
  declaradas), tolerancias de cobertura y no concluyentes `0.05`, embargo de `20` velas,
  ventana de medición de `20` velas, `3` pliegues walk-forward y fracción de
  hold-out `0.2`.

## Resultados

- **44 palancas** en **2.889 ventanas** de desarrollo y **127.116 evaluaciones
  palanca-ventana**.
- **13 grupos estructurales:** 2 `thresholds`, 38 `familyWeights` repartidas en
  10 grupos (`cycles`, `dynamic_trend`, `ma_100`, `ma_50`, `ma_7`, `ma_smooth`,
  `momentum`, `structure` y `trend` con 4 cada uno; `ma_20` con 2) y 4
  `indicatorPeriods` (2 `cmo`, 2 `williamsR`).
- **28 clases de equivalencia** y **16 palancas excluidas como equivalentes**.
  Ejemplos: `familyWeights.cycles` (`8fc9a366`) agrupa 3 palancas y
  `thresholds` (`49ac785f`) agrupa 2.
- **946 pares comparados:** 22 `equivalent`, 74 `containment`, 71
  `high_overlap`, 732 `partial_overlap` y 47 `disjoint`. **167 pares redundantes**
  (17,65 %), de los cuales **55 entre representantes**.
- **6 unidades de contraste:** una unidad de 23 representantes (`unit_01`,
  primario `8fc9a366`, `familyWeights.cycles`) por encadenamiento transitivo de
  contención/alta superposición —`thresholds` cambia la decisión en 961 de 963
  ventanas y contiene los conjuntos de casi todas las demás palancas— y **5
  representantes independientes**:
  - `6c93fdbf` — `familyWeights.ma_20` (`ma_20=2.0`), 55 ventanas.
  - `48945b0b` — `indicatorPeriods.cmo` (`cmo=10`), 155 ventanas.
  - `ab6588a5` — `indicatorPeriods.cmo` (`cmo=14`), 91 ventanas.
  - `641e3277` — `indicatorPeriods.williamsR` (`williamsR=21`), 38 ventanas.
  - `ab52f94b` — `indicatorPeriods.williamsR` (`williamsR=7`), 62 ventanas.
- **28 borradores** `H-DESIGN-01` a `H-DESIGN-28`, `status=draft`,
  `sealed=false`, 0 hipótesis selladas. Seis son primarios de su unidad de
  contraste: `H-DESIGN-01` (`8fc9a366`), `H-DESIGN-07` (`6c93fdbf`),
  `H-DESIGN-24` (`48945b0b`), `H-DESIGN-25` (`ab6588a5`), `H-DESIGN-26`
  (`641e3277`) y `H-DESIGN-27` (`ab52f94b`).
- **Criterios de dictamen por borrador:** éxito `S1_joint_gates`,
  `S2_min_sample`, `S3_no_degradation`, `S4_walk_forward_embargo` y
  `S5_expectancy_separate`; rechazo `R1_gate_failure` y
  `R2_material_degradation`; inconclusión `I1_insufficient_sample` y
  `I2_preconditions`.

La agrupación en una única unidad de 23 representantes es una consecuencia
explícita de la regla de contención: `thresholds` actúa como superconjunto casi
universal de ventanas con cambio de decisión. Antes de sellar cualquier
prerregistro, el diseño deberá decidir si esa relación estructural se trata como
redundancia de contraste o como un eje independiente con otro criterio.

## Reproducción

```powershell
.\.venv\Scripts\python.exe -m tools.adr059_2_demo_empirical.lever_design --workers 8
```

Dos ejecuciones consecutivas producen un JSON byte a byte idéntico (SHA-256
`b6c007a6c7d54b20416e335e488231607be5a1e4bb0d1771972b420e6ffaecba`) y el mismo
`artifactHash`. El barrido solo usa las barras de desarrollo cargadas por
`load_cycle_development` (sin hold-out, `holdoutBarsLoaded=0`) y es determinista
con cualquier número de workers.

## Verificación independiente

La reauditoría de solo lectura `tools/adr059_2_reaudit.py` mantiene exactamente los siete checks y archiva su salida en [`verificador-readonly.txt`](verificador-readonly.txt):
**7 PASS · 0 PARTIAL · 0 FAIL**. La ampliación documental se limita a
`check_5_panel_api`.

## Aislamiento y gobernanza

| Control | Valor |
| --- | --- |
| Solo lectura | `readOnly=true` |
| Hold-out | `usedHoldout=false`, `holdoutBarsParsed=false`, `holdoutBarsLoaded=0` |
| Red | `networkUsed=false` |
| Ledger / base de datos | `writesLiveLedger=false`, `writesDatabase=false`; sin escrituras |
| Compilador / perfil operativo | `mutatesCompiler=false`, `mutatesOperationalProfile=false` |
| Promoción / ACK | `profilesPromoted=0`, `ackEmitted=0` |
| Mejora empírica | `improvementDemonstrated=false` |
| Activación | `activationAllowed=false` |
| Hipótesis selladas | `sealedHypotheses=0`; 28 borradores `draft` |
| Protocolo sellado | Intacto; `protocolSha256` verificado |
| Perfil operativo | Sin cambios; 0 perfiles promovidos |

## Límites y siguiente paso

El resultado es una propuesta de diseño reproducible: agrupa, selecciona
representantes y redacta borradores con criterios explícitos. No demuestra
mejora de veracidad, expectancy ni robustez, no abre una nueva campaña, no
sella hipótesis y no abre el hold-out. Cualquier promoción de uno o más
borradores a prerregistro requiere decisión humana expresa, fijar el alcance de
la unidad de contraste y sellar los criterios con hash antes de evaluar.

## Referencias

- [Artefacto de diseño experimental](lever-design.json)
- [Verificador read-only](verificador-readonly.txt)
- [Validación independiente de palancas](../adr059-2-lever-validation-v1-2026-12-28/README.md)
- [Artefacto de validación de palancas](../adr059-2-lever-validation-v1-2026-12-28/lever-validation.json)
- [Artefacto v2 del diagnóstico de sensibilidad](../adr059-2-compiler-sensitivity-v2-2026-12-28/compiler-sensitivity.json)
- [Dictamen de auditoría sobre `c0265ec1`](../dictamen-c0265ec1-adr059-2-2026-12-28/README.md)
- [Ficha ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md)
- [Runner de diseño](../../../../tools/adr059_2_demo_empirical/lever_design.py)
- [Verificador independiente](../../../../tools/adr059_2_reaudit.py)
