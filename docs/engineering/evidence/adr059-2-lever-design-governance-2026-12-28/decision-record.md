# Decisión de gobernanza del diseño experimental ADR-059.2 — 2026-12-28

**Estado:** DECISIÓN HUMANA REGISTRADA — OPCIÓN C (NO PRERREGISTRAR AHORA)
**Prerregistro:** NO AUTORIZADO · NO SELLADO
**Hipótesis autorizadas o selladas:** 0
**Hold-out:** CERRADO (no abierto; `holdoutBarsLoaded=0`)
**Mejora empírica:** NO DEMOSTRADA (`improvementDemonstrated=false`)
**Activación:** `activationAllowed=false`

Este documento recoge la evidencia read-only de potencia por pliegue
([`lever-design-power.json`](lever-design-power.json)) y el registro de la
decisión humana adoptada el 2026-12-28: **Opción C — no prerregistrar ahora**.
La decisión no autoriza campaña confirmatoria, no abre el hold-out, no sella
hipótesis y no modifica umbrales, pliegues ni criterios.

## Antecedentes

- Rama `feat/adr-059-2-demo-empirica`; `main` intacto en `04796120`; sin push.
- Revisión de diseño v1 congelada: `artifactHash`
  `f0c0c226b36bef95f8b24e12cf6bae2485569581dbce435c241cf3232adad5a0`.
- Recomendados para revisión humana en la revisión v1: `H-DESIGN-24`
  (`indicatorPeriods.cmo=10`), `H-DESIGN-25` (`indicatorPeriods.cmo=14`) y
  `H-DESIGN-28` (`thresholds`, `unit_thresholds`).
- `H-DESIGN-27` (`indicatorPeriods.williamsR=7`) era identificable pero quedaba
  `at_risk` en `S4` con la estimación anterior.
- El dictamen recibido sobre `6163262b` solicita como siguiente hito una
  decisión de gobernanza sobre los contrastes definitivos y la suficiencia de
  potencia, no otro expediente documental.

## Evidencia de potencia real por pliegue

La revisión v1 estimaba `episodesPerFold = episodios_total // 3` sobre el total
de los tres ciclos. El artefacto nuevo recompila las firmas en desarrollo y
reparte los episodios no solapados entre las **9 celdas ciclo × pliegue**
reales del corpus, aplicando la purga por horizonte de 20 velas de
`experiment_v1`: un episodio cuya ventana de medición cruza el corte del pliegue
no cuenta en ese pliegue.

| Contraste | Firma de contraste | Ventanas | Episodios | Asignados | Purgados | Mín. por pliegue | Máx. por pliegue | S4 real | Cobertura real | Revisión v1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |
| `H-DESIGN-24` | residual vs `thresholds` | 83 | 45 | 39 | 6 | 1 | 8 | `at_risk` | `at_risk` | `evaluable` (15) |
| `H-DESIGN-25` | residual vs `thresholds` | 48 | 32 | 27 | 5 | 1 | 8 | `at_risk` | `at_risk` | `evaluable` (10) |
| `H-DESIGN-27` | residual vs `thresholds` | 33 | 24 | 21 | 3 | 0 | 4 | `not_evaluable` | `not_evaluable` | `at_risk` (8) |
| `H-DESIGN-28` | propia (`thresholds`) | 961 | 127 | 105 | 22 | 6 | 15 | `at_risk` | `at_risk` | `evaluable` (42) |

Episodios por celda ciclo-pliegue (`cNfM=episodios`):

| Contraste | c1f1 | c1f2 | c1f3 | c2f1 | c2f2 | c2f3 | c3f1 | c3f2 | c3f3 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `H-DESIGN-24` | 1 | 8 | 5 | 4 | 4 | 8 | 1 | 4 | 4 |
| `H-DESIGN-25` | 1 | 8 | 3 | 4 | 5 | 1 | 2 | 1 | 2 |
| `H-DESIGN-27` | 1 | 3 | 4 | 3 | 4 | 0 | 2 | 2 | 2 |
| `H-DESIGN-28` | 7 | 14 | 14 | 6 | 14 | 13 | 8 | 14 | 15 |

Umbral vigente: `MIN_FOLD_CLOSED=10`. Ningún finalista alcanza 10 episodios en
todos sus pliegues: **0 `evaluable` · 3 `at_risk` · 1 `not_evaluable`** en
cobertura real, frente a los 3 `evaluable` de la estimación anterior. La
limitación de potencia no está resuelta; el mínimo real por pliegue es 6 para
`H-DESIGN-28` y 1 para `H-DESIGN-24` y `H-DESIGN-25`. Para `H-DESIGN-27` hay
un pliegue con 0 episodios (c2f3).

Las cifras de hold-out del artefacto son solo estimaciones (`int(episodios ×
0.2)`); no se cargó ninguna barra de hold-out.

## Evidencia de solapamiento de los finalistas

