# Revisión v2 del diagnóstico de sensibilidad del compilador ADR-059.2 — 2026-12-28

**Artefacto:** [`compiler-sensitivity.json`](compiler-sensitivity.json)  
**Versión:** `compiler_sensitivity_v2` · **Registro:** `experiment_parameter_registry_v2`  
**`sourceCommit` registrado en el artefacto:** `56c43af2304e2490532a61f1797bc754a590aefa`  
**`artifactHash`:** `5bcab290e4ba49219491edc0991e6b3252e9cdf8cf4ad984a4cbd813de1ed9a8`

## Propósito

Revisión acotada de trazabilidad posterior al dictamen de auditoría archivado en
[`dictamen-926aa9d5-adr059-2-2026-12-28`](../dictamen-926aa9d5-adr059-2-2026-12-28/README.md).
El diagnóstico v1 permanece inmutable en
[`adr059-2-compiler-sensitivity-2026-12-28`](../adr059-2-compiler-sensitivity-2026-12-28/compiler-sensitivity.json)
con `artifactHash` `f3b1a35f4ffa1ea97b6220af29d047fa4ceb7dbafbc3e837ce3fc14cdd115c06`.

No se abre hold-out, no se modifica el protocolo sellado, no se promueve ningún
perfil, no se emite ACK, no se escribe en ledger ni en base de datos y no se
busca una mejora empírica. `activationAllowed=false` e
`improvementDemonstrated=false` permanecen intactos.

## Resolución del error de trazabilidad

En v1 el registro declaraba `thresholds: [50, 50]` dentro de
`PARAMETER_REGISTRY["parameters"]["thresholds"]["values"]`, pero el validador
`normalize_experiment_config` lo rechazaba porque `bearishMaxPct` debe ser menor
que `bullishMinPct`. El diagnóstico lo exponía correctamente como
`traceability_error` (`invalid:d0b9197b...`, 963 ventanas en cada uno de los tres
ciclos, 2889 errores agregados).

La resolución aplicada:

- Se elimina `(50.0, 50.0)` de `_ALLOWED_THRESHOLDS` en
  `packages/py/analytics/src/bolsa_analytics/analysis/experimental_v1.py`. El
  registro declara `thresholds.values` derivado de esa misma tupla, con lo que
  desaparece la deriva entre registro y validador.
- El validador estricto (`bearishMaxPct < bullishMinPct`) queda como fuente de
  verdad: `[50.0, 50.0]` no está predeclarado y se rechaza con
  `thresholds no predeclarado`.
- Se sube `PARAMETER_REGISTRY_VERSION` a `experiment_parameter_registry_v2`.
- Se añaden pruebas de regresión que normalizan todos los valores declarados en
  el registro y comprueban que `[50.0, 50.0]` está ausente y es rechazado.
- No se modifica la lógica de compilación de fichas, la línea base v2 congelada,
  las puertas de decisión ni el conjunto de las 44 palancas efectivas.

## Comparación v1 → v2

| Campo | v1 | v2 |
| --- | --- | --- |
| `sensitivityVersion` | `compiler_sensitivity_v1` | `compiler_sensitivity_v2` |
| `parameterRegistryVersion` | `experiment_parameter_registry_v1` | `experiment_parameter_registry_v2` |
| Espacio de parámetros | 66 valores | 65 valores |
| Combinaciones predeclaradas | 13 | 13 |
| Configuraciones únicas | 53 | 52 |
| Configuraciones declaradas inválidas | 1 (`thresholds: [50, 50]`) | 0 |
| `thresholds` (entradas en los tres ciclos) | 15 · `traceabilityErrors=2889` · `traceability_error` | 12 · `traceabilityErrors=0` · `effective_decision` |
| Configuraciones `effective_lever` | 44 | 44, mismos `configHash` |
| Configuraciones comunes (configuración × ciclo) | 156 | 156, sin diferencias de clasificación ni de recuentos |
| `artifactHash` | `f3b1a35f4ffa1ea97b6220af29d047fa4ceb7dbafbc3e837ce3fc14cdd115c06` | `5bcab290e4ba49219491edc0991e6b3252e9cdf8cf4ad984a4cbd813de1ed9a8` |

