# Anexo de ADR-059 — contrato de análisis fundamental PIT — 2026-12-25

Este anexo desarrolla el punto 7 del programa de
[ADR-059](./059-autoaprendizaje-gobernado-ficha.md) para el análisis
fundamental. No modifica el contrato de medición ADR-058, no abre ADR-059.2, no
cambia el canal de noticias `NewsChannelV1` ni el motor técnico
`analysis_engine_v2`. `activationAllowed=false`; AUTO/PAPER/LIVE siguen fuera.

## Decisión

Se define el contrato versionado **`fundamental_pit_v1`** (`schemaVersion
1.1.0`, ampliación aditiva compatible con `1.0.0`), implementado en
[`fundamental_pit_contract_v1.py`](../../packages/py/application/src/bolsa_application/fundamental_pit_contract_v1.py)
y validado en el expediente
[`fundamental-pit-2026-12-25`](../engineering/evidence/fundamental-pit-2026-12-25/README.md).

El bloque fundamental es independiente en datos y salida:

- No consume `analysis_engine_v2`, sus porcentajes ni sus estados.
- No consume ni escribe `NewsChannelV1` (canal de titulares de ADR-058 §17).
- No escribe BD, no envía órdenes y no se integra automáticamente en
  publicaciones (`integratesAutomatically=false`).
- Reutiliza, sin modificarlos, los módulos existentes
  `fundamentals_as_of.py`, `fundamental_card.py`, `fundamental_assessment.py`,
  `fundamental_inputs.py`, `score_fund.py`, `as_of_cut.py` y
  `fundamental_gate.py`.

## Contrato temporal PIT

1. Un estado financiero solo entra en el corte `asOf` si su cierre
   `endDate ≤ asOf` y su disponibilidad real `availableAt` cae dentro del día
   `asOf` (corte fin de jornada UTC de `fundamentals_as_of.py`).
2. Si un mismo periodo tiene varios vintages (revisión o re-expresión), se usa
   el último disponible en el corte; nunca se retrofecha una revisión ni se
   sobrescribe un vintage antiguo conservando su fecha.
3. `availableAt` debe ser verificable. Un pack ausente, legacy sin vintage o
   publicado después del corte no se usa: se declara hueco
   `fa_pit_missing` y el bloque queda `status=gap`.
4. Cada campo financiero no disponible en el corte se declara hueco
   `fa_pit_field_missing` con `group`, `field` y `reason`. No se rellena con el
   snapshot live de hoy ni con ceros implícitos.
5. La procedencia se publica en `provenance.publications[]` (`history`,
   `endDate`, `availableAt`, `availableAtSource`), junto con
   `statementAvailableAt`, `sourceVersion` y `excludedStatementRows`.

## Categorías y salida

`financials` agrupa los campos exigidos del análisis fundamental:

- `income`: `totalRevenue`, `netIncome`, `operatingIncome`, `ebitda`.
- `balance`: `totalAssets`, `totalStockholderEquity`, `totalDebt`, `totalCash`.
- `margins`: `operatingMargin`, `profitMargin`.
- `growth`: `revenueGrowth`, `earningsGrowth`.
- `debt`: `debtToEquity`, `currentRatio`.
- `ratios`: `trailingPe`, `forwardPe`, `priceToBook`, `roe`, `roa`, `fcfYield`.
- `cashflow`: `freeCashflow`.

Los campos esenciales (`ESSENTIAL_FUNDAMENTAL_FIELDS`) son todos los anteriores
salvo los auxiliares que el pack PIT puede no traer legítimamente
(`growth.earningsGrowth`, `ratios.forwardPe`, `ratios.priceToBook`).

Además publica `status` (`available` / `partial` / `gap`),
`usableForScoring`, `completeness`, `scoring` (`scoreVersion`, `scoreFund`,
`scoreDisplay100`, `distress`, `pillars`, `coverage`, `confidence`),
`separation` y `contractHash` SHA-256 determinista. La interpretación es por
activo (`scope=per_asset`) y usa el scoring determinista `fund_score_v1`; el
campo `regime` es contexto y en `v1` no cambia pesos ni umbrales
(`regimeApplied=false`).

## Scoring parcial y completitud

`usableForScoring=true` solo significa que el score determinista pudo
calcularse (hay estados y señales en el corte, sin `pointInTime=blocked`); no
significa que el análisis fundamental esté completo. Para separar ambos
conceptos, `completeness` publica:

