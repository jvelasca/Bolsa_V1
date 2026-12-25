# Dictamen de campaña — Ola 1 AUTO (datos, identidad y auditorías con fixtures)

- **Campaña:** `auto-wave1-2026-12-16`
- **Fecha UTC:** 2026-12-16
- **Sujeto auditado:** árbol local, rama `feat/dia-d-por-valor-simulador`, HEAD `08925d4b561902fa7e52eb30a9aeecf5143eebf2`
- **Árbol:** sucio solo por los 11 ficheros rastreados y 4 documentos preexistentes declarados en `baseline.json`; `dirtyDiffHash = sha256:b5789ee78ef3883263bf6e2400feb29ad83020eeff7a00eec638403960879716` (no recalculado respecto a la línea base histórica). Los cambios de Ola 1 están en los commits `6e24bd5c`, `bcb2f0f1`, `e98f4c0e`, `22892137`, `118b074a`, `528d4173` y `08925d4b`.
- **Atribución:** solo árbol local; no se atribuye a `main` `04796120dc9148faea3963c9b0f295ce0d3a6d8b` ni a PR #132 `41532bd1d48a99bd4ac3d5a82ebadc8826f12094`.
- **Estado de campaña:** `BLOCKED` (PASS técnico con fixtures; Gate 0 PIT histórico sigue `BLOCKED`; sin cierre aplicado a la matriz maestra).
- **Fixtures:** `SYNTHETIC_TECHNICAL`, `isHistorical=false`, `validatesPitHistory=false`, `validatesEconomicResults=false`; nunca se presentan como validación histórica, PIT real ni económica.

## Resumen ejecutivo

Los siete requisitos de Ola 1 tienen implementación y evidencia técnica reproducible en PASS sobre fixtures sintéticos etiquetados y PostgreSQL aislado. Cuatro requisitos (`A-01`, `A-02`, `A-07`, `A-09`) se proponen como **candidatos a `CERRADO`**, pendientes de verificación independiente conforme al protocolo §6.7. Tres requisitos permanecen **`NO CERRADO`**:

- `A-03`: PASS técnico con fixtures; la validación sobre datos reales queda condicionada por Gate 0 (`G0-PIT-06/07/09`).
- `A-05`: permanece bloqueado por Gate 0 PIT y `G0-PIT-06/08/09`; la Ola 1 solo entrega implementación y evidencia técnica sintética.
- `A-10`: las cuatro CLI y T03 son PASS técnico; T01/T02 conservan `INCONCLUSIVE` por la validación histórica real dependiente de Gate 0.

No se modifica la matriz maestra: **0/65 requisitos cerrados aplicados**. Ningún resultado autoriza merge de PR #132, activación AUTO/PAPER, workers, dinero real ni cambios de política o límites.

## Resultados por requisito

| Requisito | Estado comprobación | PASS técnico | Veredicto propuesto | Veredicto final | Evidencia principal |
| --- | --- | --- | --- | --- | --- |
| A-01 | PASS | Sí | CERRADO | Pendiente verificador independiente | `checks/REQ-A-01.json`, `artifacts/auto_identity_audit.fixture.json` |
| A-02 | PASS | Sí | CERRADO | Pendiente verificador independiente | `checks/REQ-A-02.json`, `artifacts/auto_data_integrity_audit.fixture.json` |
| A-03 | INCONCLUSIVE (real) | Sí | NO CERRADO | NO CERRADO | `checks/REQ-A-03.json`, `artifacts/auto_data_integrity_audit.fixture.json` |
| A-05 | INCONCLUSIVE (Gate 0) | Sí | NO CERRADO | NO CERRADO | `checks/REQ-A-05.json`, `artifacts/auto_data_integrity_audit.fixture.json` |
| A-07 | PASS | Sí | CERRADO | Pendiente verificador independiente | `checks/REQ-A-07.json`, `artifacts/auto_data_integrity_audit.fixture.json` |
| A-09 | PASS | Sí | CERRADO | Pendiente verificador independiente | `checks/REQ-A-09.json`, `artifacts/auto_data_integrity_audit.fixture.json` |
| A-10 | INCONCLUSIVE (T01/T02 real) | Sí | NO CERRADO | NO CERRADO | `checks/REQ-A-10.json`, cuatro artefactos CLI |

## Evidencia reproducible

### Auditorías CLI (read-only, deterministas, idempotentes)

