# Acta de cierre documental del estudio DÍA-D ACS — PR #133 (2026-12-21)

> **Veredicto final:** estudio virtual cerrado con validación económica **`REFUTED`** para ACS en este experimento; **no aprobada para operar**. PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) permanece **OPEN y sin fusionar** como evidencia histórica; `main` intacta en `04796120dc9148faea3963c9b0f295ce0d3a6d8b`. Sin cambios de código, artefactos crudos, política activa, workers ni gobernanza en este acto.

## 1. Objeto y alcance

Dejar constancia formal del cierre del estudio DÍA-D largo por valor **ACS** (`cmvqgdwd80007xn4gqshq1me7`, BME) tras la pasada económica corregida con contexto PIT preservado en el rebind semanal del embudo Modo B. El cierre es **documental y de estudio**: no modifica el dictamen emitido por el servidor, no reabre artefactos previos y no autoriza operar con dinero real ni activar workers.

Evidencias de referencia en esta misma carpeta:

- [anexo-economico-estudio-dia-d-acs-2026-12-20.md](anexo-economico-estudio-dia-d-acs-2026-12-20.md) — §10 (pasada corregida) y §10.4.1 (conciliación independiente de fills, ciclos y costes); conserva las pasadas previas con veredicto `INCONCLUSIVE`.
- [verificacion.md](verificacion.md) — registro de verificaciones del estudio, incluida la pasada PIT rebind y su trazabilidad remota.
- [real-study-run-ACS-2026-12-20-economics-pit-rebind.json](real-study-run-ACS-2026-12-20-economics-pit-rebind.json) — artefacto crudo de la pasada corregida.

## 2. Reserva de trazabilidad cerrada

Contraste del estado remoto de PR #133, la cadena de commits, la base y la CI:

| Control | Resultado comprobado |
| --- | --- |
| PR [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) | `OPEN`, `mergeable=MERGEABLE`, `mergeStateStatus=CLEAN`, `mergedAt=null` |
| HEAD verificado | `119bc405c4e2bd08e57b5c90d17633f9db692ca8` |
| Base `main` | `04796120dc9148faea3963c9b0f295ce0d3a6d8b` (sin cambios) |
| Commit de código `e7f4a8ab` | `e7f4a8abbf95bdc0af5c4bc8f72408a4726dc3c6`; `dia_d_sim_runs.py` y los dos ficheros de pruebas/regresión (3 ficheros, 258 inserciones) |
| Commit de evidencia `cda0c1ac` | `cda0c1ac1b6f919c8d70a90034fc183ff9bb16ce`; anexo §10, verificación y artefacto crudo (3 ficheros) |
| Commit final `119bc405` | `119bc405c4e2bd08e57b5c90d17633f9db692ca8`; registra la trazabilidad remota de la pasada |
| CI del HEAD final | 5/5 workflows en `success` |

Workflows remotos observados para `119bc405c4e2bd08e57b5c90d17633f9db692ca8` (evento `pull_request`):

