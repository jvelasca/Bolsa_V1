# Anexo documental post-tag — `v2.88.258-beta` — 2026-12-28

**Carácter:** anexo de trazabilidad posterior al tag. Se incorpora únicamente en la rama `feat/adr-059-2-demo-empirica`; **no** forma parte del árbol inmutable de `v2.88.258-beta` ni modifica su manifiesto, su pin o su código.

**Objeto:** cerrar las dos salvedades de evidencia detectadas en la verificación independiente read-only: la cobertura del manifiesto sobre el fichero del pin y el resultado flaky del job adicional `playwright (live AUTO daily chain)`.

## Identidad verificada

| Referencia | Valor |
| --- | --- |
| Tag `v2.88.258-beta` | Objeto anotado `48590abd863791a1129df76e24655f0cfc16689f` → commit `b22dd457c3d7bcd479ca32a072d1b34002b0732d` |
| Firma del tag | Anotado, sin firma criptográfica (`verified=false`; no había clave GPG/SSH configurada) |
| Rama `feat/adr-059-2-demo-empirica` | `364f9328c01525f3b734b7c1463f28400dc866b2` (commit documental publicado; su padre es `69f65f2625bfa30e2f46d88ad5af612af0d6a2d4`). El HEAD remoto de la rama puede avanzar con commits documentales posteriores sin afectar al tag ni al manifiesto |
| `main` | `04796120dc9148faea3963c9b0f295ce0d3a6d8b` / `v2.88.247-beta`, sin cambios |

El commit `364f9328` es un commit documental publicado en la rama y su padre es `69f65f26`, también documental y un commit por delante del tag; ambos solo modifican documentos y no modifican código.

## Manifiesto SHA-256 y cobertura

- `docs/engineering/evidence/v2.88.258/02-cierre-hashes.sha256.txt` contiene **26 entradas**.
- Recálculo directo sobre los blobs del árbol del tag: **26/26 coinciden; 0 discrepancias**.
- El commit final `b22dd457` modifica `scripts/lib/window-forward.mjs`, que **no** aparece entre las 26 entradas del manifiesto.
- SHA-256 de `scripts/lib/window-forward.mjs` en el árbol del tag: `cba6f75cacab3793b55032aa25b8f5c9f7ea5ef1578b5d2bd01b66d7e5126040`.
- El propio fichero desplegable del manifiesto (`02-cierre-hashes.sha256.txt`) tampoco puede incluirse a sí mismo.

Conclusión: los 26 hashes declarados son íntegros, pero el manifiesto no acredita por sí solo la integridad de `scripts/lib/window-forward.mjs`; su hash se registra aquí fuera del manifiesto sin alterar el tag.

## Pin PAPER

| Campo | Valor en `WINDOW_CONFIG` del tag | Árbol real del tag |
| --- | --- | --- |
| `appsHash` | `8fb3cfad22efc0d8291f88a93fc97869ca919b33` | Coincide |
| `packagesHash` | `8b1a2c29c9e085cc01465fb5fa6e7531392cadeb` | Coincide |
| `commit` | `f57a7f14` | Etiqueta informativa |

El freeze efectivo compara `appsHash` y `packagesHash` (`freezeStatus` en `scripts/window-pin.mjs`); el campo `commit` es solo una etiqueta informativa y no rompe el freeze. `WINDOW_CONFIG` vive en `scripts/lib/window-forward.mjs`, fuera del árbol congelado `apps`/`packages`.

## Release tag CI

Run [`52309333159`](https://github.com/jvelasca/Bolsa_V1/actions/runs/52309333159): `completed` / `success`, intento **1**, evento `push`, rama `v2.88.258-beta`, `head_sha=b22dd457c3d7bcd479ca32a072d1b34002b0732d`.

- Los **12 jobs** de `certify.needs` terminaron en `success`: `security`, `shared`, `spine`, `frontend`, `python`, `playwright-mock`, `playwright-integrated-auto-s5`, `playwright-integrated-axe`, `lifecycle-pg`, `replay-repro`, `dr-verify` y `a7-gate`.
- `certify (aggregate + artifact)` terminó en `success`; artifact `release-tag-ci-summary` ID `18057770635` (435 bytes), con `status: GREEN` y el SHA `b22dd457...`.
- `playwright (integrated E2E, opt-in)` quedó en `skipped` por su condición declarada `github.event_name == 'workflow_dispatch' && inputs.run_e2e_integration == true`; no es un gate obligatorio.
- En el job `lifecycle-pg`, los bloques de guardias anti-skip (Golden Day 2.0, AUTO ruta REAL, DÍA-D, Crash/Recovery, concurrencia, HardKill, crash injection y multiproceso) terminaron en `success`.
- En el job `python`: Ruff `All checks passed!`, Mypy `Success: no issues found in 682 source files`, pytest offline `8109 passed, 130 skipped, 12 warnings`.

## Job adicional `playwright (live AUTO daily chain)`

Job ID `161775662199`: `completed` / `success`, pero con **1 flaky** en el log. El escenario `LIVE-02` falló inicialmente porque el job `dia_d_value_replay` observado terminó en `failed` (`e209c2119c434bcb877951a21:failed`) tras el timeout de 300000 ms; el reintento de Playwright pasó (`1 passed (5.8m)`).

- Este job **no** está en `certify.needs`; el workflow lo documenta como no-gate hasta acumular tres tags consecutivos verdes sin reintentos.
- Por tanto, su resultado verde no constituye una prueba limpia sin reintentos de extremo a extremo, aunque no invalida el `certify` verde.
- Artifact `playwright-live-auto-daily` ID `18057215610` (3.030.419 bytes).

## Determinismo del replay

El job `replay-repro` regeneró el artefacto dos veces con el mismo fixture y entorno:

- SHA-256: `E9B7376BFE885C86CA4E56C0F37D79129B1EF8ECD325F2CE043A2D1AEF7F5625`
- Tamaño: `3383461` bytes
- Veredicto del job: `VEREDICTO 2ª corrida IDÉNTICA (el runner es determinista consigo mismo)`

Es evidencia de determinismo del runner en ese entorno; no acredita mejora empírica ni rentabilidad.

## Gobernanza

Sin cambios:

- Prerregistro **NO AUTORIZADO**.
- **0 hipótesis selladas o autorizadas**.
- Hold-out **CERRADO**.
- `improvementDemonstrated=false`.
- `activationAllowed=false`.
- AUTO/PAPER/LIVE **OFF**; dinero virtual.

## Alcance

Este anexo es solo documental y posterior al tag `v2.88.258-beta`. No mueve el tag, no modifica el manifiesto ni el pin, no cambia código y no autoriza operativa real ni activación.
