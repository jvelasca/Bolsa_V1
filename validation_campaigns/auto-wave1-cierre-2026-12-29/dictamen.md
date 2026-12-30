# Dictamen de cierre condicionado — Ola 1

- **Fecha:** 2026-12-29 (UTC).
- **Árbol:** `HEAD=442c6dabe5c6f0d9961d45f14e8174d88ac99dca`, rama `feat/adr-059-2-demo-empirica`; diff canónico `sha256=e481740e5e1dbcd1876faea6d4843aa5462df4b2432cd20879b4b22b122fbad8`.
- **Decisión:** cierre parcial **3/7** en la matriz derivada (`A-02`, `A-07`, `A-09` con `closureApplied=true`; `A-01`, `A-03`, `A-05`, `A-10` con `closureApplied=false`). **Ola 1 NO se declara cerrada globalmente.** Matriz histórica intacta (`0/65`).
- **Verificador independiente:** informe `verificacion-independiente.md` y `artifacts/independent-verdict.json` emitidos por subagente adversarial independiente de IA (no afirma identidad humana ni sustituye aceptación formal de gobernanza). Dictamen: `PARTIAL_CLOSURE_CONFIRMED_WITH_CAVEATS`.

## 1. Fases ejecutadas

1. **Recuperación de artefactos originales:** `auto-recuperacion-evidencia-p0-2026-12-29/` documenta que las salidas completas originales de las dos ejecuciones de `pnpm test:py` y del smoke UI estaban **ausentes** (`recoverySufficientForCertification=false`); justifica generar evidencia nueva en campaña aparte sin tocar campañas históricas.
2. **Paquete P0/F-01 y smoke UI:** `auto-p0-cierre-2026-12-29/`:
   - Dos `pnpm test:py` consecutivos: **8490 passed, 14 skipped** cada uno, exit 0, duraciones 883.11 s y 882.21 s; bases efímeras `bolsa_v1_test_my8ogknf_1f0d6c` y `bolsa_v1_test_my8ozg6o_6429e1` eliminadas; `bolsa_v1 máximo observado=0` en ambos; `post-run-residual-databases.json` con 0 residuos.
   - Smoke UI aislado: `ok=true`, 7/7 rutas HTTP 200, 17/17 secciones de Ayuda coincidentes, `/api/health` HTTP 200 con `database.status=ok`, 0 errores de consola, 0 respuestas inesperadas (401 documentado de `/api/lifecycle/integrity` sin JWT excluido), invariantes `autoWorkerDisabled=true`, `simWorkerFlagFalse=true`, `activationAllowedFalse=true`, base scratch eliminada y 0 residuos. Intento fallido previo por `PLAYWRIGHT_BROWSERS_PATH` preservado y documentado.
   - **Veredicto P0/smoke:** PASS técnico suficiente para las fichas, con reservas documentadas (bypass `BOLSA_TEST_DB_ISOLATED=1`/CI, muestreo no vinculante de `pg_stat_activity`, limpieza en `finally` no garantizada ante terminación abrupta). **`p0Certified=false`**: la certificación/aceptación formal es acto separado y no se autopromociona.
3. **Re-baseline Ola 1:** `auto-rebaseline-2026-12-29/`:
   - 435 tests Python focalizados (27 módulos): **435 passed, 0 skipped, 0 failed**, exit 0; base efímera `bolsa_v1_test_my8ppmlc_df88d0` eliminada; `bolsa_v1 máximo observado=0`.
   - 7 tests PG de auditoría A-01: **7 passed**, exit 0, `overall=PASS`, bindings durables y fallo cerrado por binding cruzado/evidencias sin binding, base `bolsa_v1_audit_rebase_74389c39aa` eliminada (`AUTO_AUDIT_PG_REQUIRED=1`).
   - 4 CLIs (`auto_data_integrity_audit.py`, `auto_identity_audit.py`, `auto_lookahead_audit.py`, `auto_indicator_audit.py`): exit 0 `overall=PASS` con envelope determinista versionado y `notMeasured=[]`; 4 ejecuciones `--write`: exit 2 `overall=FAIL`.
   - Vitest web **70 passed** + shared **9 passed**, 0 failed.
   - Limitación de entorno: `python scripts/generate_market_calendar_manifests.py --check` falló por `ModuleNotFoundError: No module named 'exchange_calendars'` (exit 1) y **no se cuenta como PASS**; A-07 se sostiene en 48 tests pytest y los 8 manifiestos provisionados con digest verificado.
   - Matriz derivada nueva con `closureApplied=false` por defecto, después actualizada con la aplicación de este dictamen: `matriz-derivada-ola1.md` / `checks/matriz-derivada-ola1.json`.

## 2. Decisión por requisito (protocolo §3.2, seis condiciones)

