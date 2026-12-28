# Hito de gobernanza del diseño experimental ADR-059.2 — 2026-12-28

**Tipo:** evidencia read-only de potencia real por pliegue walk-forward y
documento de decisión humana previo al prerregistro.
**Artefacto:** [`lever-design-power.json`](lever-design-power.json)
(`lever_design_power_v1`, `artifactHash`
`3f44e64474d3885be628c939bc0b2c1bc4eccac7157885ba194f94b3f2bb1b1d`)
**Decisión humana:** [`decision-record.md`](decision-record.md) —
**DECISIÓN HUMANA REGISTRADA — OPCIÓN C (NO PRERREGISTRAR AHORA)**
**Dictamen de auditoría:** [POTENCIA Y GOBERNANZA: PASS TÉCNICO · PRERREGISTRO BLOQUEADO](../dictamen-potencia-gobernanza-adr059-2-2026-12-28/README.md)
**Prerregistro:** NO AUTORIZADO · NO SELLADO
**Mejora empírica:** NO DEMOSTRADA (`improvementDemonstrated=false`,
`activationAllowed=false`)

## Propósito y límites

La revisión de diseño v1 cerró con PASS documental y señaló dos exigencias
antes de sellar: justificar la no redundancia de los contrastes definitivos y
resolver la limitación de potencia (`S4` exige 10 episodios por pliegue). Este
expediente cubre la primera con evidencia cuantitativa de solapamiento y
resuelve la segunda con el reparto real de episodios entre las 9 celdas
ciclo × pliegue del corpus congelado.

Es un cálculo de solo lectura. No sella ni autoriza hipótesis, no abre el
hold-out, no lanza una campaña, no modifica el compilador, el perfil operativo,
el ledger ni la base de datos, y no altera los artefactos congelados ni el
verificador.

## Contenido

- [`lever-design-power.json`](lever-design-power.json): artefacto reproducible
  `lever_design_power_v1`.
- [`decision-record.md`](decision-record.md): opciones A/B/C, consecuencias de
  multiplicidad, trazabilidad de las cinco condiciones del dictamen y registro
  de decisión humana cumplimentado con la **Opción C**.
- [`verificador-readonly.txt`](verificador-readonly.txt): salida del
  verificador independiente `tools/adr059_2_reaudit.py` (7 checks, 7 PASS /
  0 PARTIAL / 0 FAIL).
- [`dictamen-potencia-gobernanza-adr059-2-2026-12-28`](../dictamen-potencia-gobernanza-adr059-2-2026-12-28/README.md):
  dictamen íntegro recibido y estado de gobernanza archivado.

## Resultado de potencia real por pliegue

La estimación anterior `episodios_total // 3` se sustituye por el reparto real
de cada episodio no solapado en los 3 pliegues congelados de su ciclo, con
purga por horizonte de 20 velas. La clasificación `S4` usa el mínimo observado
entre las 9 celdas ciclo-pliegue.

| Contraste | Ventanas | Episodios | Mín. por pliegue | Máx. por pliegue | S4 real | Cobertura real | Revisión v1 |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- |
| `H-DESIGN-24` (`cmo=10`) | 83 | 45 | 1 | 8 | `at_risk` | `at_risk` | `evaluable` (15) |
| `H-DESIGN-25` (`cmo=14`) | 48 | 32 | 1 | 8 | `at_risk` | `at_risk` | `evaluable` (10) |
| `H-DESIGN-27` (`williamsR=7`) | 33 | 24 | 0 | 4 | `not_evaluable` | `not_evaluable` | `at_risk` (8) |
| `H-DESIGN-28` (`thresholds`) | 961 | 127 | 6 | 15 | `at_risk` | `at_risk` | `evaluable` (42) |

**Conteo de cobertura real:** 0 `evaluable` · 3 `at_risk` · 1
`not_evaluable` (frente a 3 `evaluable` en la revisión v1). El umbral
`MIN_FOLD_CLOSED=10` no se alcanza en el mínimo real de ningún finalista; la
limitación de potencia queda abierta para decisión humana.

## Evidencia de no redundancia

- Firmas de contraste (residual frente a `thresholds` o propia): 6 pares
  comparados, 0 redundantes con umbral de Jaccard 0,5, 5 `disjoint` y 1
  `partial_overlap`.
