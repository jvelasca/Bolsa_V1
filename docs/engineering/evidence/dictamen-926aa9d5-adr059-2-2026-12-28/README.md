# Dictamen de auditoría sobre `926aa9d5` — 2026-12-28

**Commit evaluado:** `926aa9d58a8de3cd0cf4cae537631c3af1ab3a43`  
**Rama:** `feat/adr-059-2-demo-empirica`  
**Push:** no realizado  
**`main`:** `04796120`  
**Veredicto:** **CONSISTENTE — según la evidencia comunicada** · **MEJORA EMPÍRICA NO DEMOSTRADA**

## Contenido

- [`dictamen-recibido.md`](dictamen-recibido.md): dictamen íntegro recibido.
- [`verificador-readonly.txt`](verificador-readonly.txt): salida del verificador
  independiente de solo lectura `tools/adr059_2_reaudit.py` tras ampliar sus
  comprobaciones documentales sobre este dictamen.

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

1. **Error de trazabilidad en thresholds: [50, 50].** Inconsistencia entre el
   registro de parámetros y el validador. Debe resolverse antes de considerar
   completo el contrato del espacio experimental.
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

Se conserva esta evidencia como diagnóstico v1 y se prepara una revisión
específica del error de trazabilidad, seguida de una validación independiente de
las 44 palancas: que cada una produzca el cambio declarado, que no existan
efectos colaterales no registrados y que los cinco criterios de evaluación sigan
siendo comparables con la línea base.

No se da por demostrado aprendizaje ni mejora empírica. Se mantiene
`activationAllowed=false`, `improvementDemonstrated=false`, el protocolo sellado
y todos los componentes operativos intactos. El asunto de trazabilidad no se
considera cerrado hasta resolver formalmente la discrepancia thresholds:
[50, 50].

La valoración del dictamen recibido es documental, basada en los resultados
comunicados; no inspeccionó directamente el árbol de trabajo ni reprodujo las
pruebas.

## Estado de gobernanza

| Elemento | Estado |
| --- | --- |
| Commit | `926aa9d5` |
| Rama | `feat/adr-059-2-demo-empirica` |
| Push | No realizado |
| `main` | `04796120` |
| Verificador | 7 PASS / 0 PARTIAL / 0 FAIL |
| Reproducibilidad | PASS: JSON idéntico en dos ejecuciones (`artifactHash` `f3b1a35f4ffa1ea97b6220af29d047fa4ceb7dbafbc3e837ce3fc14cdd115c06`) |
| Hold-out | No abierto |
| Perfil promovido | Ninguno; 0 perfiles promovidos |
| ACK emitidos | 0 ACK emitidos |
| Ledger y base de datos | Sin cambios |
| `improvementDemonstrated` | `false` |
| `activationAllowed` | `false` |

La ampliación de `check_5_panel_api` mantiene los siete checks existentes. El
diagnóstico v1 queda archivado en
[`adr059-2-compiler-sensitivity-2026-12-28`](../adr059-2-compiler-sensitivity-2026-12-28/compiler-sensitivity.json).

## Referencias

- [Diagnóstico de sensibilidad v1](../adr059-2-compiler-sensitivity-2026-12-28/compiler-sensitivity.json)
- [Dictamen documental sobre `65a43c5f`](../dictamen-65a43c5f-adr059-2-2026-12-28/README.md)
- [Dictamen del diagnóstico sobre `cf23b393`](../dictamen-cf23b393-adr059-2-2026-12-28/README.md)
- [Expediente de la campaña empírica](../adr059-2-demo-empirica-2026-12-28/README.md)
- [Revisión diagnóstica de las ocho refutaciones](../revision-diagnostica-campana-adr059-2-2026-12-28/README.md)
- [Ficha ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md)
- [Verificador read-only](../../../../tools/adr059_2_reaudit.py)
- Salida archivada del verificador: [`verificador-readonly.txt`](verificador-readonly.txt)