| ID | 1 SHA | 2 Positiva | 3 Adversaria | 4 Evidencia hasheada | 5 Criterio/dependencias | 6 Sin activación | `closureApplied` | Condición incumplida / matiz |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | --- |
| A-01 | Sí | Sí | Sí | Sí | **No** | Sí | `false` | Gate 0 G0-PIT-10/11 `BLOCKED`; existe informe adversarial `H-A01-ISO-01` 2026-12-17 pero no cierra el requisito ni sustituye dictamen de gobernanza. `overall=PASS` y bindings durables sí demostrados localmente. |
| A-02 | Sí | Sí | Sí | Sí | Sí | Sí | **`true`** | Cierre derivado con alcance: H-04/H-08 siguen abiertos globalmente; eventos auxiliares del journal no llevan `dataQuality`; cubre decisiones de trading y su cadena journal/API/UI. |
| A-03 | Sí | Sí | Sí | Sí | **No** | Sí | `false` | Gate 0 G0-PIT-06/07/09 `BLOCKED`; evidencia local PASS en fixture, no se convierte en PASS Gate 0. |
| A-05 | Sí | Sí | Sí | Sí | **No** | Sí | `false` | Gate 0 G0-PIT-06/08/09 `BLOCKED` y A-08 FX PIT bloqueado; fallback ADV actual retirado y verificado fail-closed. |
| A-07 | Sí | Sí | Sí | Sí | Sí | Sí | **`true`** | Cierre derivado con limitación declarada: generador auxiliar `--check` sin `exchange_calendars` (NO PASS); tests DST/`inputHash` con manifiesto sintético; catálogo/digest/festivos/cierre parcial con manifiestos reales provisionados. |
| A-09 | Sí | Sí | Sí | Sí | Sí | Sí | **`true`** | Cierre derivado con el mismo matiz de alcance H-04/H-08 que A-02; cubre política/estados de calidad en decisión, API y UI. |
| A-10 | Sí | Sí | Sí | Sí | **No** | Sí | `false` | Dependencia «datos PIT para perfil real» bloqueada por Gate 0; artefactos CLI en fixture `SYNTHETIC_TECHNICAL`, no perfil real. |

- **Ola 1:** `wave1ClosureApplied=false`; estado `PARTIAL_CLOSURE_3_OF_7_NOT_GLOBALLY_CLOSED`. Cerrados en derivada: `A-02`, `A-07`, `A-09`. Abiertos: `A-01`, `A-03`, `A-05`, `A-10`.
- **Bloqueados por Gate 0 fuera de Ola 1:** `A-04`, `A-06`, `A-08` permanecen `BLOCKED`.
- **Matriz histórica:** `docs/engineering/auditoria-maestra-auto-2026-12-16.md` sin editar; cifra oficial histórica `0/65` conservada.

## 3. Invariantes y límites

- `activationAllowed=false`; AUTO/PAPER/LIVE OFF por defecto; workers no activados; dinero virtual únicamente.
- Gate 0 PIT `BLOCKED` (`t0=2026-11-02`); Ruta B `NO AUTORIZADA`; Ola 2 `NO AUTORIZADA`.
- PR #132 (`41532bd1…`) no aprobada e intacta; sin cambios de código de aplicación, `.env`, tags ni campañas históricas. Matiz observado: `.env` local contiene `DIA_D_SIM_RUN_WORKER_ENABLED=true` (worker de simulación DÍA-D), forzado a `false` en el smoke; no es autorización AUTO/PAPER/LIVE.
- El cierre de A-02/A-07/A-09 es técnico-documental y **no** autoriza activación, ni merge de PR #132, ni Ruta B, ni Ola 2, ni dinero real. La aceptación operativa y la autorización de activación son actos humanos separados.

## 4. Trazabilidad y verificación

- Fichas: `fichas/A-01.md`, `A-02.md`, `A-03.md`, `A-05.md`, `A-07.md`, `A-09.md`, `A-10.md`.
- Decisión estructurada: `checks/closure-decisions.json`.
- Evidencia: `auto-recuperacion-evidencia-p0-2026-12-29/`, `auto-p0-cierre-2026-12-29/`, `auto-rebaseline-2026-12-29/`; todas con `hashes.sha256`.
- Verificador independiente: `verificacion-independiente.md` + `artifacts/independent-verdict.json`. Observaciones corregidas por el productor tras el dictamen: `decidedAtUtc` corregido a la hora real UTC; `hashes.sha256` regenerados incluyendo el informe y el veredicto; `artifacts/verificacion-automatica.json` generado por `verify_evidence.py`. El informe independiente se conserva sin editar.
- Verificación automática: `verify_evidence.py` → `artifacts/verificacion-automatica.json`.
