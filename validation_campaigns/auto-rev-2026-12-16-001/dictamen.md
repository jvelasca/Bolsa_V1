# Dictamen de revisión de aceptación AUTO — campaña `auto-rev-2026-12-16-001`

- **Fecha:** 2026-12-16
- **Protocolo aplicado:** [`protocolo-revision-aceptacion-auto-2026-12-16.md`](../../docs/engineering/protocolo-revision-aceptacion-auto-2026-12-16.md)
- **Matriz base:** [`auditoria-maestra-auto-2026-12-16.md`](../../docs/engineering/auditoria-maestra-auto-2026-12-16.md)
- **Sujeto auditado:** árbol local `28b5bea4b6185249f01a9ef03c2ea23d95ffb85a`, rama `feat/dia-d-por-valor-simulador`, `dirty=true`, `dirtyDiffHash=sha256:7fa21fdcab073537265ebf4f243181e157655ae46080d04dba8a017baa510e05` (dos documentos no rastreados declarados; diff rastreado vacío). No se atribuyen resultados a `main` ni a la PR #132.
- **Alcance ejecutado:** revisión T01–T18 sobre entorno aislado de validación y evaluación documental/local de fuentes históricas PIT C1–C4. Sin implementación de los 21 scripts, sin rediseño UI, sin documentos `AUTO_*.md` nuevos, sin commits/push, sin tocar PR #132, sin activar workers AUTO/PAPER y sin escribir en BD productiva.

## 1. Veredicto

**Campaña `FAIL` por checks obligatorios fallidos (T11, T16, T17); Gate 0 PIT histórico permanece `BLOCKED`; requisitos cerrados: `0/65`.**

| Dimensión | Resultado |
| --- | --- |
| Aceptación técnica AUTO integral | **NO CONCEDIDA** |
| Aceptación operativa | **NO CONCEDIDA** |
| Autorización de activación AUTO/PAPER | **NO AUTORIZADA** |
| Merge PR #132 | **NO AUTORIZADO** |
| Dinero real / cambios de política o límites | **NO AUTORIZADOS** |
| Gate 0 PIT histórico (`t0=2026-11-02`) | **BLOCKED / NO SUPERADO** |
| Scripts AUTO propuestos | `0/21` |
| Documentos `AUTO_*.md` propuestos | `0/16` |
| Requisitos de matriz cerrados | `0/65` (estados previos conservados) |

La revisión es honesta sobre el resultado negativo: los fallos de T11/T16/T17 son evidencia reproducible del estado del sujeto auditado, no una autorización para corregirlos dentro de esta campaña documental.

## 2. Resultado por grupo

| Grupo | Estado | Evidencia resumida |
| --- | --- | --- |
| T01 · Datos | `INCONCLUSIVE` | 142 unitarios PIT PASS; 6 PostgreSQL real PASS; scripts read-only sobre BD aislada vacía salen `2` fail-closed (`estudio_list_empty`/universo vacío); sin export no se ejecuta dry-run. |
| T02 · Identidad | `INCONCLUSIVE` | 2 unitarios PASS; 3 cadenas PG PASS; 1 residual PG PASS; script de identidad no evalúa LISTA ESTUDIO en BD vacía; falta cobertura transversal. |
| T03 · Indicadores | `PASS` | 149 PASS herméticos/golden; sin CLI independiente ni mutación sistemática. |
| T04 · Selección | `PASS` | 92 PASS; unitarios/sintéticos. |
| T05 · Capital | `PASS` | 46 unitarios + 2 concurrencia PG + 5 reservas PG PASS; sin ledger independiente ni property-based masivo. |
| T06 · Correlación | `PASS` | 22 PASS de suite base de cartera; sin test dedicado ni CLI. |
| T07 · Compras | `PASS` | 127 PASS; mayoría con mocks/flags. |
| T08 · Ventas | `PASS` | 89 unitarios + 4 PG de identidad de salida PASS; sin E2E de protección con worker real. |
| T09 · Ejecución | `PASS` | 78 unitarios + 3 golden day PG + 4 fill cycle seal PG PASS; sin reconciliador independiente. |
| T10 · Persistencia | `PASS` | 40 unitarios + 4 durables PG PASS; sin combinación crash/reintento con contabilidad independiente. |
| T11 · Concurrencia | `FAIL` | 15 unitarios + 2 PG concurrencia PASS; falla `test_migration_063_roundtrip_adds_and_drops_the_lease_columns`: espera head `074` y `alembic_head()` es `078_sector_obs_provenance` (1 failed, 3 passed; reproducido en BD nueva). |
| T12 · Recuperación | `PASS` | 28 unitarios + 5 hardkill PG + 2 crash injection PG + 2 multiprocess PG PASS; sin chaos de servicios ni runbook. |
| T13 · PAPER | `INCONCLUSIVE` | 10 unitarios + 1 PG del certificador PASS en BD aislada sin material PAPER real; no hay campaña PAPER ≥4 días/≥2 regímenes/≥32 ciclos ni `UNKNOWN != 0` real. |
| T14 · Estrategias | `NOT_RUN` | 208 tests PASS; scripts/campaña Mode A/B con PIT real no ejecutados por Gate 0 BLOCKED y PR #132 NO APROBADA. |
| T15 · IA | `INCONCLUSIVE` | 28 PASS y 1 skipped (`test_golden_and_ollama.py`: Ollama vacío/modelo ausente); `test_ai_authoring.py` 3 PASS; un skip no cuenta como PASS. |
| T16 · Seguridad | `FAIL` | 76 unitarios + 26 auth/DB + 6 cuentas cerradas PG PASS; falla `test_head_and_schema_are_the_ones_the_store_needs`: espera head `074` y encuentra `078_sector_obs_provenance` (1 failed, 6 passed; reproducido en BD nueva). |
| T17 · UI | `FAIL` | Web completo 2 failed / 3067 passed: `format-ratchet` 133 > 131 en `position-operating-summary.tsx`; `barrido-global-first-level` detecta `DÍA-D` en `operations-panel.tsx`; foco AUTO 645 PASS en 67 ficheros; Playwright mock `INCONCLUSIVE` por falta de ejecutable Chromium en la caché del entorno. |
| T18 · E2E | `NOT_RUN` | Cadena diaria PG 1 PASS en BD aislada nueva; scheduler zero-human PG 2 PASS; motor día completo 2 PASS; Playwright live no ejecutado por requerir servidor/seed, navegador y Gate 0 PASS. |

