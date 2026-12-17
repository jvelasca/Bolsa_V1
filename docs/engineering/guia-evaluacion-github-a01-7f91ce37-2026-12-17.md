# Guía de evaluación desde GitHub — evidencia `overall=PASS` de A-01 sobre `7f91ce37`

- **Fecha:** 2026-12-17
- **Repo:** [`jvelasca/Bolsa_V1`](https://github.com/jvelasca/Bolsa_V1) (público) · **Rama:** `feat/dia-d-por-valor-simulador` (**no** `main`) · **Base `main`:** `04796120dc9148faea3963c9b0f295ce0d3a6d8b`
- **Commit de código y pruebas:** `7f91ce37061f4d1d2a63792403cf918419e27002` (`7f91ce37`), padre `9189b09fa2134e4b2ad164097c44b6b016588212` (`9189b09f`).
- **Commit de evidencia:** `9c50942d39a0f6b5860812e6fbd7df80627d3d85` (`9c50942d`), hijo directo de `7f91ce37`; solo añade documentación y la campaña `validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/`, sin cambios de código ni de pruebas.
- **Esta guía:** se publica por primera vez en el commit documental `5b24d7a9331d591788facb57c8ad69a6104353bd` (`5b24d7a9`), hijo directo de `9c50942d`, que solo añade este fichero. Enlace estable: [guía en la rama `feat/dia-d-por-valor-simulador`](https://github.com/jvelasca/Bolsa_V1/blob/feat/dia-d-por-valor-simulador/docs/engineering/guia-evaluacion-github-a01-7f91ce37-2026-12-17.md).
- **Naturaleza:** documento de **entrada y orientación** para revisar desde GitHub, sin credenciales, la evidencia ya publicada en `9c50942d`. **No es un dictamen**, no re-ejecuta pruebas ni CI, no cierra `A-01`, no modifica la matriz maestra, no altera la campaña ni sus hashes y no cambia la gobernanza.
- **Estado:** `PASS técnico` local reproducible sobre `7f91ce37`, coherente con el dictamen independiente comunicado sobre código y CI; **`A-01` NO CERRADO**; matriz maestra `0/65`; Gate 0 `BLOCKED`; PR #132 sin cambios; activación AUTO/PAPER no autorizada; dinero real no autorizado.

> Los enlaces de este documento están fijados al SHA completo del commit de evidencia (`9c50942d...`), no a la rama, para que sigan siendo inmutables aunque la rama avance. Esta guía no forma parte de la campaña ni del manifiesto `hashes.sha256` (20 entradas), que permanece intacto.

---

## 1. Ruta rápida de solo lectura

```bash
git clone --branch feat/dia-d-por-valor-simulador https://github.com/jvelasca/Bolsa_V1.git
cd Bolsa_V1
git checkout --detach 9c50942d39a0f6b5860812e6fbd7df80627d3d85
git rev-parse HEAD                                  # 9c50942d... (commit de evidencia declarado, no HEAD de la rama)
git log --oneline -3                                # 9c50942d -> 7f91ce37 -> 9189b09f
git diff --stat 7f91ce37 9c50942d                   # solo audit-pack + campaña (22 ficheros nuevos)
git diff --stat 9189b09f 7f91ce37                   # 32 ficheros, +449 / -35
cd validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17
sha256sum -c hashes.sha256                          # 20/20 OK
```

En Windows sin `sha256sum` (PowerShell, desde la carpeta de la campaña):

```powershell
$ok = 0; $bad = 0
Get-Content hashes.sha256 | ForEach-Object {
  $h, $f = $_ -split '\s+\*?', 2
  if ((Test-Path $f) -and ((Get-FileHash $f -Algorithm SHA256).Hash.ToLower() -eq $h)) { $ok++ }
  else { $bad++; Write-Output "FALLO $f" }
}
"OK=$ok BAD=$bad"   # OK=20 BAD=0
```

---

## 2. Permalinks de la evidencia publicada

Todos los enlaces usan `9c50942d39a0f6b5860812e6fbd7df80627d3d85` como ref.

### 2.1 Commits y diffs

| Elemento | Enlace |
| --- | --- |
| Commit de código `7f91ce37` | [commit `7f91ce37`](https://github.com/jvelasca/Bolsa_V1/commit/7f91ce37061f4d1d2a63792403cf918419e27002) |
| Commit de evidencia `9c50942d` | [commit `9c50942d`](https://github.com/jvelasca/Bolsa_V1/commit/9c50942d39a0f6b5860812e6fbd7df80627d3d85) |
| Diff de código `9189b09f..7f91ce37` | [compare `9189b09f...7f91ce37`](https://github.com/jvelasca/Bolsa_V1/compare/9189b09fa2134e4b2ad164097c44b6b016588212...7f91ce37061f4d1d2a63792403cf918419e27002) |
| Diff documental `7f91ce37..9c50942d` | [compare `7f91ce37...9c50942d`](https://github.com/jvelasca/Bolsa_V1/compare/7f91ce37061f4d1d2a63792403cf918419e27002...9c50942d39a0f6b5860812e6fbd7df80627d3d85) |

### 2.2 Documentos y ficha de registro

| Fichero | Enlace |
| --- | --- |
| Audit-pack | [`docs/engineering/audit-pack-a01-7f91ce37-2026-12-17.md`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/docs/engineering/audit-pack-a01-7f91ce37-2026-12-17.md) |
| Dictamen de campaña | [`dictamen.md`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/dictamen.md) |
| Ficha de registro | [`checks/REQ-A-01-OVERALL-PASS-7F91CE37.json`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/checks/REQ-A-01-OVERALL-PASS-7F91CE37.json) |
| Manifiesto de integridad | [`hashes.sha256`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/hashes.sha256) |
| Campaña (árbol en GitHub) | [directorio de campaña](https://github.com/jvelasca/Bolsa_V1/tree/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17) |

### 2.3 Artefactos CLI y de base de datos

| Fichero | Enlace |
| --- | --- |
| Run 1 (`overall=PASS`) | [`artifacts/auto_identity_audit.db.json`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/artifacts/auto_identity_audit.db.json) |
| Run 2 (reproducibilidad) | [`artifacts/auto_identity_audit.db.run2.json`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/artifacts/auto_identity_audit.db.run2.json) |
| Resumen de siembra sintética | [`artifacts/a01_seed_summary.json`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/artifacts/a01_seed_summary.json) |
| Resumen de limpieza | [`artifacts/a01_cleanup_summary.json`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/artifacts/a01_cleanup_summary.json) |

### 2.4 Logs (14)

| Log | Enlace | Log | Enlace |
| --- | --- | --- | --- |
| Worktree limpio | [`A01_clean_worktree.log`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/logs/A01_clean_worktree.log) | CLI run 1 | [`A01_auto_identity_audit_db_cli.log`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/logs/A01_auto_identity_audit_db_cli.log) |
| CLI run 2 | [`A01_auto_identity_audit_db_cli_run2.log`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/logs/A01_auto_identity_audit_db_cli_run2.log) | Verificación de artefactos | [`A01_evidence_verification.log`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/logs/A01_evidence_verification.log) |
| Pre-clean sintético | [`A01_db_preclean.log`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/logs/A01_db_preclean.log) | Snapshot DB | [`A01_db_snapshot.log`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/logs/A01_db_snapshot.log) |
| Suite A-01 (5 ficheros) | [`A01_full_suite.log`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/logs/A01_full_suite.log) | PG aislado | [`A01_pg_isolated.log`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/logs/A01_pg_isolated.log) |
| App identidad | [`A01_application_identity.log`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/logs/A01_application_identity.log) | Contrato de esquema y head | [`A01_schema_contract.log`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/logs/A01_schema_contract.log) |
| Schema drift gate PG | [`A01_schema_drift_gate.log`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/logs/A01_schema_drift_gate.log) | Ruff | [`ruff.log`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/logs/ruff.log) |
| Import-linter | [`import_linter.log`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/logs/import_linter.log) | Mypy local | [`mypy.log`](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/logs/mypy.log) |

### 2.5 CI remoto sobre el SHA de código `7f91ce37`

| Workflow | Ejecución | Resultado |
| --- | --- | --- |
| Python CI | [`50053395520`](https://github.com/jvelasca/Bolsa_V1/actions/runs/50053395520) | `SUCCESS` (`quality`: Ruff, Import-linter, Mypy, Pytest; `a01-audit-pg`, `auto-v2-durable-pg`, `lifecycle-pg`, `grammar-discovery-pg`, `paper-forward-pg`) |
| Frontend CI | [`50053395511`](https://github.com/jvelasca/Bolsa_V1/actions/runs/50053395511) | `SUCCESS` (typecheck, lint, contratos, tests y build) |
| Fase 2 scientific | [`50053395505`](https://github.com/jvelasca/Bolsa_V1/actions/runs/50053395505) | `SUCCESS` (`fase2-battery`) |
| Optimize lab | [`50053395828`](https://github.com/jvelasca/Bolsa_V1/actions/runs/50053395828) | `SUCCESS` (batería y contrato DTO) |

Nota: sobre `9c50942d` no hay ejecuciones de CI (`0` runs). Los workflows tienen filtro de `paths` y el commit de evidencia solo añade documentación y campaña; la ausencia de runs en el commit documental no es un fallo de CI. El CI relevante es el del commit de código `7f91ce37`.

---

## 3. Contraste de la valoración comunicada con evidencia comprobable en GitHub

| Punto valorado | Qué comprobar en GitHub | Evidencia esperada |
| --- | --- | --- |
| Trazabilidad | `git log --format=%P -1 9c50942d` y `git diff --name-only 7f91ce37 9c50942d` | `9c50942d` tiene padre único `7f91ce37`; el diff añade solo `docs/engineering/audit-pack-a01-7f91ce37-2026-12-17.md` y 21 ficheros de la campaña; cero `.py`/`.ts` |
| Reproducibilidad | Comparar `artifacts/auto_identity_audit.db.json` y `artifacts/auto_identity_audit.db.run2.json`; y `logs/A01_evidence_verification.log` | `report` idéntico en ambos; solo cambia `generatedAtUtc` (envelope); mismo `evidenceHash` `sha256:edd3b8ea7a3b2e66eabd71dc76798f01c26f56c78aee51656934c999e053af00`; `report.code.sha=7f91ce37061f4d1d2a63792403cf918419e27002`; `report.code.dirty=false` en ambos |
| Cobertura de 14 capas y bindings | `report.checks` de `AUTO-ID-02` en el artefacto CLI | `layerCounts` con 14 capas a `2` cada una, incluida `bindings: 2`; `issues: []`; `notMeasured: []`; `overall: "PASS"`; `AUTO-ID-01/02/03: PASS` |
| Integridad de campaña | `sha256sum -c hashes.sha256` (o bloque PowerShell §1) | 20/20 entradas correctas; el manifiesto excluye solo `hashes.sha256` |
| Aislamiento y precondición de limpieza | `artifacts/a01_cleanup_summary.json`, `artifacts/a01_seed_summary.json` y `logs/A01_db_preclean.log` | Base `bolsa_v1_audit_a01` (no `bolsa_v1`), Alembic `081_a01_bindings_backfill`; siembra `evid7f91ce37` a `token=2`/`total=2`; limpieza `token=0`/`total=0` en las 15 tablas; el pre-clean eliminó solo 4 + 4 filas sintéticas huérfanas de `auto_exit_orders` (`inst-idch-*`/`inst-idchp-*`) antes de la siembra, documentado como precondición |
| Mypy | `logs/mypy.log` y run `50053395520` job `quality` | Local `NOT_RUN` (exit 1, `DLL load failed while importing mypy` por directiva de Control de aplicaciones en Windows); compensado por el job remoto `quality` en `success` sobre `7f91ce37` |
| Límites y gobernanza | `dictamen.md`, `checks/REQ-A-01-OVERALL-PASS-7F91CE37.json` y este documento | `A-01 NO CERRADO`, `closureApplied=false`, matriz `0/65`, Gate 0 `BLOCKED`, PR #132 sin cambios (`41532bd1`, otra rama), AUTO/PAPER no autorizado, dinero real no autorizado; evidencia sobre cadena sintética, no datos históricos reales |

---

## 4. Comandos de comprobación de artefactos (sin credenciales)

Desde la raíz del clon (bash; en Windows usar PowerShell o Git Bash):

```bash
git rev-parse 9c50942d^                 # 7f91ce37061f4d1d2a63792403cf918419e27002
git rev-parse --short 9c50942d^          # 7f91ce37
git show --format= --name-only 9c50942d | grep -E '\.(py|ts|tsx|js)$'   # sin salida esperada
git diff --stat 9189b09f 7f91ce37        # 32 files changed, 449 insertions(+), 35 deletions(-)

python - <<'PY'
import json, pathlib
camp = pathlib.Path("validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17")
r1 = json.loads((camp / "artifacts/auto_identity_audit.db.json").read_text())
r2 = json.loads((camp / "artifacts/auto_identity_audit.db.run2.json").read_text())
rep = r1["report"]
print("overall:", rep["overall"], "| issues:", rep["issues"], "| notMeasured:", rep["notMeasured"])
print("code:", rep["code"])
print("layers:", len(rep["checks"][1]["evidence"]["layerCounts"]), rep["checks"][1]["evidence"]["layerCounts"])
print("evidenceHash igual:", r1["evidenceHash"] == r2["evidenceHash"], r1["evidenceHash"])
print("report igual:", r1["report"] == r2["report"],
      "| generatedAtUtc distinto:", r1["generatedAtUtc"] != r2["generatedAtUtc"])
PY
```

Resultado esperado: `overall: PASS`, `issues: []`, `notMeasured: []`, `code.sha=7f91ce37061f4d1d2a63792403cf918419e27002`, `dirty=False`, 14 capas con `bindings: 2`, y la línea `evidenceHash igual: True sha256:edd3b8ea...` con `report igual: True | generatedAtUtc distinto: True`.

---

## 5. Alcance, aclaraciones y material no publicado

- Esta guía **no re-ejecuta** pruebas, linters ni CI. Las instrucciones para reproducir localmente (PostgreSQL 16, base dedicada `bolsa_v1_audit_a01`, migraciones a `head` `081_a01_bindings_backfill`, suites y CLI) están en el audit-pack §3.6.
- La evidencia CLI se generó en un worktree detached limpio en `7f91ce37` (`dirty=false`), con salidas y logs fuera del árbol rastreado; el log `logs/A01_clean_worktree.log` registra el estado limpio previo y posterior.
- El CI remoto de la tabla §2.5 fue observado en GitHub sobre `7f91ce37`; desde esta campaña local no se re-ejecutó. Los resultados de CI se pueden contrastar directamente en los enlaces de Actions.
- La guía **no** se incluye en `validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/` ni en `hashes.sha256`, para no alterar el manifiesto de 20 hashes ya publicado en `9c50942d`.
- Quedan **fuera de GitHub** cinco documentos locales sin rastrear en `docs/engineering/` (auditoría adversarial acumulada `H-A01-ISO-01`/`H-A01-ISO-02`, ficha de cierre en borrador, nota de estado de Gate 0, verificación local independiente `H-A01-ISO-02` y audit-pack acumulado `H-A01-ISO-01`). No forman parte de esta evidencia ni se publican en este acto.
- Siguen pendientes, como no bloqueantes según la auditoría independiente, los dos tests de endurecimiento señalados en el audit-pack §2.4 (fallo atómico del binding y `downgrade` de la migración `081`).
- Gobernanza sin cambios: `A-01` NO CERRADO, matriz maestra `0/65`, Gate 0 `BLOCKED`, PR #132 no modificada, Ruta B no autorizada, AUTO/PAPER no autorizado, workers `OFF`, dinero real no autorizado, activación **NO AUTORIZADA**.

---

## 6. Mensaje listo para enviar al auditor independiente

> Se ha publicado la evidencia local regenerada `overall=PASS` de `A-01` sobre el commit de código `7f91ce37`, en el commit documental `9c50942d` (hijo directo de `7f91ce37`, sin cambios de código ni de pruebas) de la rama `feat/dia-d-por-valor-simulador` de `jvelasca/Bolsa_V1`.
>
> Punto de entrada (solo lectura, sin credenciales): [`docs/engineering/guia-evaluacion-github-a01-7f91ce37-2026-12-17.md`](https://github.com/jvelasca/Bolsa_V1/blob/feat/dia-d-por-valor-simulador/docs/engineering/guia-evaluacion-github-a01-7f91ce37-2026-12-17.md) en la rama `feat/dia-d-por-valor-simulador` (publicada por primera vez en el commit documental `5b24d7a9`, hijo directo de `9c50942d`), con permalinks a todos los artefactos y logs de la campaña fijados al SHA `9c50942d39a0f6b5860812e6fbd7df80627d3d85`.
>
> Qué puede verificar directamente desde GitHub:
> - **Trazabilidad:** `9c50942d` es hijo directo de `7f91ce37` y su diff solo añade documentación y la campaña `validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/` ([diff documental](https://github.com/jvelasca/Bolsa_V1/compare/7f91ce37061f4d1d2a63792403cf918419e27002...9c50942d39a0f6b5860812e6fbd7df80627d3d85)).
> - **Integridad:** `hashes.sha256` con 20/20 entradas verificables con `sha256sum -c` o PowerShell ([manifiesto](https://github.com/jvelasca/Bolsa_V1/blob/9c50942d39a0f6b5860812e6fbd7df80627d3d85/validation_campaigns/auto-wave1-a01-overall-pass-7f91ce37-2026-12-17/hashes.sha256)).
> - **Reproducibilidad:** `artifacts/auto_identity_audit.db.json` y `artifacts/auto_identity_audit.db.run2.json` con `overall=PASS`, `code.sha=7f91ce37...`, `dirty=false`, `evidenceHash=sha256:edd3b8ea...` idéntico y `report` idéntico (solo cambia `generatedAtUtc` del envelope).
> - **Cobertura:** 14 capas medidas (2 filas cada una, `bindings=2`), `issues=[]`, `notMeasured=[]`, `AUTO-ID-01/02/03=PASS`.
> - **Aislamiento:** base aislada `bolsa_v1_audit_a01`, siembra y limpieza del token `evid7f91ce37` a `token=0`/`total=0`; `logs/A01_db_preclean.log` documenta como precondición la eliminación de 4 + 4 filas sintéticas huérfanas de `auto_exit_orders` antes de la siembra.
> - **Mypy:** `NOT_RUN` local por directiva de Control de aplicaciones en Windows (`logs/mypy.log`), compensado por el job remoto `quality` en `success` del run [50053395520](https://github.com/jvelasca/Bolsa_V1/actions/runs/50053395520) sobre `7f91ce37`; los otros tres workflows sobre `7f91ce37` también están en `success`. Sobre `9c50942d` no hay runs porque los workflows filtran por rutas y el commit es solo documental.
>
> Alcance declarado: la evidencia es sobre una cadena sintética sembrada y posteriormente limpiada; no demuestra por sí sola la cobertura de datos históricos reales. Este acto no cierra `A-01` ni modifica la matriz (`0/65`), Gate 0 (`BLOCKED`), PR #132, ni la gobernanza de activación.