Las clasificaciones de los controles negativos y de las palancas se conservan:
la configuración base sigue siendo `identical`; `analysis_pack_v3` continúa como
`identity_only`/`inert` en las series evaluadas; los cambios `vote_only` (RSI 7,
RSI 21 y `pack_v3_rsi_7`) no se tratan como palancas demostradas; las 44
configuraciones `effective_lever` son candidatas para investigación, no mejoras
confirmadas.

## Reproducibilidad

Dos ejecuciones independientes del barrido con el mismo código y los mismos
corpus producen JSON byte a byte idéntico y el mismo `artifactHash`
`5bcab290e4ba49219491edc0991e6b3252e9cdf8cf4ad984a4cbd813de1ed9a8`.

Comando de regeneración:

```powershell
.\.venv\Scripts\python.exe -m tools.adr059_2_demo_empirical.compiler_sensitivity --workers 8
```

## Verificación independiente

La salida archivada del verificador de solo lectura `tools/adr059_2_reaudit.py`
está en [`verificador-readonly.txt`](verificador-readonly.txt): **7 PASS ·
0 PARTIAL · 0 FAIL**, conservando exactamente los siete checks.

El verificador mantiene la superficie congelada del motor de reproducción y
solo admite como cambios autorizados de esta revisión los cuatro archivos de
diagnóstico y registro afectados (`compiler_sensitivity_v1.py`,
`experimental_v1.py` y sus dos tests). Para reproducir el corpus histórico
sellado enlaza temporalmente la versión de registro declarada por el artefacto
(`experiment_parameter_registry_v1`) y restaura el runtime
(`experiment_parameter_registry_v2`); el artefacto histórico no se modifica.

## Aislamiento y gobernanza

| Indicador | Valor |
| --- | --- |
| `readOnly` | `true` |
| `usedHoldout` | `false` |
| `holdoutBarsParsed` | `false` |
| `holdoutBarsLoaded` | `0` |
| `networkUsed` | `false` |
| `writesLiveLedger` | `false` |
| `writesDatabase` | `false` |
| `mutatesCompiler` | `false` |
| `mutatesOperationalProfile` | `false` |
| `activationAllowed` | `false` |
| `improvementDemonstrated` | `false` |
| `profilesPromoted` | `0` |
| `ackEmitted` | `0` |
| Protocolo sellado | `cc15e72ea2d4d46d4072ca62f8f2c2ad7bd3e6a661c49a2d098e16334cb799b5` |

Los cinco criterios de diagnóstico (`config_to_card_traceability`,
`observable_differences`, `negative_controls`, `baseline_comparison` y
`operational_isolation`) siguen siendo comparables con la línea base.

## Siguiente paso

La validación independiente de las 44 palancas —que cada una produzca el cambio
declarado, que no existan efectos colaterales no registrados y que los cinco
criterios sigan siendo comparables— es una fase posterior y no forma parte de
esta revisión. No se abre una campaña confirmatoria ni se modifica el compilador
para optimizar parámetros.

## Referencias

- [Diagnóstico v1 inmutable](../adr059-2-compiler-sensitivity-2026-12-28/compiler-sensitivity.json)
- [Dictamen de auditoría sobre `926aa9d5`](../dictamen-926aa9d5-adr059-2-2026-12-28/README.md)
- [Dictamen documental sobre `65a43c5f`](../dictamen-65a43c5f-adr059-2-2026-12-28/README.md)
- [Expediente de la campaña empírica](../adr059-2-demo-empirica-2026-12-28/README.md)
- [Ficha ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md)
- [Verificador read-only](../../../../tools/adr059_2_reaudit.py)
