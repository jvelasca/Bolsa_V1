# Revisión de diseño v1 de palancas validadas ADR-059.2 — 2026-12-28

**Versión:** `lever_design_review_v1`  
**Artefacto:** [`lever-design-review.json`](lever-design-review.json)  
**Artifact hash:** `f0c0c226b36bef95f8b24e12cf6bae2485569581dbce435c241cf3232adad5a0`  
**Certificado SHA-256 del archivo:** `56cba37dadf5f050ae4fa48cc515fac6dd34b157e0fcf26cab8920109d8db402`  
**Referencia de diseño:** [`lever-design.json`](../adr059-2-lever-design-v1-2026-12-28/lever-design.json) (`lever_design_v1`, `artifactHash` `162efd095553b51a01039b8ede8783496e96c6b6d3f57520e50be9fe1c2524ec`)  
**Referencia de validación:** [`lever-validation.json`](../adr059-2-lever-validation-v1-2026-12-28/lever-validation.json) v1 (`artifactHash` `d44e4eb39352be4836d732fca31fe6621c9bc48bc44ed36c7b75797af9c6aa79`)  
**Referencia de sensibilidad:** [`compiler-sensitivity.json`](../adr059-2-compiler-sensitivity-v2-2026-12-28/compiler-sensitivity.json) v2 (`artifactHash` `5bcab290e4ba49219491edc0991e6b3252e9cdf8cf4ad984a4cbd813de1ed9a8`)

## Propósito y límites

Esta revisión responde a la recomendación del dictamen de auditoría sobre
`dea637aa`: antes de sellar los 28 borradores de hipótesis se aplican tres
controles de diseño —independencia estadística, identificabilidad y potencia y
cobertura— y se recalcula el alpha ajustado por comparaciones múltiples.

Es una **revisión metodológica reproducible de solo lectura**. No es un
prerregistro sellado, no autoriza ni sella hipótesis, no selecciona candidatas
definitivas para promoción, no abre el hold-out, no modifica el compilador
operativo, los perfiles, el ledger ni la base de datos. Se mantienen
`improvementDemonstrated=false`, `activationAllowed=false`,
`usedHoldout=false`, `holdoutBarsLoaded=0`, `profilesPromoted=0` y
`ackEmitted=0`. El artefacto congelado del diseño v1 no se altera.

## Decisión de política

- **`thresholds` como eje estructural propio.** El representante de
  `thresholds` (`49ac785f70d517d87f944a46cce01fff80edc1e22db6ad2bc97f5437d5c1fe5a`,
  `H-DESIGN-28`) forma su propia unidad de contraste `unit_thresholds` y no
  absorbe al resto de representantes. Los otros 27 se evalúan frente a su firma
  residual.
- **Dependencias estructurales.** Dos representantes con firma equivalente,
  contención o Jaccard >= 0,5 comparten ventanas de decisión y se agrupan en un
  componente correlacionado; no se presentan como evidencias independientes.
- **Unidad estadística.** Los episodios no solapados se cuentan con separación
  mínima de `WINDOW_BARS=20` velas dentro de cada `(ciclo, activo)`.
- **Multiplicidad.** El alpha ajustado de Bonferroni queda vinculado al conjunto
  definitivo de hipótesis; si cambia el número de contrastes se recalcula antes
  del sellado.

## Método

- **Recompilación de firmas:** se recompilan en memoria las firmas de cambio de
  decisión de los 28 representantes sobre las 2.889 ventanas de desarrollo de
  los tres ciclos (963 por ciclo, 321 por activo, 3 activos por ciclo; 80.892
  evaluaciones representante-ventana), nunca sobre hold-out. Cada firma
  reproduce exactamente el `decisionChangeWindows` y el `signatureHash` del
  artefacto de diseño congelado.
- **Independencia estadística:** para los 28 representantes se calculan
  intersección, unión, Jaccard, coeficiente de solapamiento, probabilidades
  condicionales `P(B|A)` y clasificación de los 378 pares; el grafo de
  redundancia se descompone en componentes conexas.
- **Identificabilidad:** para cada uno de los 27 representantes restantes se
  calcula su firma residual respecto a `thresholds` y sus episodios no solapados.
  Es `identifiable` con >= 20 episodios residuales, `diluted_by_thresholds`
  entre 1 y 19 y `not_identifiable` si la firma está por completo contenida en
  `thresholds`.