| Script | Artefacto | `overall` | Checks | `evidenceHash` | Exit | Idempotencia |
| --- | --- | --- | --- | --- | --- | --- |
| `auto_data_integrity_audit.py` | `artifacts/auto_data_integrity_audit.fixture.json` | PASS | 17 | `sha256:fd03f411db06eea69b4d733603d2168fbcbf40fa902622b22d6ebd6517d437ce` | 0 | Sí |
| `auto_identity_audit.py` | `artifacts/auto_identity_audit.fixture.json` | PASS | 3 | `sha256:6b6552fce02be8818802f7dfa840ece5e3ec65b6e5964a2de89fe0c8e4658f82` | 0 | Sí |
| `auto_lookahead_audit.py` | `artifacts/auto_lookahead_audit.fixture.json` | PASS | 9 | `sha256:20943f0e2e121178b28b10c5172f2768decf0315c8c60fab90a1d3c86043815f` | 0 | Sí |
| `auto_indicator_audit.py` | `artifacts/auto_indicator_audit.fixture.json` | PASS | 7 | `sha256:d10bd80ea7c4ca18010e18b16ce65d5e8d5122cf76092ec74ddf74b9fa96bf74` | 0 | Sí |

Las cuatro CLI rechazan `--write`/`--migrate`, fixture ausente/malformado, informe vacío o con `skipped` como PASS, y devuelven exit `2` ante FAIL, INCONCLUSIVE o NOT_RUN. Las pruebas adversarias demuestran detección de mutaciones futuras de barras/sector/calendario/indicadores, corrupción OHLCV, manipulación del contrato de calidad, identidad ambigua/huérfana y serie de indicadores manipulada.

### Pruebas ejecutadas (exit 0)

| Bloque | Comando resumido | Resultado | Log |
| --- | --- | --- | --- |
| T01 baseline | Suites de datos/PIT/sector de Anexo A | 142 passed | `logs/T01_data_baseline.log` |
| T01 PG | `test_sector_pit_pg.py` con `SECTOR_PIT_PG_REQUIRED=1` | 6 passed | `logs/T01_sector_pit_pg.log` |
| A-01 unit | `test_auto_identity_audit.py`, `test_instrument_identity_repository.py` | 14 passed | `logs/A01_unit_identity.log` |
| A-01 PG | `AUTO_IDENTITY_CHAIN_PG_REQUIRED=1` + 4 suites identidad/PG | 9 passed | `logs/A01_pg_identity.log` |
| A-02/A-09 | Contrato calidad, frescura, decisión, journal y API | 135 passed | `logs/A02_A09_data_quality.log` |
| A-03 | `test_ohlcv_integrity.py`, barras cerradas/idempotencia, regresiones, finitos | 85 passed | `logs/A03_ohlcv_integrity.log` |
| A-05 | `test_liquidity_pit.py`, apertura AUTO, preflight PIT | 25 passed | `logs/A05_liquidity_pit.log` |
| A-07 | Calendario, manifiesto, DÍA-D walk/runs/audit | 111 passed | `logs/A07_calendar.log` |
| A-09 web | Vitest helper calidad + paneles decisión/no operación/simulador | 40 passed (4 ficheros) | `logs/A09_web_vitest.log` |
| A-10 CLI | `test_auto_wave1_audit_clis.py` | 27 passed | `logs/A10_cli_tests.log` |
| T03 | Seis suites de indicadores/golden/no-lookahead | 149 passed | `logs/T03_indicators.log` |

## Hallazgo corregido durante la ejecución

La primera ejecución del bloque T01 detectó una regresión en `test_dia_d_sim_audit.py`: `compute_ohlcv_liquidity_context` convertía en veto la presencia de barras futuras en el conjunto de entrada, alterando la invariancia de liquidez esperada por Gate 0 `G0-PIT-07`. Se corrigió en `08925d4b` excluyendo estrictamente las barras posteriores al corte antes de validar (sin ocultar duplicados/corrupción visibles), se actualizó la prueba de regresión y se regeneraron todos los artefactos, logs y hashes sobre el HEAD final. El resultado final de T01 y del resto de bloques es exit 0.

## Límites y asuntos no medidos

- Toda la validación de Ola 1 es técnica y sintética; no valida historia PIT real ni resultados económicos.
- Gate 0 PIT histórico permanece `BLOCKED`; no se retrofechó evidencia ni se declaró superado.
- La cobertura histórica real de T01/T02 y `G0-PIT-06/08/09/10/11` queda `NOT_RUN`/`INCONCLUSIVE`.
- El cierre propuesto de `A-01`, `A-02`, `A-07` y `A-09` requiere verificador independiente; este dictamen no altera la matriz maestra.
- Los manifiestos de calendario y fixtures son sintéticos; un manifiesto de producción exigirá fuente real y procedencia verificable.

## Decisión de activación

**NO AUTORIZADA.** Gate 0 `BLOCKED`; Route A aprobada; Route B no autorizada; PR #132 no aprobada; AUTO/PAPER no autorizado; workers `OFF`; dinero real no autorizado. No se inicia la Ola 2 hasta verificación independiente y revisión humana separada.
