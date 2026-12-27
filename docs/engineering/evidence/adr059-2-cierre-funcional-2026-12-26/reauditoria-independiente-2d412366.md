# ADR-059.2 — Reauditoría independiente de solo lectura sellada por SHA

- **Fecha de reauditoría:** 2026-12-27
- **SHA de la implementación auditada (`S`):** `2d412366982a63e72fe852fa9ac5cb49bf243474`
- **Commit del árbol de código y evidencia inicial:** `16bf8ddd` (analytics/aplicación/API/web), `63fe6f7f` (infraestructura y migración `087`), `e07cc450` (documentación y evidencia), `2d412366` (sello `S`: atributos de bytes y evidencia).
- **Commit que refresca el artefacto del ciclo ejecutado en `S`:** `58ace886`
- **Artefacto auditado:** `ciclo-investigacion-adr059-2.json`, `artifactHash` `fda384d7e68651c28419e82e531bbd915a94f24968fef65d24fc21f9854d0fcd`
- **`codeTreeHash`:** `10aa7eb3e7c90e7c0e23615c839f95a9fabdb26e579d283b71afeca62f2792c3`
- **Verificador independiente:** `tools/adr059_2_reaudit.py` (solo lectura; sin red ni base de datos)
- **Resultado global:** **5 PASS, 2 PARTIAL, 0 FAIL**

> Alcance: esta reauditoría recalcula lo verificable desde los CSV congelados y el código del árbol sellado, sin reutilizar los helpers de `experiment_v1.py` para los conteos y sin modificar el código bajo auditoría. Las limitaciones se declaran por punto.

## Resumen por punto

| # | Punto del dictamen | Dictamen | Nota |
| --- | --- | --- | --- |
| 1 | Corpus congelado, fechado y con hashes verificables; sello de hold-out | **PASS** | 3 activos × 300 sesiones, SHA-256 de CSV == manifiesto y blob de git; `barsHash`, `calendarHash`, sello y `corpusId` reproducidos. |
| 2 | 483 observaciones → 284 operables → 24 episodios no solapados | **PASS** | Recálculo propio desde CSV: 483 → 284 → 24 (281 solapados), `hitRate` 0.8627, `episodeHitRate` 1.0. |
| 3 | Hipótesis registradas antes de ejecutar y no modificadas | **PASS** | `hyp-b84810b8de0f8161` y `hyp-af070dbf932178ff`; hashes de pre-registro reproducen y protocolo íntegro. Con límite temporal declarado. |
| 4 | Puertas de desarrollo, rechazo y hold-out fail-closed | **PASS** | Casos negativos: manifiesto manipulado aborta, token inválido deniega hold-out, hipótesis/config alteradas se rechazan, estado forjado no es ACK-elegible. |
| 5 | Panel y API no permiten ACK, rollback ni promoción sin candidato elegible | **PARTIAL** | ACK y promoción fail-closed en panel, servicio y API (409). El rollback se permite si existe versión anterior promovida, sin exigir candidato elegible; es restauración, no promoción. |
| 6 | `fundamental_pit_v1` separado y no consumido por el análisis | **PASS** | Bloque separado, después de la ficha técnica, sin entrar en `build_experimental_card`; guard vigente `fundamental_pit_consumption_guard_v2`. |
| 7 | Aislamiento del ledger vivo por permisos y transacciones | **PARTIAL** | PASS estructural y de ejecución: migración sin FK, ciclo sin importar BD y repositorio de investigación sin tablas vivas. No hay evidencia de rol/permisos de BD ni prueba transaccional sobre PostgreSQL real. |

## Hallazgos de sellado y correcciones