- Par `H-DESIGN-24` / `H-DESIGN-25`, mismo eje `indicatorPeriods.cmo`: firma
  residual con Jaccard 0,423913, coeficiente de solapamiento 0,8125 e
  intersección 39; firma completa con Jaccard 0,301587 y coeficiente de
  solapamiento 0,626374. No cruza el umbral de redundancia, pero la decisión
  humana debe justificar explícitamente mantener ambos contrastes del eje `cmo`
  o retirar uno.

## Multiplicidad

Se conserva el `0.001786` histórico de 28 borradores y no se aplica ningún
alpha nuevo retroactivamente. El artefacto propone:

| Opción | Familia | Tamaño | Alpha propuesto |
| --- | --- | ---: | ---: |
| A | `H-DESIGN-24`, `H-DESIGN-25`, `H-DESIGN-28` | 3 | 0.016667 |
| B | `H-DESIGN-24`, `H-DESIGN-25`, `H-DESIGN-27`, `H-DESIGN-28` | 4 | 0.012500 |

Cualquier alpha definitivo debe recalcularse y fijarse antes del sellado. Con la
decisión humana C registrada no se fija ningún alpha nuevo y se conserva
`0.001786` como valor histórico.

## Decisión humana registrada

El 2026-12-28 el responsable humano (`jvelasca`) registró la **Opción C — no
prerregistrar ahora** en [`decision-record.md`](decision-record.md): el diseño
actual se cierra como resultado negativo de diseño sin nueva campaña. No se
sella familia, no se relaja `MIN_FOLD_CLOSED=10`, no se abre el hold-out y no se
aplica ningún alpha nuevo. La puerta de autorización experimental no queda
superada y el prerregistro permanece bloqueado.

## Reproducción

```powershell
.\.venv\Scripts\python.exe -m tools.adr059_2_demo_empirical.lever_design_power --workers 8
```

Dos ejecuciones consecutivas con `--workers 8` produjeron el mismo
`artifactHash`
`3f44e64474d3885be628c939bc0b2c1bc4eccac7157885ba194f94b3f2bb1b1d` y un JSON
idéntico salvo `generatedAt`. El artefacto fija `sourceCommit` `6163262b`,
verifica el protocolo sellado y reproduce las firmas de los cuatro finalistas
frente a `lever-design.json` (`162efd09…`), `lever-validation.json`
(`d44e4eb3…`), `compiler-sensitivity.json` v2 (`5bcab290…`) y
`lever-design-review.json` (`f0c0c226…`).

## Verificación y gobernanza

- Verificador read-only: **7 checks, 7 PASS / 0 PARTIAL / 0 FAIL**; sin cambios
  en `check_5_panel_api`.
- `readOnly=true`, `usedHoldout=false`, `holdoutBarsParsed=false`,
  `holdoutBarsLoaded=0`, `writesLiveLedger=false`, `writesDatabase=false`,
  `mutatesCompiler=false`, `mutatesOperationalProfile=false`.
- `hypothesesSealed=0`, `hypothesesAuthorizedForPreregistration=[]`,
  `sealed=false`, `preregistrationAuthorized=false`, `holdoutNotOpened=true`.
- `improvementDemonstrated=false`, `activationAllowed=false`,
  `profilesPromoted=0`, `ackEmitted=0`.
- Rama `feat/adr-059-2-demo-empirica`; sin push; `main` intacto en `04796120`.

## Referencias

- [Decisión humana registrada](decision-record.md)
- [Dictamen de auditoría de potencia y gobernanza](../dictamen-potencia-gobernanza-adr059-2-2026-12-28/README.md)
- [Revisión de diseño v1 de palancas](../adr059-2-lever-design-review-v1-2026-12-28/README.md)
- [Diseño experimental v1 de palancas](../adr059-2-lever-design-v1-2026-12-28/README.md)
- [Dictamen de auditoría sobre `d34bfbe7`](../dictamen-d34bfbe7-adr059-2-2026-12-28/README.md)
- [Ficha ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md)
- [Módulo puro de potencia](../../../../packages/py/analytics/src/bolsa_analytics/analysis/lever_design_power_v1.py)
- [Runner de potencia](../../../../tools/adr059_2_demo_empirical/lever_design_power.py)
- [Verificador read-only](../../../../tools/adr059_2_reaudit.py)
