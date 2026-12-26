# Contrato de análisis fundamental PIT `fundamental_pit_v1` — 2026-12-25

Contrato versionado propio para el análisis fundamental point-in-time, separado
del motor técnico (`analysis_engine_v2`), de sus porcentajes y del canal de
noticias (`NewsChannelV1`). Especificación en el
[anexo de ADR-059](../../../adr/059-autoaprendizaje-gobernado-ficha.md) y
código en
[`fundamental_pit_contract_v1.py`](../../../../packages/py/application/src/bolsa_application/fundamental_pit_contract_v1.py).

Este ciclo no cambia `analysis_engine_v2`, la ficha técnica v2, el pack v2, el
canal de noticias ni los modos AUTO/PAPER/LIVE. No escribe en BD, no envía
órdenes y no arranca servicios. `activationAllowed=false`.

## Alcance del contrato

| Aspecto | Regla |
| --- | --- |
| Canal | `channel=fundamental_pit`, contrato `fundamental_pit_v1`, schema `1.1.0` (aditivo sobre `1.0.0`) |
| Entrada | `instruments.profile_snapshot.statementPack` (`fa_statement_pack_v2` o `v1` con vintages) |
| Corte temporal | `endDate ≤ asOf` y disponibilidad real `availableAt` dentro del día `asOf` (corte fin de jornada UTC) |
| Vintage | Se elige el último vintage disponible por periodo; una revisión no se retrofecha |
| Huecos | Pack ausente/legacy/publicado después → `fa_pit_missing`; cada campo no disponible → `fa_pit_field_missing` |
| Categorías | `income`, `balance`, `margins`, `growth`, `debt`, `ratios`, `cashflow`; campos esenciales en `ESSENTIAL_FUNDAMENTAL_FIELDS` (auxiliares `earningsGrowth`, `forwardPe`, `priceToBook`) |
| Completitud | `completeness.level` (`complete` / `partial` / `gap`), `complete`, `essentialFields`, `essentialPresent`, `missingEssentialFields`, `auxiliaryFieldsMissing`, `coverage`, `confidence`; `usableForScoring=true` no implica análisis completo |
| Guard de consumo | `evaluate_fundamental_pit_consumption(contract, ...)` (`guard_v2`): comprueba contrato y `schemaVersion` admitida (`1.0.0`/`1.1.0`), integridad de `contractHash`, `status`/`usableForScoring`, campos esenciales, `coverage`/`confidence`, procedencia dentro del corte UTC, registro de fuentes reconocidas y coherencia de `statementAvailableAt`; devuelve `mode`, `consumable`, `checks`, `blockingReasons` |
| Procedencia | `publications[]` con `history`, `endDate`, `availableAt`, `availableAtSource`; `statementAvailableAt`, `sourceVersion`, `excludedStatementRows` |
| Interpretación | Por activo (`scope=per_asset`) con `bias` determinista de `score_fund_v1`; `regime` es contexto y no altera pesos/umbrales en v1 (`regimeApplied=false`) |
| Separación | `independentOfNewsChannel=true`, `independentOfTechnicalEngine=true`, `separateFromTechnicalPercentages=true`, `writesTechnicalAnalysis=false`, `writesNewsChannel=false`, `integratesAutomatically=false`, `activationAllowed=false` |
| Identidad | `contractHash` SHA-256 determinista sin incluir el propio hash |

Módulos reutilizados sin modificarlos: `fundamentals_as_of.py` (filtro PIT y
reconstrucción), `fundamental_card.py`, `fundamental_assessment.py`,
`fundamental_inputs.py`, `score_fund.py`, `as_of_cut.py` y
`fundamental_gate.py`. El canal de noticias `technical_analysis_news.py` no se
importa ni se altera.

## Pruebas automáticas

```powershell
.\.venv\Scripts\python.exe -m pytest `
  packages/py/application/tests/test_fundamental_pit_contract_v1.py `
  packages/py/application/tests/test_dia_d_study_fa.py `
  packages/py/application/tests/test_dia_d_fa_pit_import.py `
  packages/py/market/tests/test_fundamentals_as_of.py `
  packages/py/analytics/tests/test_as_of_cut.py `
  packages/py/analytics/tests/test_fundamental_card_f1.py -q
```

Resultado: **77 passed** (incluye 24 pruebas del contrato, 14 nuevas de la
ampliación de integridad y procedencia del guard). Cubren: hueco antes de la
publicación, uso exclusivo del vintage disponible, revisión no retroactiva,
huecos por campo en pack parcial, pack ausente/legacy, determinismo del hash,
etiqueta de régimen sin cambio de score, separación de canales, scoring parcial
no completo, corte completo consumible con política explícita de
cobertura/confianza, bloqueo de `gap` y procedencia no verificable, modo
`scoring_only` explícito, hash manipulado/ausente/mal formado/no serializable,
`schemaVersion` desconocida y compatibilidad `1.0.0`, fuentes reconocidas y no
reconocidas, coherencia de `statementAvailableAt` con las publicaciones y
persistencia de integridad/`schemaVersion` al desactivar la verificación de
procedencia.

## Completeness y guard de consumo

`status=partial` y `usableForScoring=true` pueden coexistir: el score
determinista se calcula con los estados y señales disponibles en el corte. Para
evitar que eso se lea como análisis completo:

