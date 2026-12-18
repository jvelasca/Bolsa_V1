# Verificación local independiente — coherencia de H-A01-ISO-02 y su evidencia

- **Fecha:** 2026-12-17
- **Naturaleza:** informe documental de verificación local, estrictamente de solo lectura, realizado con tres subagentes de exploración sobre el repositorio local. No modifica código, campañas, manifiestos, hashes, ramas, PR ni gobernanza.
- **Objeto verificado:** consistencia local de la cadena código → evidencia → manifiestos → artefactos CLI → registros CI para `H-A01-ISO-02` sobre `1a4248c3`, y contraste con el dictamen vigente.
- **Resultado global:** **coherente con el dictamen; sin discrepancias sustantivas**. La verificación refuerza la trazabilidad local, pero no amplía el alcance del dictamen ni sustituye la repetición de pruebas.

> Este informe **no es un dictamen de cierre**. No cierra `H-A01-ISO-01`, `H-A01-ISO-02` ni `A-01` en la matriz maestra, y no cambia la gobernanza.

---

## 1. Alcance y método

El sujeto de la comprobación fue el estado versionado de la rama `feat/dia-d-por-valor-simulador` en el commit de evidencia `1d0a8892650b3568318aecd4de9f04497a5d7f49` (`1d0a8892`), hijo directo del commit de código `1a4248c36d90c3ea98477490cc9ab7bd55cf8e68` (`1a4248c3`).

La verificación se limitó a comandos de lectura: `git status`, `git log`, `git show`, `git diff`, `git rev-parse`, `git rev-list`, `gh pr view 132` en lectura, `Get-ChildItem`, `Get-Content`, `Get-FileHash -Algorithm SHA256`, `ConvertFrom-Json`, `Select-String` y comparaciones de texto/bytes.

No se ejecutaron `pytest`, `mypy`, `ruff`, `import-linter`, migraciones, scripts operativos ni CI. No se hizo `git fetch` ni se consultó la API de GitHub para contrastar los registros CI.

---

## 2. Resultados de la verificación