| Workflow | Run | Estado |
| --- | --- | --- |
| Python CI | [50682764044](https://github.com/jvelasca/Bolsa_V1/actions/runs/50682764044) | success |
| Frontend CI | [50682763979](https://github.com/jvelasca/Bolsa_V1/actions/runs/50682763979) | success |
| Optimize lab | [50682763983](https://github.com/jvelasca/Bolsa_V1/actions/runs/50682763983) | success |
| Fase 2 scientific | [50682763982](https://github.com/jvelasca/Bolsa_V1/actions/runs/50682763982) | success |
| Gitleaks | [50682763941](https://github.com/jvelasca/Bolsa_V1/actions/runs/50682763941) | success |

La comparación de commits confirma que el código de `dia_d_sim_runs.py` y los dos ficheros de pruebas están incluidos en la cadena publicada. El código descargado desde el HEAD final contiene `_lab_pool_with_context` dentro de `_refresh_lab_pool` antes del rebind y sella `bindingContextApplied` y `bindingContextDigest`.

## 3. Evidencia económica y conciliación

- **Run:** `d70befca33c34fd9993edd731`; `status=completed`; `qualityGate.passed=true`; `study_run_is_certifiable(result) == True` (`CERTIFIED`).
- **Artefacto crudo:** `real-study-run-ACS-2026-12-20-economics-pit-rebind.json`, 4.013.171 bytes y SHA-256 `d6af362a3eb00662d80876a1f7bb7a7f32256a690ec18e026529e7c331177ebf` en checkout Windows (CRLF); blob LF en Git/GitHub de 3.885.203 bytes con SHA-256 `f3f9ca4b813cb4ba98bb65d217c9b7d0ed93e2b7ad3c4d3c9b1fb77e883ce48f`. Evidencias previas intactas: `real-study-run-ACS-2026-12-20-economics.json` (`54709804…9a36`) y `real-study-run-ACS-2026-12-20-post-imports.json` (`580bc7a8…35af`).
- **Dictamen:** **`REFUTED`**, motivo `lags_buy_and_hold`.
- **Resultado:** `netReturnPct=0,392792` frente a `buyHoldReturnPct=299,067533`; exceso `-298,674742` puntos porcentuales; `maxDrawdownPct=0,084142`; `sharpeRatio=0,71106`.
- **Cadena:** 13 señales BUY emitidas → 10 días/decisiones de cartera → 4 compras aprobadas → 83 fills, todos `filled` (4 BUY y 79 SELL) → 79 cierres FIFO parciales.
- **Conciliación ciclos vs cierres parciales:** los 79 cierres FIFO son salidas parciales geométricas de 4 episodios completos de posición (3 netos positivos y 1 negativo); el `hitRate=0,936709` (74/79) no representa 79 operaciones independientes. El mínimo de 2 round trips se cumple igualmente con los 4 ciclos completos, por lo que `REFUTED` es robusto.
- **Cola D+1:** el artefacto conserva 4 eventos `queued_open_d1` correspondientes a las 4 compras aprobadas para ejecutarse en D+1. Los 83 fills finales constan como `filled`; esos 4 eventos no son órdenes pendientes sin resolver.
- **Lectura económica:** la brecha frente a comprar y mantener ACS no se explica por comisiones o deslizamiento (fricción total 64,5385), sino por la muy baja exposición media (`avgExposure=0,001233`; 681 días con posición abierta de 1279) y las salidas parciales rápidas. No está justificado atribuir toda la diferencia a costes.

## 4. Evidencia PIT

- `bindingContextDigest=511d6a671f5a29cebb1acfc380e25015df60b78fe01a950a053cf03fbe650e04`.
- `studyFunnelHistory` contiene 530 entradas; 265 son entradas de detalle con `bindingContextApplied=true` y ese mismo digest (desde `asOf=2021-12-20` hasta `asOf=2026-12-14`). Las otras 265 son resúmenes sin esa marca. La cifra de 265 refrescos con contexto aplicado queda respaldada.
- En el resultado: `sector_unknown=0`, `liquidity_unknown=0`, `portfolio_auto_policy_disabled=0`; vetos legítimos restantes `regime_invalid` (3) e `instrument_already_open` (3).

## 5. Límites de la verificación

- Se ha verificado la publicación remota (PR, commits, base, contenido descargado del HEAD final, CI 5/5) y el parseo del artefacto JSON remoto.
- No se han reejecutado localmente las 104 pruebas declaradas ni reproducido el entorno local en esta verificación independiente. El CI remoto es la evidencia de ejecución de pruebas de esta pasada.

## 6. Trazabilidad remota del cierre documental

- **Acta publicada en la rama:** commit documental `72e05de42738c77b926a01ea6c3785170a93fc44` (`docs(dia-d): cierra estudio ACS con dictamen REFUTED`) en `feat/dia-d-por-valor-simulador`, con el acta y la sección de cierre de [verificacion.md](verificacion.md). Diff exclusivamente documental (2 ficheros, 77 inserciones); artefactos crudos sin cambios y con sus hashes originales.
- **CI del commit documental `72e05de4` (5/5 workflows en `success`, evento `pull_request`):** Python CI ([50759952164](https://github.com/jvelasca/Bolsa_V1/actions/runs/50759952164)), Frontend CI ([50759952194](https://github.com/jvelasca/Bolsa_V1/actions/runs/50759952194)), Optimize lab ([50759952115](https://github.com/jvelasca/Bolsa_V1/actions/runs/50759952115)), Fase 2 scientific ([50759952181](https://github.com/jvelasca/Bolsa_V1/actions/runs/50759952181)) y Gitleaks ([50759952160](https://github.com/jvelasca/Bolsa_V1/actions/runs/50759952160)).
- **Comentario de cierre en GitHub:** [issuecomment-7906293257](https://github.com/jvelasca/Bolsa_V1/pull/133#issuecomment-7906293257), que enlaza esta acta y declara que el PR permanece `OPEN` y sin fusionar por decisión explícita.

## 7. Salvaguardas y decisión final

- Política activa de la cuenta: `enabled=false`, `version=1`, `updatedAt=null`; sin mutación.
- `activationAllowed=false`; workers AUTO/PAPER/SIM real apagados; sin workers nuevos; solo dinero virtual; sin dinero real.
- Sin cambios de código, migraciones, versión ni Gate 0; artefactos crudos y evidencias previas con sus hashes originales.
- PR #133 permanece **OPEN**, sin fusionar, como evidencia histórica; `main` permanece en `04796120dc9148faea3963c9b0f295ce0d3a6d8b`.
- La validación económica de ACS queda **refutada para este experimento, no aprobada para operar**. No hay motivo técnico en esta evidencia para activar workers ni para fusionar automáticamente el PR.