1. **El `codeCommit` original del dictamen (`542501fb`) no contenía la implementación.** La implementación ADR-059.2 estaba sin commitear en el árbol de trabajo; el `codeTreeHash` previo se calculó sobre un árbol sucio. Tras el sellado, el artefacto re-ejecutado en árbol limpio sobre `S` declara `codeCommit=2d412366982a63e72fe852fa9ac5cb49bf243474`.
2. **Defecto de normalización de fin de línea en la evidencia inicial.** La regla global `.gitattributes` (`* text=auto eol=lf`) almacenaba los CSV congelados con LF aunque el manifiesto se calculó sobre los bytes originales con CRLF; un clon limpio habría fallado la verificación SHA-256. Se corrigió en `S` añadiendo `-text` para `replay_bars/**` y `replay_bars_manifest.json` y re-versionando los blobs con sus bytes exactos. El verificador comprueba `blob de HEAD == fichero de trabajo` y que el atributo `text` está desactivado.
3. **Los hashes que dependen de `codeCommit` cambian al sellar; los datos no.** Entre la ejecución previa y la ejecución limpia sobre `S`:
   - Permanecen idénticos: `barsHash` `3d7754aa6c3d4566e0be7dc3c88fa6952635e64756fad2d073cfb871495d9f5d`, `calendarHash` `b709ad2571a1dcaa707119123563abe1cc6cc2f488dec1b6a45eeb36374ca76d`, sello de hold-out `a6ef14007767c69ab8342321240759db35b74dd209cf090f1c8367e2ace47eaf`.
   - Cambian de forma determinista por incluir `codeCommit`: `artifactHash` `fda384d7...`, `corpusId` `replay:df500b831dcdc773`, corpus `artifactHash` `455f3ec8...`, diagnóstico `artifactHash` `c0878c36...`, experimentos `1c570272...` y `1baf4928...`. La tabla `README.md` se actualizó a esta ejecución.
4. **Resultado funcional del ciclo en `S`:** 2 experimentos `REFUTADA` (`rejected_by_development_gate`), 0 `CONFIRMADA`, 0 `INCONCLUSA`, hold-out sin abrir (`openedFamilies=[]`), `CIERRE_FUNCIONAL_SIN_MEJORA_EMPIRICA_DEMOSTRADA`, 0 perfiles promovidos.
5. **Discrepancias documentales menores:** el fixture del test web usa la cadena `fundamental_pit_consumption_guard_v1` como entrada de presentación, pero no la afirma como contrato; el contrato vigente y el test de aplicación exigen `fundamental_pit_consumption_guard_v2`. El texto del dictamen sobre rollback debe precisarse (ver punto 5).

## Punto 1 — Corpus congelado, fechas y hashes

- `AAPL` `dfd70c9333484809da04ef09616e9ea9988d653b597171e9c0e14d40942ffd59`, `MSFT` `0d52ee5619274eaf8c7c0d0c9334a78796c5a1b9d43a214b4731cbf0e20d6dee`, `SPY` `b85f6a9807b8baa131f12ba4591243e6f00caceb4b2257702a6c8d4e27ab0589`: cada uno con 300 barras, rango `2025-10-16` → `2026-12-24`, fechas únicas y crecientes, OHLC coherente y volumen no negativo.
- Recalculados de forma independiente desde los CSV: `barsHash`, `calendarHash`, `corpusId`, `artifactHash` del corpus y `sealHash` del hold-out; todos coinciden con el artefacto.
- Separación temporal: el desarrollo termina en `2026-09-01` y el hold-out empieza en `2026-10-01`, con 20 sesiones de embargo entre ambos.
- Reproducibilidad en git: blobs de `HEAD` idénticos byte a byte a los ficheros de trabajo; `git check-attr text` desactivado (`-text`) en barras y manifiesto.
- **Límite:** la procedencia Yahoo Finance no es verificable más allá del manifiesto fechado y de las barras congeladas; la reauditoría no consultó la red.

## Punto 2 — Transformación 483 → 284 → 24

Recálculo propio desde los CSV, usando el motor congelado para compilar fichas y resolver desenlaces, y un algoritmo propio de episodios no solapados (ventana de 20 velas por `publishIndex`):

- Observaciones brutas (`n`): **483**.
- Fichas cerradas operables: **284** (`target_hit=245`, `threshold_held=1`, `invalidated=38`).
- Tasa de acierto: **0.8627**.
- Operables solapados: **281**; episodios no solapados: **24**; tasa de acierto por episodio: **1.0**.
- Todos los valores coinciden exactamente con el diagnóstico compacto del artefacto.

## Punto 3 — Pre-registro de hipótesis