- **Potencia y cobertura:** con la base de episodios residual (o propia para
  `unit_thresholds`) se clasifica cada criterio `S1`–`S5`, `R1`–`R2` e `I1`–`I2`
  como `evaluable`, `at_risk` o `not_evaluable`, con `MIN_CLOSED_OPERABLE=20`,
  `MIN_EPISODES_FOR_HYPOTHESIS=5`, `MIN_FOLD_CLOSED=10`, `WALK_FORWARD_FOLDS=3`,
  `EMBARGO_BARS=20`, `WINDOW_BARS=20`, `HOLDOUT_FRACTION=0.2`.
- **Multiplicidad:** se conserva `adjustedAlpha=0.001786` para la familia
  original de 28 borradores y se propone el recálculo sobre la familia
  definitiva: `unit_thresholds` más los representantes identificables.

## Resultados

- **Recompilación:** 28 representantes, 2.889 ventanas, 80.892 evaluaciones
  representante-ventana; las 28 firmas reproducen el diseño congelado.
- **Independencia estadística:** 378 pares comparados — 0 `equivalent`,
  22 `containment`, 33 `high_overlap`, 302 `partial_overlap` y 21 `disjoint` —,
  55 pares redundantes. Se forma **1 clúster correlacionado de 23 representantes** (`cluster_01`), que incluye `thresholds` y la unidad antigua
  `unit_01`, y **5 representantes independientes** (`48945b0b`, `641e3277`,
  `6c93fdbf`, `ab52f94b`, `ab6588a5`): **6 observaciones independientes efectivas**, no 28 evidencias independientes.
- **Identificabilidad frente a `thresholds`:** `unit_thresholds` (`49ac785f`,
  `H-DESIGN-28`) tiene 961 ventanas con cambio de decisión en desarrollo y 127 episodios no solapados (`identifiable`). De los otros 27 representantes:
  - **3 identificables:** `H-DESIGN-24` (`48945b0b`, `cmo=10`; 83 residuales,
    45 episodios), `H-DESIGN-25` (`ab6588a5`, `cmo=14`; 48 residuales, 32
    episodios) y `H-DESIGN-27` (`ab52f94b`, `williamsR=7`; 33 residuales, 24
    episodios).
  - **5 diluidos por `thresholds`:** `H-DESIGN-07` (`6c93fdbf`, `ma_20=2.0`;
    15 episodios residuales), `H-DESIGN-09` (`4e34d3cb`, `ma_50=2.0`; 15),
    `H-DESIGN-13` (`6c3edad5`, `ma_7=2.0`; 6), `H-DESIGN-17` (`f3c7611b`,
    `ma_smooth=2.0`; 7) y `H-DESIGN-26` (`641e3277`, `williamsR=21`; 8).
  - **19 no identificables:** su firma de cambio de decisión está por completo
    contenida en la de `thresholds`; no existe capital residual para atribuirles
    un efecto propio. Entre ellas `H-DESIGN-01` (`8fc9a366`, `cycles=2.0`).
- **Potencia y cobertura:** de los 28 contraste candidatos, **3 evaluables**
  (`unit_thresholds`, `H-DESIGN-24`, `H-DESIGN-25`), **6 en riesgo**
  (`H-DESIGN-07`, `H-DESIGN-09`, `H-DESIGN-13`, `H-DESIGN-17`, `H-DESIGN-26`,
  `H-DESIGN-27`) y **19 no evaluables**. `S4_walk_forward_embargo` es el
  criterio que más restringe: solo es evaluable con 10 episodios por pliegue
  (>= 30 episodios totales). `I1` e `I2` son siempre decidibles.
- **Multiplicidad:** 28 borradores → `adjustedAlpha=0.001786` (0,05 / 28);
  familia definitiva propuesta de **4 contrastes** (`unit_thresholds` más los 3
  identificables) → `proposedAdjustedAlpha=0.0125` (0,05 / 4). El recálculo es
  obligatorio antes de cualquier sellado.
- **Síntesis para revisión humana:** `recommendedForHumanReview` contiene 3
  hashes (`H-DESIGN-24`, `H-DESIGN-25` y `H-DESIGN-28`,
  `unit_thresholds`): los únicos identificables y con cobertura evaluable.
  `H-DESIGN-27` es identificable pero su cobertura está en riesgo por `S4`.
  `hypothesesAuthorizedForPreregistration` queda vacío.