## 3. Gate 0 y fuentes PIT C1–C4

- Búsqueda local de export/snapshot/histórico sectorial: `0` ficheros encontrados.
- C1–C4: `POR VALIDAR`; ninguna fuente cumple `as_of <= retrieved_at <= 2026-11-02`, procedencia externa verificable, versión, hash y cobertura 81/81 LISTA ESTUDIO.
- Yahoo/XTB live y el catálogo actual siguen sin ser aptos/prohibidos como histórico. No se retrofecha `retrieved_at`.
- No se ejecutó importación real ni `ensure_migrated` sobre datos; **Gate 0 sigue BLOCKED / NO SUPERADO**.

## 4. Adjudicación de la matriz

- Se evaluaron los 65 IDs `A-01`…`H-11`; **ninguno pasa a `CERRADO`** porque no se cumplen simultáneamente las seis condiciones del protocolo §3.2, en particular la prueba adversaria específica, la ficha de cierre completa y el verificador independiente.
- Los estados previos se conservan íntegros en [`checks/REQUIREMENTS-ADJUDICATION.json`](checks/REQUIREMENTS-ADJUDICATION.json) y [`report.json`](report.json). No se creó matriz paralela; se añadió el registro de revisión al final de la auditoría maestra.
- La agregación de gates da `FAIL` por T11/T16/T17; Gate 0 mantiene `BLOCKED` como prerrequisito duro y no se declara `PASS` por agregación parcial.

## 5. Limitaciones y notas de entorno

- Todas las suites pytest se ejecutaron con `DATABASE_URL` apuntando a bases aisladas de validación; no se usó la BD de desarrollo/productiva.
- `T18_daily_chain_full_e2e_pg` falló inicialmente en BD compartida por residuo de cola (`queued` vs `completed`); repetido en BD aislada nueva `bolsa_v1_auto_rev_20261216_t18` dio `1 passed`.
- T11 y T16 se repitieron en BD aislada nueva `bolsa_v1_auto_rev_20261216_verify` y mantuvieron el mismo fallo de guarda de head `078` frente a `074`.
- Playwright mock no pudo ejecutarse por ausencia del ejecutable `chrome-headless-shell` en la caché del entorno; se registra `INCONCLUSIVE`, no `FAIL` de producto.
- No se modificó código, tests, configuración, migraciones, ADRs ni `PROJECT_STATE.md`; cambios locales: carpeta de evidencia de campaña y sección 11 añadida a la auditoría maestra.

## 6. Evidencia

- Manifiesto: [`campaign-manifest.json`](campaign-manifest.json)
- Informe estructurado: [`report.json`](report.json)
- Checks por grupo: [`checks/`](checks/)
- Logs completos y `run-results.tsv`: [`logs/`](logs/)
- Artefactos de scripts read-only: [`artifacts/scripts/`](artifacts/scripts/)
- Hashes y manifiesto de evidencia: `hashes.sha256` y `evidence-manifest.json`