- Hipótesis familia `thresholds`: `hyp-b84810b8de0f8161` con umbrales `[65.0, 35.0]` y `hyp-af070dbf932178ff` con `[55.0, 45.0]`.
- `preregistrationHash` y `proposedChangeHash` se reproducen desde el contenido de cada hipótesis; `hypothesisId` deriva del hash.
- Integridad del protocolo: `corpusId`, `corpusArtifactHash`, fechas y sello de hold-out coinciden; `preregisteredBeforeEvaluation=true`, `usedHoldoutForDesign=false`, `declaredCandidates=2`, `adjustedAlpha=0.025`.
- Orden estructural en `run_research_cycle.py`: `generate_hypotheses` se ejecuta antes del bucle que llama a `evaluate_development`, y `evaluate_holdout` solo existe bajo la puerta `ready_for_holdout`. El commit de código es anterior al `generatedAt` del artefacto.
- **Límite declarado:** no existe un sello externo independiente previo a la ejecución; el orden temporal real se acredita por la estructura del script, los hashes de pre-registro y los timestamps del commit y del artefacto.

## Punto 4 — Puertas fail-closed

Pruebas negativas ejecutadas por el verificador:

- Un byte manipulado en `AAPL.csv` hace que `_load_frozen_replay_bars` aborte por hash distinto del manifiesto.
- `evaluate_holdout` con token vacío y con token de 64 ceros se deniega con `ValueError` (token de sello inválido).
- `evaluate_development` rechaza una hipótesis con `preregistrationHash` alterado y una con `proposedChange` alterado.
- Un desarrollo rechazado produce `REFUTADA`, `ackEligible=false`, `requiresHumanAck=true`, `integratesAutomatically=false`, `activationAllowed=false`; `validate_experiment_for_ack` lo rechaza.
- Un experimento forjado a `validated_awaiting_ack` con gates en verde y hash recalculado sigue siendo rechazado por falta de evaluación única de hold-out y por conservar estado/reasons inconsistentes.
- `run_research_cycle.py` invoca `evaluate_holdout` una sola vez y dentro de la puerta `ready_for_holdout`; además limita a una apertura por familia.
- **Observación:** las banderas `gates` se derivan por coincidencia de subcadenas en `reasons` (por ejemplo `"activo"`), lo que es frágil ante cambios de redacción. La decisión fail-closed principal usa `passed = not reasons` y la validación de ACK exige `reasons` vacío, por lo que no se detectó una fuga. Se recomienda sustituirlo por motivos estructurados.

## Punto 5 — Panel, API y promoción

- **Panel web:** el botón de ACK solo se renderiza cuando `ackEligible === true` y `status === "validated_awaiting_ack"`. No existe botón de promoción directa. El rollback solo se renderiza si la versión activa tiene `parentVersionId`.
- **Servidor:** `TechnicalAnalysisService.acknowledge` exige `validate_experiment_for_ack` sobre el artefacto persistido; la ruta `POST /technical-analysis/learning/experiments/{id}/ack` traduce `ValueError` a HTTP 409. Los dos experimentos del artefacto no son ACK-elegibles (`ackEligible=false`).
- **Promoción:** 0 perfiles promovidos, 0 ACK pendientes, `integratesAutomatically=false`, `activationAllowed=false`.
- **Salvedad que motiva PARTIAL:** el rollback no está condicionado a que exista un candidato elegible. El panel lo ofrece si hay versión anterior promovida y el backend solo permite activar una versión con número inferior a la actual; es restauración gobernada del perfil, no promoción de un candidato, pero la afirmación literal del dictamen («no permite rollback cuando no existe un candidato elegible») debe precisarse.
- **Pruebas ejecutadas en el árbol sellado:** `test_technical_analysis_profile_versions.py`, `test_instrument_technical_analysis_route.py` y el resto de la batería ADR-059.2 (43 passed); `technical-analysis-card.test.tsx` (7 passed); `pnpm --filter @bolsa/web run typecheck` sin errores.

## Punto 6 — `fundamental_pit_v1` separado

- El bloque se compone después de construir la ficha técnica y solo se añade como clave propia `fundamentalPit` en la respuesta; no se pasa a `build_experimental_card` ni a `build_technical_analysis_card`.
- El bloque declara `separateFromTechnicalEngine=true`, `independentOfNewsChannel=true` y guard explícito; el contrato vigente es `fundamental_pit_consumption_guard_v2`.
- La prueba de aplicación `test_fundamental_pit_block_is_separate_and_technical_payload_unchanged` (en `test_technical_analysis_promotion_and_fundamental.py`) verifica que el payload técnico no cambia y que el bloque no entra en noticias ni en `publication`.
- El fixture del test web que muestra `...guard_v1` es solo un dato de representación de UI; no se afirma como contrato. El dictamen no presenta el bloque como información fundamental consumida por el análisis.

