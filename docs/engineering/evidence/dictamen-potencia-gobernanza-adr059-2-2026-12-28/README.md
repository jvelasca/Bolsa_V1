# Dictamen de auditoría de potencia y gobernanza ADR-059.2 — 2026-12-28

**Milestone evaluado:** hito de potencia y gobernanza sobre el árbol de trabajo
no confirmado a partir de `6163262b0364c81edd45b46d01638edb7ff3b6dc`
(`lever-design-power.json`, `artifactHash`
`3f44e64474d3885be628c939bc0b2c1bc4eccac7157885ba194f94b3f2bb1b1d`)  
**Rama:** `feat/adr-059-2-demo-empirica`  
**Push:** no realizado  
**`main`:** `04796120`  
**Veredicto:** **POTENCIA Y GOBERNANZA: PASS TÉCNICO** · **PRERREGISTRO BLOQUEADO**

## Contenido

- [`dictamen-recibido.md`](dictamen-recibido.md): dictamen íntegro recibido.
- [`verificador-readonly.txt`](verificador-readonly.txt): salida del verificador
  independiente de solo lectura `tools/adr059_2_reaudit.py` ejecutado tras
  archivar este dictamen y registrar la decisión humana.

## Evaluación de resultados

| Hipótesis | Mín. por pliegue | Máx. por pliegue | Cobertura |
| --- | ---: | ---: | --- |
| `H-DESIGN-24` | 1 | 8 | `at_risk` |
| `H-DESIGN-25` | 1 | 8 | `at_risk` |
| `H-DESIGN-27` | 0 | 4 | `not_evaluable` |
| `H-DESIGN-28` | 6 | 15 | `at_risk` |

Resultado global: **0 evaluables · 3 en riesgo · 1 no evaluable**. Ninguna
hipótesis satisface las condiciones de potencia y cobertura con
`MIN_FOLD_CLOSED=10`.

## Observaciones estadísticas

- Solapamiento residual `H-DESIGN-24`/`H-DESIGN-25`: Jaccard `0.423913`,
  coeficiente de solapamiento `0.8125`; firma completa `0.301587` y `0.626374`.
  No cruza el umbral formal de redundancia `0,5`, pero la dependencia del eje
  `indicatorPeriods.cmo` exigiría justificación humana explícita para conservar
  ambos contrastes.
- Multiplicidad propuesta: 3 contrastes → `0.016667`; 4 contrastes → `0.0125`;
  se conserva `0.001786` histórico sin reinterpretarlo retroactivamente.

## Decisión humana y estado de gobernanza

El dictamen completo el hito técnico, pero no supera la puerta de autorización
experimental. La decisión humana registrada es la **Opción C — No prerregistrar
ahora** en
[`decision-record.md`](../adr059-2-lever-design-governance-2026-12-28/decision-record.md).

| Invariante | Estado |
| --- | --- |
| `usedHoldout` | `false` |
| `holdoutBarsLoaded` | `0` |
| `improvementDemonstrated` | `false` |
| `activationAllowed` | `false` |
| Hipótesis autorizadas | 0 |
| Hipótesis selladas | 0 |
| Escrituras ledger/BD | Ninguna |
| Cambios compilador/perfil | Ninguno |

No hay evidencia suficiente para iniciar la campaña confirmatoria, no hay
hipótesis autorizadas para prerregistro, no debe abrirse el hold-out y no existe
mejora empírica demostrada. No se relaja `MIN_FOLD_CLOSED=10` ni se usa el
hold-out para corregir retrospectivamente el diseño.

## Dictamen final y estado

La valoración recibida es documental: no inspeccionó directamente los archivos
ni reprodujo las ejecuciones comunicadas. Las 28 pruebas, las 17 pruebas
específicas, Ruff y la reproducción determinista respaldan la consistencia
técnica, no la suficiencia estadística.

| Elemento | Estado |
| --- | --- |
| Rama | `feat/adr-059-2-demo-empirica` |
| Push | No realizado |
| `main` | `04796120` |
| Hito de potencia y gobernanza | COMPLETADO — PASS técnico |
| Puerta de autorización experimental | NO SUPERADA — prerregistro bloqueado |
| Decisión humana | Opción C — no prerregistrar ahora |
| Prerregistro | NO AUTORIZADO · NO SELLADO |
| Hipótesis autorizadas o selladas | 0 |
| Hold-out | CERRADO |
| `improvementDemonstrated` | `false` |
| `activationAllowed` | `false` |
| Compilador, perfil operativo, ledger y base de datos | Sin cambios |
| Verificador | 7 PASS / 0 PARTIAL / 0 FAIL |

## Referencias

- [Hito de gobernanza del diseño experimental](../adr059-2-lever-design-governance-2026-12-28/README.md)
- [Decisión humana registrada](../adr059-2-lever-design-governance-2026-12-28/decision-record.md)
- [Artefacto de potencia por pliegue](../adr059-2-lever-design-governance-2026-12-28/lever-design-power.json)
- [Dictamen de auditoría sobre `d34bfbe7`](../dictamen-d34bfbe7-adr059-2-2026-12-28/README.md)
- [Revisión de diseño v1 de palancas](../adr059-2-lever-design-review-v1-2026-12-28/README.md)
- [Ficha ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md)
- [Verificador read-only](../../../../tools/adr059_2_reaudit.py)
- Salida archivada del verificador: [`verificador-readonly.txt`](verificador-readonly.txt)