Comparación de firmas de contraste (residual frente a `thresholds` o propia):

| Par | Eje | Intersección | Unión | Jaccard | Coef. solapamiento | Clasificación | Redundante (umbral 0,5) |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| `H-DESIGN-24` / `H-DESIGN-25` | `indicatorPeriods.cmo` | 39 | 92 | 0,423913 | 0,812500 | `partial_overlap` | No |
| `H-DESIGN-24` / `H-DESIGN-27` | cmo / williamsR | 0 | 116 | 0,0 | 0,0 | `disjoint` | No |
| `H-DESIGN-24` / `H-DESIGN-28` | cmo / thresholds | 0 | 1044 | 0,0 | 0,0 | `disjoint` | No |
| `H-DESIGN-25` / `H-DESIGN-27` | cmo / williamsR | 0 | 81 | 0,0 | 0,0 | `disjoint` | No |
| `H-DESIGN-25` / `H-DESIGN-28` | cmo / thresholds | 0 | 1009 | 0,0 | 0,0 | `disjoint` | No |
| `H-DESIGN-27` / `H-DESIGN-28` | williamsR / thresholds | 0 | 994 | 0,0 | 0,0 | `disjoint` | No |

Foco `H-DESIGN-24` / `H-DESIGN-25`:

- Firma de contraste (residual): Jaccard 0,423913; coeficiente de solapamiento
  0,8125; `P(H-DESIGN-25 | H-DESIGN-24)=0,469880`;
  `P(H-DESIGN-24 | H-DESIGN-25)=0,8125`; no cruza el umbral de redundancia
  0,5, pero comparte el mismo parámetro `indicatorPeriods.cmo` y un 81,25 % de
  la firma más pequeña.
- Firma completa (como en la revisión v1): Jaccard 0,301587; coeficiente de
  solapamiento 0,626374; intersección 57; unión 189.
- Decisión humana obligatoria: justificar por qué ambos contrastes del eje
  `cmo` son identificables y no redundantes, o retirar uno de la familia.

## Opciones de gobernanza

La evidencia real de pliegues cambia el alcance de las opciones respecto a la
propuesta de la revisión v1. **Decisión adoptada: Opción C.** Las opciones A y B
no fueron seleccionadas.

### Opción A — Familia de 3 contrastes (NO SELECCIONADA)

`H-DESIGN-24`, `H-DESIGN-25`, `H-DESIGN-28`; excluir `H-DESIGN-27`;
`alpha ajustado = 0.05 / 3 = 0.016667` (propuesta, no aplicada).

Consecuencia con la evidencia real: los tres contrastes quedan por debajo de
`MIN_FOLD_CLOSED=10` en el mínimo real por pliegue (1, 1 y 6). Esta opción no
resuelve por sí sola la condición 2 de potencia; si se elige, debe acompañarse
de una decisión explícita sobre cómo resolver la insuficiencia de potencia antes
de sellar, sin relajar la puerta en este ciclo.

### Opción B — Familia de 4 contrastes (NO SELECCIONADA)

`H-DESIGN-24`, `H-DESIGN-25`, `H-DESIGN-27`, `H-DESIGN-28`;
`alpha ajustado = 0.05 / 4 = 0.0125` (propuesta, no aplicada).

Consecuencia con la evidencia real: `H-DESIGN-27` no acredita `S4` (mínimo 0
episodios en un pliegue; 24 episodios totales). Incluirlo sin resolver la
potencia contradice la condición 2 y la propia regla de no relajar puertas; no
debe incluirse solo para mantener la familia de 4.

### Opción C — No prerregistrar ahora (SELECCIONADA)

No sellar hipótesis en este ciclo; cerrar el diseño actual como resultado
negativo de diseño sin nueva campaña. Mantener los artefactos congelados, el
hold-out cerrado, 0 hipótesis selladas y `improvementDemonstrated=false`.

La Opción C no autoriza campaña confirmatoria ni la apertura del hold-out; no
relaja `MIN_FOLD_CLOSED=10`; no usa el hold-out para corregir retrospectivamente
el diseño; no fija ni aplica un alpha nuevo y conserva `0.001786` como valor
histórico.

## Condiciones del dictamen antes del prerregistro