- `level` (`complete` / `partial` / `gap`) y `complete`;
- `usableForScoring` y `scoringUsableDoesNotImplyComplete=true`;
- `essentialFields`, `essentialPresent`, `missingEssentialFields` y
  `auxiliaryFieldsMissing`;
- `coverage` y `confidence` tomados de `scoring`;
- `definition` de la regla.

`level=complete` exige `usableForScoring=true` y todos los campos esenciales
presentes; `status=partial` puede coexistir con `level=complete` cuando solo
faltan campos auxiliares. Un corte sin `revenueGrowth` por falta de ejercicio
anterior queda `level=partial` aunque tenga score.

El guard determinista `evaluate_fundamental_pit_consumption(contract, ...)`
(`fundamental_pit_consumption_guard_v2`) devuelve `guard`, `mode`,
`consumable`, `checks` y `blockingReasons` y comprueba de forma explícita:

1. versión de contrato (`fundamental_pit_v1`) y `schemaVersion` admitida
   (`1.0.0` o `1.1.0`; ausente o desconocida bloquea);
2. integridad del contenido: `contractHash` presente, con formato SHA-256
   hexadecimal de 64 caracteres e igual a
   `compute_fundamental_pit_contract_hash(contract)` (canonicalización JSON
   determinista sin el propio hash);
3. `status` y `usableForScoring`;
4. campos esenciales presentes (obligatorio en modo estricto
   `require_complete=True`; un contrato `1.0.0` sin `completeness` queda
   bloqueado en modo estricto pero puede consumirse en `scoring_only`);
5. `coverage` y `confidence` presentes y, si el consumidor los pasa,
   `min_coverage` y `allowed_confidence`;
6. procedencia verificable: `publications[]` no vacía, con `history`,
   `endDate ≤ asOf`, `availableAt` dentro del corte UTC fin de jornada,
   `availableAtSource` y `statementAvailableAt` verificables; cada
   `availableAtSource` debe pertenecer al registro reconocido
   (`cnmv_ifa_official_publication[_restated]`,
   `afm_esef_nl_official_publication[_restated]`, ampliable mediante
   `recognized_available_at_sources`);
7. coherencia temporal: `statementAvailableAt` debe coincidir con el máximo de
   `publications[].availableAt`, comparado como instantes UTC;
8. `pointInTime != blocked`.

Los checks de `contractHash` y `schemaVersion` son siempre obligatorios,
también con `require_verified_provenance=False`, que solo omite los checks de
procedencia (6, 7 y `pointInTime`). El hash acredita integridad del contenido
frente a cambios accidentales o inconsistentes, no autenticidad criptográfica:
quien pueda reescribir el contrato puede recalcularlo. El registro de fuentes
es una allowlist de código, no una atestación externa de la publicación.

En modo estricto un `gap` o un bloque con campos esenciales ausentes queda
bloqueado. `require_complete=False` declara explícitamente el modo
`scoring_only`, que admite un score determinista utilizable sin presentarlo
como análisis completo. El guard no integra el bloque en la ficha ni en
decisiones de cartera; cualquier consumo real exigirá plan y autorización
propios.

## Validación

- Pruebas nuevas en
  [`test_fundamental_pit_contract_v1.py`](../../packages/py/application/tests/test_fundamental_pit_contract_v1.py)
  más la batería PIT existente: **77 passed** (24 del contrato: separación,
  cortes, huecos, parcial/completo/`gap`, procedencia, modo `scoring_only`,
  integridad del hash, `schemaVersion` `1.0.0`/`1.1.0`, registro de fuentes
  reconocidas y coherencia de `statementAvailableAt`).
- Validación en solo lectura sobre `bolsa_v1`: 181 instrumentos con
  `statementPack`, 35 con fechas oficiales CNMV; BBVA y ACS validados en cortes
  antes/después de la publicación anual con **14/14 comprobaciones en PASS**,
  sin backdating y con huecos explícitos.
- El requisito original de noticias sigue cubierto por `NewsChannelV1`; este
  anexo no lo sustituye ni lo modifica.

El contrato queda definido y validado en aislamiento. Su cableado a la ficha
técnica, a noticias o a cualquier decisión operativa no forma parte de este
anexo y exigirá plan y autorización propios.
