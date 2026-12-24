# Inventario pre-sello — `v2.88.253-beta` — 2026-12-24

Estado real del árbol de trabajo antes del bump, del expediente y de los
commits del sello. Conserva la trazabilidad completa que el commit o el tag,
por sí solos, no pueden aportar sobre cambios sin commitear.

## Identidad

- Fecha de captura: `2026-12-24 09:21:02 +01:00`.
- Rama: `feat/dia-d-por-valor-simulador`.
- HEAD base: `c85ff9a13b570d5500d2d59abe22d01a142d47f4` (también commit
  apuntado por el tag anotado `v2.88.252-beta`).
- `git status --porcelain=v1 -uall`: **380 entradas** (61 ficheros `M` y
  319 ficheros `??`).

## Ficheros del inventario

| Fichero | Contenido |
| --- | --- |
| [`inventario-pre-sello.git-status.txt`](./inventario-pre-sello.git-status.txt) | Salida literal de `git -c core.quotepath=false status --porcelain=v1 -uall`. |
| [`inventario-pre-sello.sha256.txt`](./inventario-pre-sello.sha256.txt) | SHA-256 de los 380 ficheros modificados o no rastreados. |
| [`inventario-pre-sello.clasificacion.tsv`](./inventario-pre-sello.clasificacion.tsv) | Estado Git, SHA-256, ruta y destino (`incluido-sello`, `excluido-png`, `excluido-borrador`). |

## Clasificación

| Destino | Ficheros | Tratamiento |
| --- | --- | --- |
| `incluido-sello` | 367 | Entran en el commit del sello `v2.88.253-beta`. |
| `excluido-png` | 12 | Recapturas PNG locales `06`–`11` del 2026-12-19 y seis PNG de Mercado 2026-12-21. Restauradas a los bytes publicados en `v2.88.252-beta` con `git restore --source=v2.88.252-beta --worktree`; no entran en el sello. Sus hashes locales previos quedan en el inventario. |
| `excluido-borrador` | 1 | Borrador `bbva-comentario-auditoria-externa-2026-12-21.md`, autodeclarado no publicado. Permanece como no rastreado y fuera del commit. |

También quedan fuera, por estar en `.gitignore` y no formar parte del estado
rastreable: `.env`, `apps/launcher/.venv`, logs y cachés locales. No se
publican sus bytes ni sus huellas.

## Reconstrucción

La base es `c85ff9a13b570d5500d2d59abe22d01a142d47f4`. Cada ruta
`incluido-sello` tiene su huella SHA-256 pre-sello en
`inventario-pre-sello.sha256.txt`; los 12 PNG excluidos conservan la huella de
`v2.88.252-beta` tras la restauración, y el borrador excluido figura con su
huella local en `inventario-pre-sello.clasificacion.tsv` sin incorporarse al
repositorio.

Nota de normalización: `apps/web/e2e/gp-e2e-value-dia-d-sim-graphics.spec.ts`
figuraba como `M` en la captura por diferencia solo de fin de línea CRLF; al
hacer `git add`, Git lo normalizó a LF sin cambio de contenido, por lo que no
produce diff en el commit. Su huella pre-sello queda igualmente registrada.

La captura se hizo antes de modificar `package.json`, los scripts de bump, los
documentos de estado y el expediente del sello; por eso los ficheros creados o
actualizados después en `docs/engineering/evidence/v2.88.253/`, la cabecera de
versión y el `CHANGELOG.md` no aparecen en este inventario pre-sello.