| Comprobación | Resultado real | Evidencia contrastada |
| --- | --- | --- |
| Árbol Git limpio | **Coincide** | En el momento previo a la redacción de este informe, `git status --porcelain=v1 --untracked-files=all` devolvía 0 líneas; `git diff --stat` y `git diff --cached --stat` vacíos. |
| Rama y relación con `origin` | **Coincide con matiz** | Rama `feat/dia-d-por-valor-simulador`; `HEAD` y la referencia local `origin/feat/dia-d-por-valor-simulador` apuntan a `1d0a8892650b3568318aecd4de9f04497a5d7f49`; `git rev-list --left-right --count @{u}...HEAD` = `0 0`. No se hizo `fetch`: la relación es contra la referencia local. |
| Relación entre commits | **Coincide** | `1a4248c3` tiene padre `ad5fb80722f62ff93f091b9eb63957dd7eefb62f`; `1d0a8892` tiene padre `1a4248c36d90c3ea98477490cc9ab7bd55cf8e68`. |
| Diff del código auditado (`1a4248c3`) | **Coincide** | 2 ficheros, **+100 / -5**: `packages/py/infrastructure/src/bolsa_infrastructure/database/audit_pg.py` (+11/-5) y `apps/api-python/tests/test_auto_identity_audit_db_snapshot.py` (+89/-0). |
| Diff del commit de evidencia (`1d0a8892`) | **Coincide** | **24 ficheros nuevos**, 1117 inserciones, 0 borrados; sin `.py`, `.ts` ni ficheros fuente: 2 documentos en `docs/engineering/`, 1 `dictamen.md`, 1 `hashes.sha256`, 1 `checks/REQ-A-01-H-ISO-02.json`, 7 JSON en `artifacts/` (5 CLI + 2 CI) y 12 logs en `logs/`. |
| Manifiestos de 10 campañas | **Coincide: 311/311** | Recuento de entradas de `validation_campaigns/*/hashes.sha256`: 4 + 80 + 81 + 37 + 17 + 21 + 9 + 18 + 19 + 25 = **311**. Todos los SHA-256 recalculados con `Get-FileHash`: **311 OK, 0 fallos**. Matiz: `auto-gap-2026-12-16/hashes.sha256` usa rutas relativas a la raíz del repositorio; se verificó desde la raíz. Las otras 9 usan rutas relativas a su campaña. |
| Manifiestos adicionales `auto-rev` | **Coincide: 159/159** | `auto-rev-2026-12-16-001/evidence-manifest.json` (`fileCount=79`) y `auto-rev-2026-12-16-002/evidence-manifest.json` (`fileCount=80`): 79 + 80 = **159** entradas. Verificados SHA-256 y `bytes` de cada fichero: **159 OK, 0 fallos**. |
| Evidencia `H-A01-ISO-02` | **Coincide: 21/21 y 19/19, con matiz de recuento** | `validation_campaigns/auto-wave1-a01-h-iso-02-2026-12-17/hashes.sha256` contiene **21** entradas y las **21** verifican. El array `evidence` de `checks/REQ-A-01-H-ISO-02.json` tiene **19** elementos (12 logs + 7 JSON: 5 CLI + 2 CI) y los 19 verifican. La carpeta contiene **22** ficheros: 19 evidencias + `dictamen.md` + `checks/REQ-A-01-H-ISO-02.json` están en `hashes.sha256`; el 22.º es el propio `hashes.sha256`. |
| Artefactos CLI reproducibles | **Coincide: 5/5** | 5 JSON y 5 logs; el texto JSON de cada log es idéntico al artefacto correspondiente. Los 5 declaran `report.code.sha=1a4248c36d90c3ea98477490cc9ab7bd55cf8e68`, `dirty=false` y `overall=FAIL`. Run 1 y run 2 tienen `report` idéntico y mismo `evidenceHash` (`sha256:b83fb994...`), difiriendo solo en `generatedAtUtc`. `issues` de runs base: `identity_catalog_empty` y `identity_layer_unavailable:bindings`. Rechazos: `audit_pg_url_invalid`, `audit_pg_database_not_allowed: bolsa_v1_audit_a01` y `audit_pg_database_not_allowed:bolsa_v1_audit_a01%20`. |
| ¿`overall=FAIL` contradice el PASS técnico de `H-A01-ISO-02`? | **No contradice** | El `FAIL` es el comportamiento fail-closed esperado sobre la base aislada vacía (catálogo vacío y capa `bindings` no disponible); los rechazos de URL demuestran la validación. El PASS técnico de `H-A01-ISO-02` se refiere a la corrección y a sus pruebas/CI, no a un PASS de `A-01`. |
| Artefactos CI | **Coincide: 2/2** | `ci_python_run_50018073857.json`: workflow `Python CI`, `databaseId=50018073857`, `headSha=1a4248c3...`, `status=completed`, `conclusion=success`, 6/6 jobs en `success` (`quality`, `a01-audit-pg`, `auto-v2-durable-pg`, `grammar-discovery-pg`, `lifecycle-pg`, `paper-forward-pg`). `ci_fase2_run_50018074016.json`: workflow `Fase 2 scientific`, `databaseId=50018074016`, mismo `headSha`, `completed/success`, job `fase2-battery` en `success`. |
| `dictamen.md` y `checks/REQ-A-01-H-ISO-02.json` | **Coincide** | Registran `H-A01-ISO-02` con PASS técnico provisional sobre `1a4248c3`, `A-01` sin cierre formal, `closureApplied=false` y gobernanza sin cambios. |
| PR #132 (consulta de solo lectura) | **No aprobada** | `gh pr view 132`: estado `OPEN`, `isDraft=false`, rama head `feat/dia-d-por-valor-simulador-funcional`, `headRefOid=41532bd1d48a99bd4ac3d5a82ebadc8826f12094`, `reviewDecision` vacío y `reviews: []` (sin revisión aprobada). Los checks del head figuran en `SUCCESS`. Su head no es la rama local actual. |

---

## 3. Matices detectados

No se identificó ninguna discrepancia sustantiva. Los siguientes matices deben conservarse para no ampliar el alcance de lo verificado:

