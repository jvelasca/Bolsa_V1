# Validación independiente de las 44 palancas efectivas ADR-059.2 — 2026-12-28

**Versión:** `lever_validation_v1`  
**Artefacto:** [`lever-validation.json`](lever-validation.json)  
**Artifact hash:** `d44e4eb39352be4836d732fca31fe6621c9bc48bc44ed36c7b75797af9c6aa79`  
**Referencia congelada:** [`compiler-sensitivity.json`](../adr059-2-compiler-sensitivity-v2-2026-12-28/compiler-sensitivity.json) v2 (`artifactHash` `5bcab290e4ba49219491edc0991e6b3252e9cdf8cf4ad984a4cbd813de1ed9a8`)

## Propósito y límites

Esta fase verifica cada una de las 44 palancas efectivas contra su efecto
declarado derivado del eje del parámetro, con línea base en la misma ventana,
trazabilidad de configuración y control de efectos colaterales. No demuestra mejora
empírica de veracidad, expectancy ni robustez; no selecciona candidatas
para un nuevo prerregistro; no abre el hold-out; no modifica el compilador
operativo, los perfiles, el ledger ni la base de datos. Se mantienen
`improvementDemonstrated=false` y `activationAllowed=false`.

## Contrato de efecto declarado

El contrato versionado `lever_validation_v1` se deriva del eje del parámetro en
`packages/py/analytics/src/bolsa_analytics/analysis/lever_validation_v1.py`:

| Eje | Efecto objetivo declarado | Invariantes relevantes |
| --- | --- | --- |
| `thresholds` | Cambiar `direction` / `status` y, solo si cambia la decisión, los campos derivados (`invalidation`, `target1`, `target2`, `rewardRiskR`, `closeTarget`, `gaps`, `statusLabel`) | `mediasMovilesPct`, `indicadoresTecnicosPct`, `maVotes`, `indicatorVotes`, identidad esperada |
| `familyWeights.<grupo>` | Cambiar únicamente el porcentaje ponderado de su familia (`mediasMovilesPct` para grupos de medias; `indicadoresTecnicosPct` para grupos de indicadores) y, si cambia la decisión, los campos derivados | `maVotes`, `indicatorVotes`, el porcentaje de la otra familia, `thresholds`, identidad esperada (`analysis_experiment_engine_v1`, `analysis_pack_v2+experiment_v1`) |
| `indicatorPeriods.<indicador>` | Cambiar solo la entrada de voto de ese indicador (`indicatorVotes`: clave/etiqueta/valor/voto), `indicadoresTecnicosPct` y, si cambia la decisión, los campos derivados | `maVotes`, `mediasMovilesPct`, el resto de votos de indicador, `thresholds`, identidad esperada |
| `packVersion` | Cambiar la familia de indicadores (votos y porcentaje) y, si cambia la decisión, los campos derivados | `maVotes`, `mediasMovilesPct`, `thresholds`, identidad esperada |

Cada ventana recibe un veredicto: `efecto_objetivo`, `sin_efecto`,
`efecto_colateral` o `traceability_error`. El veredicto agregado por palanca es
`validada`, `efecto_no_observado`, `efecto_colateral` o `traceability_error`.
Cualquier campo fuera de los permitidos para el eje, o cualquier derivado que
cambie sin cambio de decisión, se registra como efecto colateral.

## Resultados

- **44 palancas evaluadas** en los tres ciclos de desarrollo: 2 `thresholds`,
  38 `familyWeights` y 4 `indicatorPeriods`.
- **2.889 ventanas** de desarrollo por palanca (963 por ciclo × 3 ciclos) y
  **127.116 evaluaciones** palanca-ventana en total.
- **Veredicto:** 44 validadas · 0 `efecto_no_observado` · 0
  `efecto_colateral` · 0 `traceability_error`.
- **Efecto objetivo observado en 86.264 de 127.116 evaluaciones** (67,86 %):
  - `thresholds`: fracción 0,332641 por palanca.
  - `familyWeights`: fracciones entre 0,474213 y 0,791970 por palanca.
  - `indicatorPeriods`: fracción 1,0 en las cuatro palancas.
