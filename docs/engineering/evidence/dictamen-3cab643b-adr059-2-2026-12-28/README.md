# Dictamen de la campaña empírica sobre `3cab643b` — 2026-12-28

**Commit evaluado:** `3cab643b37bfb68b1f6342598e422b8ec67fb4cd`  
**Rama:** `feat/adr-059-2-demo-empirica`  
**Punto de partida:** `b755a97a`  
**`main`:** `04796120`  
**Veredicto:** **MEJORA EMPÍRICA NO DEMOSTRADA** — `0 / 8` (0 CONFIRMADA · 8 REFUTADA · 0 INCONCLUSA)

## Contenido

- [`dictamen-recibido.md`](dictamen-recibido.md): dictamen íntegro recibido.
- [`verificador-readonly.txt`](verificador-readonly.txt): salida del verificador
  independiente de solo lectura `tools/adr059_2_reaudit.py` tras ampliar sus
  comprobaciones documentales sobre este dictamen.
- [`../revision-diagnostica-campana-adr059-2-2026-12-28/README.md`](../revision-diagnostica-campana-adr059-2-2026-12-28/README.md):
  revisión diagnóstica de solo lectura de las ocho refutaciones.

## Validación realizada

| Control | Resultado |
| --- | --- |
| Protocolo sellado antes de evaluar | PASS comunicado |
| Ocho experimentos preregistrados | PASS comunicado |
| Tres ciclos independientes | PASS comunicado |
| Corpus congelados con SHA-256 | PASS comunicado |
| Prerregistro anterior a cada evaluación | PASS comunicado |
| Puertas de desarrollo y walk-forward | PASS comunicado |
| Hold-out no abierto ante candidatos rechazados | PASS; decisión correcta |
| Corrección Bonferroni | PASS comunicado |
| Reproducibilidad | PASS comunicado |
| Ausencia de promoción y ACK | PASS |

- Resultado empírico: **0 CONFIRMADA · 8 REFUTADA · 0 INCONCLUSA**.
- Dictamen de campaña: **MEJORA EMPÍRICA NO DEMOSTRADA**;
  `improvementDemonstrated=false`.
- **Promoción:** 0 perfiles promovidos, 0 ACK emitidos; `activationAllowed=false`.
- Hold-out no abierto en ningún ciclo (`holdoutOpenedFamilies=[]` en los tres);
  ninguna puerta se rebajó.
- Promoción y activación: **no realizadas**; AUTO/PAPER/LIVE deshabilitados.

## Estado del proyecto en tres niveles

- **Cierre funcional ADR-059.2:** 7 PASS · 0 PARTIAL · 0 FAIL (previo, no
  recalificado en esta campaña).
- **Campaña empírica de veracidad:** ejecutada y dictaminada; 0 perfiles
  promovidos y mejora empírica **NO DEMOSTRADA**.
- **Perfil operativo:** intacto; no se modifica a partir de estos resultados.

## Gobernanza

Este dictamen es de archivo documental y no altera el resultado técnico de
ADR-059.2 ni modifica parámetros o perfiles.

- `3cab643b` permanece en la rama local `feat/adr-059-2-demo-empirica`, sin
  push y sin integración en `main`.
- `main` sigue en `04796120`; no se han movido tags.
- Superficie congelada sin cambios; ledger vivo y base de datos sin escrituras
  de la campaña.
- `activationAllowed=false`; AUTO/PAPER/LIVE deshabilitados.
- Mejora empírica **NO DEMOSTRADA**; promoción no realizada; 0 ACK emitidos.

## Recomendación

No modificar parámetros ni el perfil de referencia a partir de estos
resultados. Antes de abrir otra campaña, ejecutar la revisión diagnóstica de las
ocho refutaciones para separar falta de mejora, insuficiencia estadística y
causas estructurales, y formular nuevas hipótesis solo tras ese diagnóstico y
bajo un protocolo sellado nuevo. No reutilizar el hold-out ni ajustar
retrospectivamente el protocolo v1.

- Revisión diagnóstica: [`../revision-diagnostica-campana-adr059-2-2026-12-28/README.md`](../revision-diagnostica-campana-adr059-2-2026-12-28/README.md)
- Expediente de campaña: [`../adr059-2-demo-empirica-2026-12-28/README.md`](../adr059-2-demo-empirica-2026-12-28/README.md)
- Dictamen de campaña: [`../adr059-2-demo-empirica-2026-12-28/dictamen-campana.md`](../adr059-2-demo-empirica-2026-12-28/dictamen-campana.md)
- Ficha ADR-059: [`../../../adr/059-autoaprendizaje-gobernado-ficha.md`](../../../adr/059-autoaprendizaje-gobernado-ficha.md)
- Verificador read-only: [`../../../../tools/adr059_2_reaudit.py`](../../../../tools/adr059_2_reaudit.py)
- Salida archivada del verificador: [`verificador-readonly.txt`](verificador-readonly.txt)