## Aislamiento y gobernanza

| Control | Valor |
| --- | --- |
| Solo lectura | `readOnly=true` |
| Hold-out | `usedHoldout=false`, `holdoutBarsParsed=false`, `holdoutBarsLoaded=0` |
| Red | `networkUsed=false` |
| Ledger / base de datos | `writesLiveLedger=false`, `writesDatabase=false`; sin escrituras |
| Compilador / perfil operativo | `mutatesCompiler=false`, `mutatesOperationalProfile=false` |
| Promoción / ACK | `profilesPromoted=0`, `ackEmitted=0` |
| Mejora empírica | `improvementDemonstrated=false` (`MEJORA EMPÍRICA NO DEMOSTRADA`) |
| Activación | `activationAllowed=false` |
| Hipótesis selladas | `sealedHypotheses=0`; `hypothesesSealed=0`; `sealed=false` |
| Prerregistro | `NO SELLADO`; `hypothesesAuthorizedForPreregistration=[]` |
| Protocolo sellado | Intacto; `protocolSha256` verificado |
| Diseño congelado | `lever-design.json` sin cambios; `162efd09…` reproducido |

## Reproducción

```powershell
.\.venv\Scripts\python.exe -m tools.adr059_2_demo_empirical.lever_design_review --workers 8
```

Dos ejecuciones consecutivas producen un JSON byte a byte idéntico (SHA-256
`56cba37dadf5f050ae4fa48cc515fac6dd34b157e0fcf26cab8920109d8db402`) y el
mismo `artifactHash`. El barrido solo usa las barras de desarrollo cargadas por
`load_cycle_development` (`holdoutBarsLoaded=0`) y es determinista con cualquier
número de workers.

## Verificación independiente

La reauditoría de solo lectura `tools/adr059_2_reaudit.py` mantiene exactamente
los siete checks y archiva su salida en
[`verificador-readonly.txt`](verificador-readonly.txt): **7 PASS · 0 PARTIAL ·
0 FAIL**. La ampliación documental se limita a `check_5_panel_api`.

## Límites y siguiente paso

La revisión no demuestra mejora de veracidad técnica ni de expectancy de
referencia, no sella hipótesis, no abre el hold-out y no autoriza promoción.
La identificación de `thresholds` como eje dominante y la pérdida de
identificabilidad de 24 de los 27 representantes restantes son hallazgos de
diseño que condicionan cualquier campaña futura. Cualquier decisión sobre
contrastes debe ser humana y explícita; si se reduce la familia a los 4
contrastes propuestos, el alpha ajustado debe fijarse en `0.0125` antes del
sellado. La separación entre `technical_veracity` (veracidad técnica) y
`reference_expectancy` (expectancy de referencia) se mantiene: una mejora en
aciertos no compensa una expectancy negativa ni viceversa. La dimensión de
puerta v2 se conserva separada: `indicator_only` no equivale a «sin efecto»
(por ejemplo, `williamsR=21`, `641e3277`, es `indicator_only` en el ciclo 3 y su
firma sigue siendo `validada`).

## Referencias

- [Artefacto de revisión de diseño](lever-design-review.json)
- [Verificador read-only](verificador-readonly.txt)
- [Diseño experimental v1 de palancas](../adr059-2-lever-design-v1-2026-12-28/README.md)
- [Artefacto de diseño experimental](../adr059-2-lever-design-v1-2026-12-28/lever-design.json)
- [Artefacto de validación de palancas](../adr059-2-lever-validation-v1-2026-12-28/lever-validation.json)
- [Artefacto v2 del diagnóstico de sensibilidad](../adr059-2-compiler-sensitivity-v2-2026-12-28/compiler-sensitivity.json)
- [Dictamen de auditoría sobre `dea637aa`](../dictamen-dea637aa-adr059-2-2026-12-28/README.md)
- [Ficha ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md)
- [Módulo puro de revisión](../../../../packages/py/analytics/src/bolsa_analytics/analysis/lever_design_review_v1.py)
- [Runner de revisión](../../../../tools/adr059_2_demo_empirical/lever_design_review.py)
- [Verificador independiente](../../../../tools/adr059_2_reaudit.py)
