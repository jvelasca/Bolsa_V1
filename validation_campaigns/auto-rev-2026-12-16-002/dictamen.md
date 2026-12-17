# Dictamen de revisión de aceptación AUTO — campaña sucesora `auto-rev-2026-12-16-002`

- **Fecha:** 2026-12-16
- **Campaña padre:** [`auto-rev-2026-12-16-001`](../auto-rev-2026-12-16-001/) (se conserva intacta; su dictamen histórico sigue siendo `FAIL`)
- **Protocolo aplicado:** [`protocolo-revision-aceptacion-auto-2026-12-16.md`](../../docs/engineering/protocolo-revision-aceptacion-auto-2026-12-16.md)
- **Matriz base:** [`auditoria-maestra-auto-2026-12-16.md`](../../docs/engineering/auditoria-maestra-auto-2026-12-16.md)
- **Sujeto auditado:** árbol local `28b5bea4b6185249f01a9ef03c2ea23d95ffb85a`, rama `feat/dia-d-por-valor-simulador`, `dirty=true`, nuevo `dirtyDiffHash=sha256:166aa8cabb452f286119e457234ccb68559bf20763257aa832e60f32f293095a` (11 ficheros rastreados modificados con correcciones T11/T16/T17 y 2 documentos no rastreados declarados; capturado antes de crear esta carpeta). No se atribuyen resultados a `main` ni a la PR #132.
- **Alcance ejecutado:** campaña completa T01–T18 sobre bases de validación nuevas y aisladas (`bolsa_v1_auto_rev_20261216_002`, `_002_t18` y `_002_verify`), sin commits/push, sin tocar PR #132, sin modificar migraciones o código, sin activar workers AUTO/PAPER y sin escribir en BD productiva.
- **Entorno:** Playwright mock y Ollama se mantienen en el entorno existente; no se instaló navegador ni modelo. La ausencia de ejecutable Chromium se registra como `INCONCLUSIVE`, no como fallo de producto.

## 1. Veredicto

**Campaña `BLOCKED` (código de salida 2). No existe ningún check obligatorio `FAIL` tras las correcciones; Gate 0 PIT histórico permanece `BLOCKED / NO SUPERADO` como prerrequisito duro y los requisitos cerrados siguen en `0/65`.**

| Dimensión | Resultado |
| --- | --- |
| Checks obligatorios `FAIL` | 0 |
| Checks `INCONCLUSIVE` | T01, T02, T13, T15, T17 |
| Checks `NOT_RUN` | T14, T18 |
| Campaña 002 | **BLOCKED** |
| Campaña histórica 001 | **FAIL** (sin cambios) |
| Gate 0 PIT histórico (`t0=2026-11-02`) | **BLOCKED / NO SUPERADO** |
| Requisitos de matriz cerrados | `0/65` |
| Scripts AUTO propuestos / documentos `AUTO_*.md` | `0/21` / `0/16` |
| Aceptación técnica AUTO integral | **NO CONCEDIDA** |
| Aceptación operativa | **NO CONCEDIDA** |
| Autorización de activación AUTO/PAPER | **NO AUTORIZADA** |
| Merge PR #132 | **NO AUTORIZADO** |
| Dinero real / cambios de política o límites | **NO AUTORIZADOS** |

## 2. Resultado por grupo

| Grupo | Estado | Evidencia resumida |
| --- | --- | --- |
| T01 · Datos | `INCONCLUSIVE` | 142 unitarios PIT PASS; 6 PostgreSQL real PASS; scripts read-only salen `2` fail-closed sobre BD aislada sin lista de estudio (`estudio_list_missing` / `universe_empty`); sin export no se ejecuta dry-run. |
| T02 · Identidad | `INCONCLUSIVE` | 2 unitarios PASS; 3 cadenas PG PASS; 1 residual PG PASS; script de identidad sale `2` fail-closed por `estudio_list_empty`; falta cobertura transversal. |
| T03 · Indicadores | `PASS` | 149 PASS herméticos/golden; sin CLI independiente ni mutación sistemática. |
| T04 · Selección | `PASS` | 92 PASS; unitarios/sintéticos. |
| T05 · Capital | `PASS` | 46 unitarios + 2 concurrencia PG + 5 reservas PG PASS. |
| T06 · Correlación | `PASS` | 22 PASS de suite base de cartera v2. |
| T07 · Compras | `PASS` | 127 PASS; mayoría con mocks/flags. |
| T08 · Ventas | `PASS` | 89 unitarios + 4 PG de identidad de salida PASS. |
| T09 · Ejecución | `PASS` | 78 unitarios + 3 golden day PG + 4 fill cycle seal PG PASS. |
| T10 · Persistencia | `PASS` | 40 unitarios + 4 durables PG PASS. |
| T11 · Concurrencia | `PASS` | 15 unitarios + 4 lease claim PG + 2 concurrencia PG PASS; repetición en BD nueva `_002_verify` 4 PASS; guarda de head corregida a `078_sector_obs_provenance`. |
| T12 · Recuperación | `PASS` | 28 unitarios + 5 hardkill PG + 2 crash injection PG + 2 multiprocess PG PASS. |
| T13 · PAPER | `INCONCLUSIVE` | 10 unitarios + 1 PG del certificador PASS en BD aislada sin material PAPER real; no hay campaña PAPER real. |
| T14 · Estrategias | `NOT_RUN` | 208 tests PASS; scripts/campaña Mode A/B con PIT real no ejecutados por Gate 0 BLOCKED y PR #132 NO APROBADA. |
| T15 · IA | `INCONCLUSIVE` | 28 PASS y 1 skipped (`test_golden_and_ollama.py`: Ollama vacío/modelo ausente, confirmado con `-rs`); `test_ai_authoring.py` 3 PASS; un skip no cuenta como PASS. |
| T16 · Seguridad | `PASS` | 76 unitarios + 26 auth/DB + 6 cuentas cerradas PG + 7 evidencia PG PASS; repetición en BD nueva `_002_verify` 7 PASS; guarda de head corregida a `078_sector_obs_provenance`. |
| T17 · UI | `INCONCLUSIVE` | Web completo 3069 passed en 412 ficheros (`format-ratchet` y `barrido-global-first-level` PASS); foco AUTO 645 PASS en 67 ficheros; Playwright mock no evaluable (54 fallos por ejecutable Chromium headless ausente en la caché del entorno). |
| T18 · E2E | `NOT_RUN` | Cadena diaria PG 1 PASS en BD aislada `_002` y 1 PASS en BD nueva `_002_t18`; scheduler zero-human PG 2 PASS; motor día completo 2 PASS; Playwright live no ejecutado por requerir servidor/seed, navegador y Gate 0 PASS. |