1. **«19 ficheros» de la campaña `H-A01-ISO-02`** se refiere a las 19 evidencias enumeradas en `checks/REQ-A-01-H-ISO-02.json`, no al total de ficheros de la carpeta (22). Los 21 ficheros hasheados son las 19 evidencias + `dictamen.md` + `checks/REQ-A-01-H-ISO-02.json`.
2. **`auto-gap-2026-12-16/hashes.sha256`** usa rutas relativas a la raíz del repositorio. Un verificador que ejecute `sha256sum -c` dentro de la carpeta de la campaña reportaría 4 entradas no encontradas; verificadas desde la raíz son 4/4 OK.
3. **Logs CLI:** el contenido del log es exactamente el JSON de salida (UTF-16LE), no captura por sí solo el código de salida del proceso. El `exitCode=2` consta en el REQ y en el dictamen, no es verificable desde el log aislado.
4. **JSON de CI:** son resúmenes UTF-16LE con BOM (Git los muestra como binarios) y se parsean correctamente. No se contrastaron con la API de GitHub ni con `gh run view`; la única consulta `gh` fue `gh pr view 132` en lectura.
5. **Relación con `origin`:** se comprobó contra la referencia local `origin/feat/dia-d-por-valor-simulador`, sin `fetch`.

---

## 4. Distinciones que se mantienen

### 4.1 Un `overall=FAIL` fail-closed no es un PASS de `A-01`

Los cinco artefactos CLI de la campaña terminan en `overall=FAIL`. En las ejecuciones base se debe a `identity_catalog_empty` (catálogo vacío en la base aislada) e `identity_layer_unavailable:bindings` (no existe fuente durable de bindings en el esquema actual, por lo que la capa se declara no medida y falla cerrada). En los otros tres casos, el `FAIL` proviene del rechazo de URLs inválidas antes de crear el engine.

Este resultado **no contradice** el PASS técnico de `H-A01-ISO-02`: demuestra que el mecanismo sigue rechazando correctamente configuraciones inválidas y bases sin identidad medida. **No debe interpretarse como PASS del requisito `A-01`**.

### 4.2 Integridad no equivale a repetir las pruebas

Los hashes acreditan que los ficheros versionados coinciden con sus manifiestos; la coherencia cruzada acredita la correspondencia entre artefactos, logs, REQ y dictamen. Esta verificación **no acredita una nueva ejecución** de `pytest`, `mypy`, `ruff`, `import-linter` ni CI, ni el recálculo independiente del algoritmo `evidenceHash` de la aplicación. Los resultados de tests y los `success` de CI son coincidentes con lo registrado, no re-ejecutados.

---

## 5. Límites explícitos

- No se repitieron `pytest`, `mypy`, `ruff`, `import-linter`, migraciones ni CI.
- No se recalculó criptográficamente el `evidenceHash` de los artefactos CLI con el algoritmo de `apps/api-python/scripts/_auto_audit_common.py`; solo se comprobó que el valor declarado es idéntico entre JSON, logs, REQ y documentos.
- No se verificó criptográficamente el `contentFingerprint` de los manifiestos `auto-rev`; se verificaron los SHA-256 y tamaños de sus 159 entradas.
- No se hizo `fetch` ni se consultó GitHub para contrastar los JSON de CI.
- No se verificó la realización efectiva de la auditoría independiente descrita en `docs/engineering/auditoria-independiente-a01-h-iso-02-1a4248c3-2026-12-17.md`; solo se leyó el documento local.
- No se verificó la ejecución de la auditoría adversarial independiente de `H-A01-ISO-01`; sigue pendiente.
- No se acredita el cierre formal de `A-01`, la superación de Gate 0 ni autorización de activación alguna.

---

## 6. Estado que se conserva

- `H-A01-ISO-02`: PASS técnico provisional respaldado por la evidencia comunicada y la consistencia local.
- `A-01`: sin cierre formal.
- Matriz maestra: `0/65`.
- Gate 0 PIT histórico: `BLOCKED`.
- PR #132: no aprobada.
- Ruta B: no autorizada.
- AUTO/PAPER: no autorizados.
- Workers: `OFF`.
- Dinero real: no autorizado.
- Decisión de activación: **NO AUTORIZADA**.

## 7. Conclusión

No se identifica ninguna discrepancia local que obligue a corregir el dictamen anterior. La verificación refuerza su trazabilidad local, pero no amplía su alcance ni modifica la gobernanza. Este informe no sustituye una inspección independiente del repositorio ni una nueva ejecución de pruebas o CI.