## Punto 7 — Aislamiento del ledger vivo

- **Estructura:** la migración `087_analysis_learning_experiments.py` no contiene `ForeignKey`; los cinco modelos de investigación (`analysis_replay_corpora`, `analysis_learning_hypotheses`, `analysis_learning_experiments`, `analysis_learning_segment_results`, `analysis_holdout_accesses`) no declaran `ForeignKey` hacia tablas vivas.
- **Ejecución:** `run_research_cycle.py` no importa SQLAlchemy, PostgreSQL ni infraestructura; el ciclo sobre replay no abre base de datos. `learning_research_repository.py` no referencia `analysis_outcome_feed`, `ledger_entries` ni `analysis_improvement_proposals`. El artefacto declara `writesLiveLedger=false`, `writesDatabase=false` y `foreignKeysToLiveTables=false`, coherentes con la inspección estática.
- **Salvedad que motiva PARTIAL:** el aislamiento no está garantizado por permisos ni por transacciones de base de datos. No hay `GRANT`/`REVOKE` ni un rol de BD restringido que impida escrituras sobre el ledger vivo; la persistencia de investigación usaría la sesión/usuario configurado, y el ledger real no se inspeccionó porque PostgreSQL no estaba disponible. Se requiere una prueba con rol sin permisos de escritura sobre las tablas vivas o una verificación transaccional equivalente.

## Dictamen de gobernanza resultante

- **Cierre funcional del mecanismo:** PASS estructural y reproducible sobre `S`, con dos salvedades no bloqueantes de evidencia (punto 5 rollback documentado y punto 7 permisos de BD), sujeto a verificación independiente.
- **Mejora empírica:** **NO DEMOSTRADA.** El ciclo ejecutado en `S` rechazó los dos candidatos en la puerta de desarrollo y no abrió el hold-out.
- **Promoción:** **NO REALIZADA.** 0 perfiles promovidos; `ackEligible=false` en todos los experimentos.
- **`activationAllowed=false`**; AUTO/PAPER/LIVE sin autorización de activación.
- **Ledger vivo:** sin escrituras observadas en el ciclo ejecutado; no se acreditó garantía por permisos de BD (punto 7 PARTIAL).
- No se eleva el estado a «autoaprendizaje validado» ni a «mejora progresiva conseguida». La denominación correcta sigue siendo mecanismo de investigación y validación funcional, con primer ciclo real ejecutado y sin hipótesis confirmadas.

## Trabajo recomendado como siguiente paso

1. Cerrar el punto 7 con un rol de BD de solo lectura/escritura restringida a tablas de investigación o una prueba transaccional que demuestre cero escrituras en el ledger vivo.
2. Precisar en la documentación que el rollback restaura versiones anteriores y no está condicionado a la elegibilidad de un candidato, o añadir esa condición si el contrato la exige.
3. Sustituir la derivación de `gates` por coincidencia de subcadenas por motivos estructurados.
4. Para el siguiente ciclo, fijar el pre-registro de hipótesis en un commit fechado anterior a la ejecución, de modo que el orden temporal sea verificable externamente.
5. No declarar mejora empírica hasta que alguna hipótesis confirmada en hold-out mejore la veracidad sin degradar cobertura ni comportamiento fuera de muestra.

## Reproducción

```powershell
# Verificador independiente de solo lectura (5 PASS, 2 PARTIAL, 0 FAIL)
.\.venv\Scripts\python.exe tools\adr059_2_reaudit.py

# Batería ADR-059.2 (43 passed)
.\.venv\Scripts\python.exe -m pytest `
  packages\py\analytics\tests\test_analysis_experiment_v1.py `
  packages\py\analytics\tests\test_analysis_experimental_v1.py `
  packages\py\analytics\tests\test_analysis_measurement_frozen_v1.py `
  packages\py\application\tests\test_learning_research_service.py `
  packages\py\application\tests\test_technical_analysis_profile_versions.py `
  packages\py\application\tests\test_technical_analysis_continuous_ingestion.py `
  packages\py\application\tests\test_technical_analysis_promotion_and_fundamental.py `
  apps\api-python\tests\test_instrument_technical_analysis_route.py -q

# Web (7 passed) y typecheck
pnpm --filter @bolsa/web exec vitest run src/features/trading/technical-analysis-card.test.tsx
pnpm --filter @bolsa/web run typecheck
```
