# Dictamen de auditoría de la validación de palancas ADR-059.2 — 2026-12-28

**Commit evaluado:** `c0265ec1cd8fa85cb8706e722b0e5d0a46c6e29f`  
**Rama:** `feat/adr-059-2-demo-empirica`  
**Push:** no realizado  
**`main`:** `04796120`  
**Veredicto:** **VALIDACIÓN DE PALANCAS PASS** según evidencia comunicada · fase `lever_validation_v1` cerrada · **MEJORA EMPÍRICA NO DEMOSTRADA**

## Contenido

- [`dictamen-recibido.md`](dictamen-recibido.md): dictamen íntegro recibido.
- [`verificador-readonly.txt`](verificador-readonly.txt): salida del verificador
  independiente de solo lectura `tools/adr059_2_reaudit.py` con la ampliación
  documental limitada a `check_5_panel_api`.

## Evaluación de resultados

| Control | Resultado |
| --- | --- |
| Palancas evaluadas | 44/44 |
| Evaluaciones palanca-ventana | 127.116 |
| Efectos no observados | 0 |
| Efectos colaterales | 0 |
| Errores de trazabilidad | 0 |
| Equivalencia de línea base | 2.889/2.889 |
| Criterios comparables | 5/5 |
| Controles negativos conservados | 8/8 |
| Reproducción determinista | PASS |
| Reauditoría | 7 PASS / 0 PARTIAL / 0 FAIL |

La validación de solo lectura archiva las 44 palancas en el expediente
[`adr059-2-lever-validation-v1-2026-12-28`](../adr059-2-lever-validation-v1-2026-12-28/README.md)
con `artifactHash`
`d44e4eb39352be4836d732fca31fe6621c9bc48bc44ed36c7b75797af9c6aa79`.

## Distinción que se conserva

La clasificación de la puerta v2 y la observación del efecto declarado son
dimensiones separadas; `indicator_only` no equivale a «sin efecto»:

- 43 palancas mantienen la clasificación `effective_lever` en los tres ciclos.
- 44 palancas son efectivas en al menos un ciclo.
- `indicatorPeriods.williamsR=21` (`configHash`
  `641e32777f71ef954414bdf4616db1138293f576ab85b7162e608efed2fb3d73`) cambia
  el voto objetivo en todas las ventanas; en el tercer ciclo la puerta v2 lo
  clasifica como `indicator_only` (fracción de cambio de decisión 0,007269 <
  0,01) pero su veredicto de validación sigue siendo `validada`.

## Estado de la investigación

| Fase | Estado | Alcance |
| --- | --- | --- |
| 1. Diagnóstico del compilador | CERRADO | Registro v2 reproducible; 52 configuraciones válidas |
| 2. Validación independiente de palancas | CERRADO | 44/44 cumplen el contrato causal declarado en desarrollo |
| 3. Demostración de mejora empírica | NO DEMOSTRADA | No se acredita mayor veracidad, expectancy ni robustez |
| 4. Hold-out y promoción | NO ABIERTOS | Sin selección para prerregistro, ACK ni perfiles promovidos |

## Dictamen sobre el cierre

Según la evidencia comunicada, la validación técnica de `lever_validation_v1`
queda cerrada. El commit `c0265ec1` archiva el dictamen v2 y mantiene la
separación entre evidencia histórica, contrato de validación y motor
experimental. No se modifica el compilador ni el perfil operativo.

La siguiente decisión es de diseño experimental: definir cómo seleccionar y
agrupar palancas, evitar comparaciones redundantes y prerregistrar hipótesis con
criterios de éxito y rechazo inequívocos antes de abrir otra campaña. Esa
propuesta se archiva en el expediente
[`adr059-2-lever-design-v1-2026-12-28`](../adr059-2-lever-design-v1-2026-12-28/README.md)
como borrador no sellado.

La valoración del auditor es documental: no reprodujo directamente las 127.116
evaluaciones ni inspeccionó el commit.

## Estado de gobernanza

| Elemento | Estado |
| --- | --- |
| Commit | `c0265ec1` |
| Rama | `feat/adr-059-2-demo-empirica` |
| Push | No realizado |
| `main` | `04796120` |
| Verificador | 7 PASS / 0 PARTIAL / 0 FAIL |
| Validación de palancas | 44 validadas; 127.116 evaluaciones palanca-ventana |
| Hold-out | No abierto; `usedHoldout=false` |
| Perfil promovido | Ninguno; 0 perfiles promovidos |
| ACK emitidos | 0 ACK emitidos |
| Ledger y base de datos | Sin escrituras |
| Protocolo sellado | Intacto |
| `improvementDemonstrated` | `false` |
| `activationAllowed` | `false` |

La ampliación documental de `check_5_panel_api` mantiene exactamente los siete checks y conserva `dictamen-recibido.md` sin alteraciones.

## Referencias

- [Validación independiente de palancas v1](../adr059-2-lever-validation-v1-2026-12-28/README.md)
- [Artefacto de validación de palancas](../adr059-2-lever-validation-v1-2026-12-28/lever-validation.json)
- [Diseño experimental v1 (borrador no sellado)](../adr059-2-lever-design-v1-2026-12-28/README.md)
- [Dictamen de auditoría sobre `4f253647`](../dictamen-4f253647-adr059-2-2026-12-28/README.md)
- [Expediente de la campaña empírica](../adr059-2-demo-empirica-2026-12-28/README.md)
- [Ficha ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md)
- [Verificador read-only](../../../../tools/adr059_2_reaudit.py)