## 3. Correcciones respecto a la campaña 001

- **T11:** `test_migration_063_roundtrip_adds_and_drops_the_lease_columns` pasa con la guarda de head actualizada a `078_sector_obs_provenance`; 4 PASS en base de trabajo y 4 PASS en base aislada nueva.
- **T16:** `test_head_and_schema_are_the_ones_the_store_needs` pasa con la guarda de head actualizada; 7 PASS en base de trabajo y 7 PASS en base aislada nueva.
- **T17:** `T17_web_unit` pasa de 2 fallos/3067 PASS a 3069 PASS/0 fallos; se mantienen `BASELINE = 131` y `FORBIDDEN_FIRST_LEVEL_TOKENS` sin relajar.
- La evidencia histórica de `auto-rev-2026-12-16-001` (incluido su dictamen `FAIL`) no se sobrescribió; se verificó su integridad antes y después de esta ejecución.

## 4. Gate 0 y fuentes PIT C1–C4

- Búsqueda local de export/snapshot/histórico sectorial: `0` ficheros encontrados.
- C1–C4: `POR_VALIDAR`; ninguna fuente cumple `as_of <= retrieved_at <= 2026-11-02`, procedencia externa verificable, versión, hash y cobertura 81/81 LISTA ESTUDIO.
- Yahoo/XTB live y el catálogo actual no son aptos como histórico; no se retrofecha `retrieved_at`.
- No se ejecutó importación real ni `ensure_migrated` sobre datos; **Gate 0 sigue BLOCKED / NO SUPERADO**.

## 5. Adjudicación de la matriz

- Se evaluaron los 65 IDs `A-01`…`H-11`; **ninguno pasa a `CERRADO`** porque no se cumplen simultáneamente las seis condiciones del protocolo §3.2, en particular la prueba adversaria específica, la ficha de cierre completa y el verificador independiente.
- Los estados previos se conservan íntegros en [`checks/REQUIREMENTS-ADJUDICATION.json`](checks/REQUIREMENTS-ADJUDICATION.json) y [`report.json`](report.json).
- La agregación fail-closed da `FAIL` solo si existe check obligatorio `FAIL`; al no haberlo, Gate 0 `BLOCKED` impide `PASS` y sitúa la campaña en `BLOCKED`.

## 6. Limitaciones y notas de entorno

- Todas las suites pytest se ejecutaron con `DATABASE_URL` apuntando a bases aisladas nuevas; no se usó la BD de desarrollo/productiva ni se reutilizaron bases de la 001. Los logs no incluyen credenciales.
- `T15` mantiene un test skipped por Ollama ausente; no cuenta como `PASS`.
- `T17_playwright_mock` no pudo ejecutarse por ausencia del ejecutable `chrome-headless-shell` en la caché del entorno; se registra `INCONCLUSIVE`, no `FAIL` de producto.
- No se modificó código, tests, configuración, migraciones, ADRs ni `PROJECT_STATE.md`; cambios locales: evidencia nueva de la campaña 002 y sección de registro añadida a la auditoría maestra sin alterar §11.

## 7. Evidencia

- Manifiesto: [`campaign-manifest.json`](campaign-manifest.json)
- Informe estructurado: [`report.json`](report.json)
- Checks por grupo: [`checks/`](checks/)
- Logs completos y `run-results.tsv`: [`logs/`](logs/)
- Artefactos de scripts read-only: [`artifacts/scripts/`](artifacts/scripts/)
- Hashes y manifiesto de evidencia: [`hashes.sha256`](hashes.sha256) y [`evidence-manifest.json`](evidence-manifest.json)