| Condición | Evidencia actual | Estado |
| --- | --- | --- |
| 1. Justificación de identificabilidad y no redundancia de los contrastes definitivos | Identificabilidad congelada y solapamiento de finalistas calculado; el par `cmo` comparte eje y presenta solape 0,8125 aunque no cruza el umbral 0,5 | Evidencia técnica lista; justificación humana PENDIENTE |
| 2. Resolución de la limitación de potencia (`S4` exige 10 episodios por pliegue) | Reparto real en 9 celdas ciclo-pliegue: mínimo 1, 1, 0 y 6; 0/4 evaluables | NO RESUELTA — condición abierta |
| 3. Criterios de aceptación y rechazo definidos previamente para cada contraste | Criterios borrador `S1`–`S5`, `R1`–`R2`, `I1`–`I2` conservados; alpha propuesto por familia en el artefacto | PENDIENTE de fijación y decisión humana |
| 4. Congelación de configuraciones, corpus de desarrollo, código y hashes | Hashes de diseño, validación, sensibilidad, revisión, manifiestos y prerregistros registrados en el artefacto | Evidencia registrada; congelación de sellado PENDIENTE |
| 5. Autorización humana explícita antes del sellado | `hypothesesAuthorizedForPreregistration=[]`, `hypothesesSealed=0`, `sealed=false` | PENDIENTE |

## Registro de decisión humana

Registro cumplimentado el 2026-12-28 tras revisión humana del dictamen de
potencia y gobernanza. El prerregistro sigue NO AUTORIZADO y NO SELLADO.

- Opción seleccionada (A / B / C): **C — No prerregistrar ahora**
- Familia definitiva y `configHash` de cada contraste: **Ninguna** (no se
  conserva ni sella familia; A familia de 3 y B familia de 4 no seleccionadas)
- Justificación de no redundancia del eje `indicatorPeriods.cmo` (si aplica): No
  aplica, porque no se conserva ningún contraste. Se deja constancia de que el
  solapamiento residual `H-DESIGN-24`/`H-DESIGN-25` (Jaccard `0.423913`,
  coeficiente de solapamiento `0.8125`; firma completa `0.301587` y `0.626374`)
  no fue justificado explícitamente y permanece sin resolver.
- Resolución de potencia (`S4`, episodios por pliegue) o motivo de no
  prerregistrar: **No prerregistrar**. La potencia no está resuelta: mínimos
  reales por pliegue de 1 (`H-DESIGN-24`), 1 (`H-DESIGN-25`), 0 (`H-DESIGN-27`,
  `not_evaluable`) y 6 (`H-DESIGN-28`), todos por debajo de
  `MIN_FOLD_CLOSED=10`; cobertura real 0 evaluables · 3 en riesgo · 1 no
  evaluable. No se relaja el umbral ni se usa el hold-out para corregir
  retrospectivamente el diseño. El diseño actual se cierra como resultado
  negativo de diseño sin nueva campaña.
- Criterios de aceptación y rechazo por contraste: No se fijan criterios de
  sellado porque no hay familia candidata ni prerregistro autorizado.
- `alpha ajustado` fijado antes del sellado: No se fija ningún alpha nuevo; se
  conserva `0.001786` como valor histórico de 28 borradores sin reinterpretarlo
  retroactivamente.
- Hashes de configuraciones, corpus, código y artefactos congelados: Se
  mantienen los artefactos congelados existentes y el artefacto de potencia
  `artifactHash`
  `3f44e64474d3885be628c939bc0b2c1bc4eccac7157885ba194f94b3f2bb1b1d`; sin
  sellado nuevo.
- Autorización humana explícita: [ ] Sí  [X] No
- Responsable: `jvelasca`
- Fecha: `2026-12-28`
- Firma / constancia: Decisión humana documentada en este expediente; dictamen
  de auditoría archivado en
  [`dictamen-potencia-gobernanza-adr059-2-2026-12-28`](../dictamen-potencia-gobernanza-adr059-2-2026-12-28/README.md)

## Estado de gobernanza al emitir este expediente

- Hito de potencia y gobernanza: COMPLETADO con PASS técnico; puerta de
  autorización experimental NO SUPERADA (prerregistro bloqueado).
- Decisión humana: Opción C — no prerregistrar ahora (2026-12-28).
- Revisión de diseño v1: CERRADA con PASS documental.
- Prerregistro: NO AUTORIZADO y NO SELLADO.
- Hipótesis autorizadas o selladas: 0.
- Hold-out: CERRADO; `usedHoldout=false`; `holdoutBarsLoaded=0`.
- Mejora empírica: NO DEMOSTRADA; `improvementDemonstrated=false`.
- `activationAllowed=false`; 0 perfiles promovidos; 0 ACK emitidos.
- Compilador, perfil operativo, ledger y base de datos sin cambios.
- `main` en `04796120`; sin push.
- Verificador read-only: 7 PASS / 0 PARTIAL / 0 FAIL (sin cambios en
  `check_5_panel_api`).

## Referencias

- [Artefacto de potencia por pliegue](lever-design-power.json)
- [Revisión de diseño v1](../adr059-2-lever-design-review-v1-2026-12-28/README.md)
- [Diseño experimental v1](../adr059-2-lever-design-v1-2026-12-28/README.md)
- [Dictamen de auditoría sobre `d34bfbe7`](../dictamen-d34bfbe7-adr059-2-2026-12-28/README.md)
- [Ficha ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md)
- [Verificador read-only](../../../../tools/adr059_2_reaudit.py)
