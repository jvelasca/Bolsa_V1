# Certificado del estudio DÍA-D completo — 2026-12-20

**Veredicto: `NOT_CERTIFIED` — fail-closed por huecos PIT reales en la BD local**

- **Alcance:** estudio DÍA-D largo por valor **ACS** (`cmvqgdwd80007xn4gqshq1me7`), modalidad **walk-forward (B)**, ventana solicitada **2021-12-18 → 2026-12-18** (5 años), sobre PostgreSQL local `bolsa_v1`.
- **PR:** [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) `OPEN`, `MERGEABLE`, sin fusionar. Rama `feat/dia-d-por-valor-simulador`. `main` intacta en `04796120dc9148faea3963c9b0f295ce0d3a6d8b`.
- **Código certificado:** `c79dd5e5f1d14f0bb1e3f9c64fbacc862bbe38c2` (`fix(dia-d): ordenar vintages PIT por instante UTC y corte fin de día UTC`).
- **Documentación del certificado:** `ef3356d205ea1de3bfdd524a64978290e29c6a22` (`docs(dia-d): certificado del estudio ACS y cierre P2 de vintages PIT`), CI en verde.
- **Resultado real del run:** `status=failed`, `error=pit_sector_missing:ACS`, `result={}`, `feedbackApplied=false` (sin asientos en el diario). El estudio **no** se certifica; no se fabricaron ni retrofecharon datos PIT para forzarlo.

## 1. Cierre del P2 de vintages PIT

`filter_statement_rows` en `packages/py/market/src/bolsa_market/fundamentals_as_of.py`:

- Contrato temporal explícito: `as_of` es día **D** con **corte fin de jornada UTC** (`available_instant < 00:00 UTC` del día siguiente a D; incluidos offsets que caen dentro del día UTC).
- Ranking cronológico por instante UTC (`_availability_instant(available)`, `index`), nunca comparación lexicográfica de cadenas ISO con offsets distintos.
- Fail-closed: filas con `availableAt` ausente o no interpretable se excluyen.
- Desempate determinista ante instantes UTC idénticos: gana la última fila del pack.
- `build_fundamentals_as_of_from_pack` calcula `statementAvailableAt` como máximo por instante UTC, no por orden alfabético; docstrings del módulo y funciones alineados con esta semántica.

Tests de regresión nuevos en `packages/py/market/tests/test_fundamentals_as_of.py`:

- `test_filter_orders_vintages_by_utc_instant_not_text` (`09:00Z` frente a `10:00+02:00`; se elige el instante posterior real).
- `test_filter_cutoff_is_end_of_day_utc` (incluye `23:30Z` y `00:30+02:00` del día 15; excluye `00:00Z` del día 16 para D=2024-05-15; al día siguiente sí entra).
- `test_filter_deterministic_tie_break_same_instant` (mismo instante UTC con distinta representación; gana la última fila del pack de forma estable).

### Verificación local

| Comprobación | Comando | Resultado |
| --- | --- | --- |
| Tests focalizados | `uv run pytest packages/py/market/tests/test_fundamentals_as_of.py -q` | **18 passed** |
| Paquete market | `uv run pytest packages/py/market/tests -q` | **195 passed** |
| DÍA-D estudio / value run | `uv run pytest packages/py/application/tests/test_dia_d_study_fa.py test_dia_d_study_walk_fa.py test_dia_d_study_feedback.py test_dia_d_study_funnel.py test_dia_d_study_quality.py apps/api-python/tests/test_dia_d_sim_value_run.py -q` | **72 passed** |
| Ruff | `uv run ruff check packages/py/market/src/bolsa_market/fundamentals_as_of.py packages/py/market/tests/test_fundamentals_as_of.py --config pyproject.toml` | All checks passed |
| Mypy (market) | `uv run python -m mypy packages/py/market/src --follow-imports=silent` | Success: no issues found in 36 source files |

Nota local: el lanzador `uv run mypy` está bloqueado por la directiva de Control de Aplicaciones de Windows; se ejecutó el mismo mypy mediante `uv run python -m mypy`.

### CI remoto del SHA de código `c79dd5e5`

