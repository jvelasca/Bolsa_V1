# Dictamen de auditoría sobre la revisión de diseño v1 (`d34bfbe7`) — 2026-12-28

**Commit evaluado:** `d34bfbe7d354d793c7d01241f919d880fd58fa10`  
**Rama:** `feat/adr-059-2-demo-empirica`  
**Push:** no realizado  
**`main`:** `04796120`  
**Veredicto:** **REVISIÓN DE DISEÑO: PASS — según evidencia comunicada** · **PRERREGISTRO NO AUTORIZADO**

## Contenido

- [`dictamen-recibido.md`](dictamen-recibido.md): dictamen íntegro recibido.
- [`verificador-readonly.txt`](verificador-readonly.txt): salida del verificador
  independiente de solo lectura `tools/adr059_2_reaudit.py` tras ampliar sus
  comprobaciones documentales sobre este dictamen.

## Evaluación de resultados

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

La reducción de los 28 borradores a 6 unidades independientes efectivas cambia
sustancialmente la interpretación estadística de la campaña futura.

## Los tres candidatos

Los únicos candidatos recomendados para revisión humana son `H-DESIGN-24`
(`48945b0b`), `H-DESIGN-25` (`ab6588a5`) y `H-DESIGN-28` (`49ac785f`,
`unit_thresholds`), eje propio con 961 de 2.889 ventanas y 127 episodios. La
selección está justificada, pero **no equivale a autorización para prerregistrar
ni a confirmación de eficacia**.

## Multiplicidad

La propuesta de reducir de 28 borradores a 4 contrastes definitivos permite
plantear `proposedAdjustedAlpha=0.0125` (0,05 / 4). Es correcto conservar
`0.001786` (0,05 / 28) en el artefacto histórico y recalcular el umbral antes de
sellar el conjunto definitivo; el nuevo umbral no debe aplicarse retroactivamente
a resultados ya observados.

## Condiciones antes del prerregistro

1. Justificación de por qué los cuatro contrastes definitivos son identificables
   y no redundantes.
2. Resolución de la limitación de potencia: `S4` exige 10 episodios por pliegue.
3. Definición previa de los criterios de aceptación y rechazo para cada
   contraste.
4. Congelación de las configuraciones, corpus de desarrollo, código y hashes.
5. Autorización humana explícita antes del sellado.

Se advierte expresamente que seis unidades independientes efectivas no
equivalen a seis réplicas estadísticas suficientes: la potencia debe justificarse
con la unidad experimental real, no con las 80.892 evaluaciones
representante-ventana.

## Dictamen final y estado de gobernanza

La revisión de diseño v1 queda **cerrada** con PASS según los resultados
comunicados.

| Elemento | Estado |
| --- | --- |
| Commit | `d34bfbe7` |
| Rama | `feat/adr-059-2-demo-empirica` |
| Push | No realizado |
| `main` | `04796120` |
| Revisión de diseño v1 | CERRADA — PASS |
| Prerregistro | NO AUTORIZADO |
| Hipótesis autorizadas o selladas | 0 |
| Hold-out | CERRADO |
| `improvementDemonstrated` | `false` |
| `activationAllowed` | `false` |
| Compilador, perfil operativo, ledger y base de datos | Sin cambios |
| Verificador | 7 PASS / 0 PARTIAL / 0 FAIL |

Recomendación: no iniciar todavía una campaña experimental. La siguiente
actuación debe ser una decisión humana documentada sobre los contrastes
definitivos y la suficiencia de potencia. No hay motivo para tocar `main`, hacer
push o modificar los componentes operativos.

La valoración del dictamen recibido es documental: no inspeccionó directamente
`d34bfbe7` ni reprodujo el artefacto.

La ampliación documental de `check_5_panel_api` mantiene exactamente los siete checks
y conserva `dictamen-recibido.md` sin alteraciones.

## Referencias

- [Revisión de diseño v1 de palancas](../adr059-2-lever-design-review-v1-2026-12-28/README.md)
- [Diseño experimental v1 de palancas](../adr059-2-lever-design-v1-2026-12-28/README.md)
- [Dictamen de auditoría sobre `dea637aa`](../dictamen-dea637aa-adr059-2-2026-12-28/README.md)
- [Ficha ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md)
- [Verificador read-only](../../../../tools/adr059_2_reaudit.py)
- Salida archivada del verificador: [`verificador-readonly.txt`](verificador-readonly.txt)

Hashes referenciados: revisión de diseño v1 `artifactHash`
`f0c0c226b36bef95f8b24e12cf6bae2485569581dbce435c241cf3232adad5a0` y diseño
experimental v1 `artifactHash`
`162efd095553b51a01039b8ede8783496e96c6b6d3f57520e50be9fe1c2524ec`.
