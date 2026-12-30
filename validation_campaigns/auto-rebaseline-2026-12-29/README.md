# Campaña `auto-rebaseline-2026-12-29` — re-baseline Ola 1

- **Fecha:** 2026-12-29 (UTC)
- **Naturaleza:** campaña nueva de re-baseline de Ola 1; **no edita** la matriz histórica `docs/engineering/auditoria-maestra-auto-2026-12-16.md` (0/65 se conserva como cifra histórica) ni campañas anteriores.
- **Árbol congelado:** `HEAD=442c6dabe5c6f0d9961d45f14e8174d88ac99dca`, rama `feat/adr-059-2-demo-empirica`; diff canónico `sha256=e481740e5e1dbcd1876faea6d4843aa5462df4b2432cd20879b4b22b122fbad8` (`artifacts/tree-diff-442c6dab-dirty.patch` de `auto-p0-cierre-2026-12-29`; `identity-before/after` con `head` y `dirtyDiffHash` de pipe idénticos `66bf849829063c106bddca15873f2a29b31729fc`).
- **Gobernanza:** `activationAllowed=false`; AUTO/PAPER/LIVE OFF; Gate 0 PIT `BLOCKED` (`t0=2026-11-02`); Ruta B `NO AUTORIZADA`; Ola 2 `NO AUTORIZADA`; dinero virtual. La matriz derivada se emite inicialmente con **`closureApplied=false`** en todos los requisitos; la aplicación de cierres se decide en `validation_campaigns/auto-wave1-cierre-2026-12-29/` tras verificador independiente.

## 1. Ejecuciones y resultados

| Suite | Comando | Resultado | Evidencia |
| --- | --- | --- | --- |
| Python focalizado Ola 1 | `powershell -File validation_campaigns/auto-rebaseline-2026-12-29/run-ola1-focused.ps1` (runner aislado `scripts/run-python-tests-isolated.mjs`, JUnit) | **435 passed, 0 skipped, 0 failed, 12 warnings**, exit 0, suite 49.06 s | `logs/ola1-focused.out.log`, `logs/ola1-focused.err.log`, `artifacts/ola1-focused-junit.xml`, `artifacts/ola1-focused-meta.json`. Base efímera `bolsa_v1_test_my8ppmlc_df88d0` eliminada; `bolsa_v1 máximo observado=0`. |
| Identidad PG A-01 | `python validation_campaigns/auto-rebaseline-2026-12-29/run_identity_pg_audit.py` | **7 passed, 0 skipped**, exit 0, 8.63 s | `logs/identity-pg-audit.out.log`, `artifacts/identity-pg-audit-meta.json`; base `bolsa_v1_audit_rebase_74389c39aa` (`AUTO_AUDIT_PG_REQUIRED=1`) eliminada (`droppedDatabase=true`). |
| 4 CLIs de auditoría (fixture) | `python apps/api-python/scripts/auto_{data_integrity,identity,lookahead,indicator}_audit.py` | 4/4 exit 0, `report.overall=PASS`, `schemaVersion=auto-audit-v1-envelope`, `notMeasured=[]` | `artifacts/cli_auto_*_audit.json`; hashes `evidenceHash` en `artifacts/ola1-focused-meta.json`. |
| Adversaria CLIs `--write` | `... --write` | 4/4 exit 2, `report.overall=FAIL` | `artifacts/adversarial_cli_auto_*_write.json`, `logs/adversarial_cli_*_write.err.log`. |
| Web data quality | `powershell -File validation_campaigns/auto-rebaseline-2026-12-29/run-web-data-quality.ps1` | web **70 passed, 0 failed**, shared **9 passed, 0 failed**, exit 0 | `artifacts/web-data-quality-vitest.json`, `artifacts/shared-decision-explain-view-vitest.json`, `artifacts/web-data-quality-meta.json`. |
| Generador manifiestos calendario (auxiliar) | `python scripts/generate_market_calendar_manifests.py --check` | `NOT_RUN_ENV`: exit 1 por `ModuleNotFoundError: No module named 'exchange_calendars'` | `logs/market-calendar-manifests-check.out.log` / `.err.log`; **no se trata como PASS**; validación A-07 cubierta por 48 tests pytest de calendario/manifiestos/digests/DST. |

**Resumen Ola 1:** 435 tests Python focalizados (27 módulos), 7 PG audit A-01, 70 web + 9 shared Vitest, 4 CLIs PASS + 4 rechazos adversariales `--write`. Los dos `pnpm test:py` completos (8490 passed/14 skipped cada uno) en `auto-p0-cierre-2026-12-29` confirman la base global.

## 2. Matriz derivada

Ver `matriz-derivada-ola1.md` y `checks/matriz-derivada-ola1.json`. Histórica intacta: `0/65`; no se modifica. Emitida inicialmente con `closureApplied=false`; tras el dictamen independiente de `auto-wave1-cierre-2026-12-29/`, se aplicó `closureApplied=true` solo a **A-02, A-07 y A-09** (3/7). `wave1ClosureApplied=false`: Ola 1 no cerrada globalmente; A-01/A-03/A-05/A-10 abiertos por Gate 0 y dependencias PIT reales; A-04/A-06/A-08 bloqueados por Gate 0. `p0Certified=false`.

## 3. Archivos

- `run-ola1-focused.ps1`, `run_identity_pg_audit.py`, `run-web-data-quality.ps1`: scripts reproducibles.
- `logs/`, `artifacts/`: salidas completas, JSON, JUnit y metadatos.
- `hashes.sha256`: SHA-256 de todos los archivos de la campaña (excepto el propio archivo).
- `manifest.json`: manifiesto.
- Verificación: `validation_campaigns/auto-wave1-cierre-2026-12-29/verify_evidence.py` y `verificacion-independiente.md`.