| Workflow | Evento | Run | Estado |
| --- | --- | --- | --- |
| Python CI | `pull_request` | [50623435934](https://github.com/jvelasca/Bolsa_V1/actions/runs/50623435934) | success |
| Python CI | `push` | [50623429584](https://github.com/jvelasca/Bolsa_V1/actions/runs/50623429584) | success |
| Frontend CI | `pull_request` | [50623435976](https://github.com/jvelasca/Bolsa_V1/actions/runs/50623435976) | success |
| Optimize lab | `pull_request` | [50623435964](https://github.com/jvelasca/Bolsa_V1/actions/runs/50623435964) | success |
| Fase 2 scientific | `pull_request` | [50623435968](https://github.com/jvelasca/Bolsa_V1/actions/runs/50623435968) | success |
| Gitleaks | `pull_request` | [50623436007](https://github.com/jvelasca/Bolsa_V1/actions/runs/50623436007) | success |

CI del commit documental `ef3356d2`:

| Workflow | Evento | Run | Estado |
| --- | --- | --- | --- |
| Python CI | `pull_request` | [50624045595](https://github.com/jvelasca/Bolsa_V1/actions/runs/50624045595) | success |
| Frontend CI | `pull_request` | [50624045557](https://github.com/jvelasca/Bolsa_V1/actions/runs/50624045557) | success |
| Optimize lab | `pull_request` | [50624045549](https://github.com/jvelasca/Bolsa_V1/actions/runs/50624045549) | success |
| Fase 2 scientific | `pull_request` | [50624045648](https://github.com/jvelasca/Bolsa_V1/actions/runs/50624045648) | success |
| Gitleaks | `pull_request` | [50624045603](https://github.com/jvelasca/Bolsa_V1/actions/runs/50624045603) | success |

## 2. Preflight PIT (solo lectura)

Comando: `uv run --no-sync python apps/api-python/scripts/dia_d_sim_pit_preflight.py --t0 2021-12-18 --value-symbol ACS --out docs/engineering/evidence/dia-d-estudio-2026-12-19/preflight-pit-acs-2026-12-20.json`

- Exit code **2**, `ok: false`.
- `ACS`: `barsAvailable=766`, `validSessions=765`, `liquidityNotional=18828773.1441207` EUR, `liquidityAsOf=2021-12-17`, `liquidityBasis=ohlcv_adv20_close_times_volume`.
- Hueco declarado: `sector_missing` (`sector`, `sectorAsOf`, `sectorSource`, etc. todos `null`).

## 3. Run real del estudio (PostgreSQL local `bolsa_v1`)

Encolado mediante `POST /api/dia-d-sim/runs` en la API local (`:8000`) con:

- `valueSymbol=ACS`, `valueInstrumentId=cmvqgdwd80007xn4gqshq1me7`, `mode=B`, `t0=2021-12-18`, `t1=2026-12-18`, `seed=0`, `initialCapital=100000`, `slippageBps=5`, `preset=sma_crossover`, `computeContrast=false`, `policy.enabled=false`, `accountId=default-account-seed`.

Resultado persistido (artefacto completo en `real-study-run-ACS-2026-12-20.json`):

- `id`: `a25523e9cfb4433dbcbbe4ec0`
- `status`: **`failed`**
- `error`: **`pit_sector_missing:ACS`**
- `attempt`: `1`
- `createdAt`: `2026-12-20T12:12:01.161552+00:00`
- `startedAt`: `2026-12-20T12:12:03.138525+00:00`
- `finishedAt`: `2026-12-20T12:12:03.322923+00:00`
- `progress`: `{}` — `result`: `{}` — `inputHash`: `null`

El run fue reclamado y fallado cerrado por el worker local del stack de desarrollo (`DIA_D_SIM_RUN_WORKER_ENABLED=true` ya presente en `run-dev`), sin cambios de gobernanza ni workers nuevos.

## 4. Certificabilidad y realimentación

- `bolsa_application.dia_d_study_feedback.study_run_is_certifiable` sobre el resultado real (vacío/fallido) devuelve **`False`**.
- Motivos concretos de no certificación:
  1. El run no completó: falló cerrado en el binding PIT sectorial (`pit_sector_missing:ACS`).
  2. No existe `result` con `studyExperiment` válido (`walk_forward`/`counterfactual`), `qualityGate.passed=true`, `usedTradingDays=requestedTradingDays>=60`, `dailyCurve` completa ni sin huecos invalidantes.
  3. No hay métricas, curva diaria, `effectiveWindow` ni `inputHash` que certificar.
- `feedbackApplied=false`: el diario `dia_d_study_feedback_journal` tiene **0 filas** para `run_id=a25523e9cfb4433dbcbbe4ec0`; un run fallido/no certificable no escribe diario ni aplica señal.

## 5. Huecos PIT declarados (sin fabricación ni retrofechado)

- **Sector histórico ausente (Gate 0):** `instrument_sector_observations` tiene **0 filas** en `bolsa_v1`; no hay observación sectorial PIT ≤ `t0` para ACS ni para el resto de instrumentos, por lo que tampoco un fallback podría resolverlo. Bloquea el estudio con `pit_sector_missing:ACS`.
- **Packs FA legacy sin disponibilidad:** los `statementPack` de ACS y SAN en `bolsa_v1` son `fa_statement_pack_v1` sin `availableAt`; aunque el binding sectorial se resolviera, la reconstrucción FA as-of histórica fallaría cerrado (`fa_pit_missing`) y no se usarían retrospeciendo su captura.
- No se crearon observaciones sectoriales, barras ni fundamentales sintéticos o retrofechados.

## 6. Salvaguardas

- PR #133 **no fusionada**; `main` **sin cambios**.
- Workers AUTO/PAPER/SIM real permanecen apagados; `activationAllowed=false`; dinero virtual; sin operaciones reales.
- Sin bump de versión y sin migración nueva en este cierre.

## 7. Artefactos y SHA-256

| Artefacto | SHA-256 |
| --- | --- |
| `preflight-pit-acs-2026-12-20.json` | `c6b3f60fe519f6bfc7704fa71a202d093c0855809ef8ea47d35c987806242413` |
| `real-study-run-ACS-2026-12-20.json` | `8b1a1a6da0055b38eadd0c3f403bea7d6cac0003c4895b593587bbe88ce2dcd2` |
| Payload canónico del run (JSON ordenado, sin espacios) | `7625d42ca085e9c926565892610c73a919ad39bdbc0f64e7422c7356f6412376` |
| Payload canónico del preflight | `b02050f4714a4bb7848ae22554177b44efbefa1d6f576fa2a5ef27068602fcc2` |
| SHA de código `c79dd5e5f1d14f0bb1e3f9c64fbacc862bbe38c2` | commit de git |

El certificado estructurado equivalente está en `certificado-estudio-dia-d-2026-12-20.json`.

## 8. Veredicto

- **Cierre técnico del P2 de vintages PIT:** completado, con pruebas locales y CI remoto en verde.
- **Certificación del resultado del estudio DÍA-D largo ACS (5 años, walk-forward):** **`NOT_CERTIFIED`** por gaps PIT reales (`instrument_sector_observations=0`; packs FA legacy sin `availableAt`). No se debe activar AUTO/PAPER ni operar con dinero real sobre este resultado.