- **Cero campos colaterales** fuera del contrato en las 127.116 evaluaciones.
- **Trazabilidad:** 0 errores; todos los `configHash` recalculados coinciden con
  los 44 `configHash` efectivos del artefacto v2 congelado.

### Reproducción v2 y controles negativos

- **Línea base contra sí misma:** `identical` en 963 de 963 ventanas de cada
  ciclo (2.889/2.889 en total), 0 errores de trazabilidad, 0 fichas cambiadas y
  equivalencia bit a bit comprobada en ventanas frontera de cada activo.
- **Reproducción v2:** las 52 configuraciones × 3 ciclos reproducen exactamente
  los recuentos de clasificación y métricas del artefacto v2 congelado; los 44
  `configHash` permanecen idénticos.
- **8 controles negativos no efectivos** conservan su clasificación v2 y su
  condición de no palanca: `familyWeights.ma_20` (`indicator_only`, sin superar la
  puerta de decisión), `indicatorPeriods.rsi` (`vote_only`), `packVersion`
  (`inert`), `predeclaredCombination.pack_v3_rsi_7` (`vote_only`), `thresholds`
  redundante (`inert`) y la línea base (`inert`/`identical`).
- **Puerta v2:** 43 palancas son `effective_lever` en los tres ciclos y 44 en al
  menos uno. `indicatorPeriods.williamsR=21` (`configHash`
  `641e32777f71ef954414bdf4616db1138293f576ab85b7162e608efed2fb3d73`) es
  `effective_lever` en ciclos 1 y 2 y `indicator_only` en el ciclo 3 (fracción de
  cambio de decisión 0,007269 < 0,01), pero su voto objetivo cambia en las 2.889
  ventanas y su veredicto de validación es `validada`.
- **Cinco criterios `DIAGNOSTIC_CRITERIA`** conservan comparabilidad con la línea
  base: trazabilidad configuración→ficha, diferencias observables, controles
  negativos, comparación con línea base y aislamiento operativo.

## Reproducción

```powershell
.\.venv\Scripts\python.exe -m tools.adr059_2_demo_empirical.lever_validation --workers 8
```

Dos ejecuciones consecutivas producen un JSON byte a byte idéntico y el mismo
`artifactHash`. El barrido solo usa las barras de desarrollo cargadas por
`load_cycle_development` (sin hold-out) y es determinista con cualquier número
de workers.

## Verificación independiente

La reauditoría de solo lectura `tools/adr059_2_reaudit.py` mantiene exactamente
los siete checks y archiva su salida en [`verificador-readonly.txt`](verificador-readonly.txt):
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
| Protocolo sellado | Intacto; `protocolSha256` verificado |
| Perfil operativo | Sin cambios; 0 perfiles promovidos |

## Límites y siguiente paso

El resultado acredita que las 44 palancas producen el efecto causal declarado y
aislado sobre el compilador experimental en las ventanas de desarrollo, no que
ese efecto mejore la veracidad, la expectancy o la robustez. La selección de
candidatas para un nuevo prerregistro y cualquier demostración empírica quedan
fuera de esta fase; el hold-out permanece cerrado y el compilador operativo, los
perfiles y el ledger no se modifican.

## Referencias

- [Artefacto de validación de palancas](lever-validation.json)
- [Verificador read-only](verificador-readonly.txt)
- [Artefacto v2 del diagnóstico de sensibilidad](../adr059-2-compiler-sensitivity-v2-2026-12-28/compiler-sensitivity.json)
- [Dictamen de auditoría sobre `4f253647`](../dictamen-4f253647-adr059-2-2026-12-28/README.md)
- [Ficha ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md)
- [Runner de validación](../../../../tools/adr059_2_demo_empirical/lever_validation.py)
- [Verificador independiente](../../../../tools/adr059_2_reaudit.py)