- `completeness.level=complete` exige score utilizable y todos los campos
  esenciales presentes; `missingEssentialFields` enumera los ausentes y
  `auxiliaryFieldsMissing` los no esenciales que puede faltar el pack PIT.
- Un corte sin ejercicio anterior (sin `revenueGrowth`) queda `partial` aunque
  tenga score; el guard estricto lo rechaza.
- `evaluate_fundamental_pit_consumption` (`guard_v2`) verifica
  `schemaVersion` admitida (`1.0.0`/`1.1.0`), integridad de `contractHash`
  mediante `compute_fundamental_pit_contract_hash`, `status`/`usableForScoring`,
  campos esenciales, `coverage`/`confidence` (con `min_coverage` y
  `allowed_confidence` opcionales), procedencia verificable (`publications[]`,
  `availableAt` dentro del corte UTC, `availableAtSource`,
  `statementAvailableAt`), registro de fuentes reconocidas
  (`cnmv_ifa_official_publication[_restated]`,
  `afm_esef_nl_official_publication[_restated]`, ampliable con
  `recognized_available_at_sources`) y coherencia de `statementAvailableAt` con
  el máximo de `publications[].availableAt` como instantes UTC.
- `require_complete=True` es el modo por defecto y bloquea `gap` o parciales
  por campos esenciales; `require_complete=False` declara `mode=scoring_only`
  de forma explícita y solo admite scoring determinista utilizable. Un contrato
  `1.0.0` sin `completeness` queda bloqueado en modo estricto y solo puede
  consumirse como `scoring_only`.
- `require_verified_provenance=False` omite solo los checks de procedencia
  (incluido `pointInTime`); `contract_hash` y `schemaVersion` siguen siendo
  obligatorios.
- Límites: el hash acredita integridad del contenido, no autenticidad
  criptográfica (quien pueda reescribir el contrato puede recalcularlo); el
  registro de fuentes es una allowlist de código, no una atestación externa de
  la publicación.

## Validación con datos reales de publicación (solo lectura)

Sondas reproducibles:

- [`probe_statement_pack.py`](./probe_statement_pack.py) →
  [`muestra-pit-2026-12-25.json`](./muestra-pit-2026-12-25.json).
- [`validate_live_fundamental_pit.py`](./validate_live_fundamental_pit.py) →
  [`validacion-pit-viva-2026-12-25.json`](./validacion-pit-viva-2026-12-25.json).

Captura: `2026-12-25T19:31:21.546741+00:00`, transacción `READ ONLY`.

- `instruments` con `statementPack`: **181**; con `fundamentals`: **181**;
  objeto válido: **181**.
- Valores con fechas oficiales CNMV: **35** (incluyen BBVA y ACS).
- Se validaron BBVA y ACS en cuatro cortes cada uno con sus fechas oficiales de
  publicación anual:

| Valor | Corte anterior a publicación | Corte con último ejercicio disponible | Último `endDate` | `statementAvailableAt` |
| --- | --- | --- | --- | --- |
| BBVA | `2021-02-11` | — | — | hueco `fa_pit_missing` |
| BBVA | — | `2022-03-01` | `2021-12-31` | `2022-02-15` |
| BBVA | — | `2026-02-12` | `2024-12-31` | `2025-02-14` |
| BBVA | — | `2026-02-15` | `2025-12-31` | `2026-02-13` |
| ACS | `2021-04-04` | — | — | hueco `fa_pit_missing` |
| ACS | — | `2022-04-01` | `2021-12-31` | `2022-03-31` |
| ACS | — | `2026-03-30` | `2024-12-31` | `2025-04-02` |
| ACS | — | `2026-03-31` | `2025-12-31` | `2026-03-31` |

- **14/14 comprobaciones en PASS**: antes de la primera publicación oficial el
  contrato queda en hueco; todas las publicaciones incluidas tienen
  `availableAt ≤ asOf`; el día anterior a la publicación del ejercicio 2025 se
  usa 2024 y desde el día de publicación se usa 2025, sin backdating.
- En los cortes con estados disponibles el estado es `partial`: los campos no
  derivables del pack PIT (`earningsGrowth`, `forwardPe`, `priceToBook` y los
  que falten en cada emisor) se declaran huecos explícitos; no se rellenan con
  el snapshot live de hoy.
- El score determinista solo se publica cuando hay estados y señales en el
  corte; `scan`/`gate` y la ficha técnica no consumen este bloque en este
  ciclo.

## Dictamen de Fase 6

- **Contrato fundamental PIT**: definido, implementado en aislamiento y validado
  con pruebas y datos reales de publicación; la semántica de completitud y el
  guard de consumo se añadieron de forma aditiva (`schemaVersion 1.1.0`) para
  no confundir scoring utilizable con análisis completo.
- **Canal de noticias**: requisito original sigue cumplido con `NewsChannelV1`
  sin cambios.
- **Integración**: no se ha cableado al motor técnico ni a publicaciones; no se
  declara autoaprendizaje ni mejora. Cualquier uso en la ficha o en operación
  exige autorización y plan propios.
- **Límites**: no se aplican migraciones, no se modifican datos, no se tocan
  `analysis_engine_v2`, `analysis_pack_v2` ni goldens v2; AUTO/PAPER/LIVE
  siguen **OFF**.
