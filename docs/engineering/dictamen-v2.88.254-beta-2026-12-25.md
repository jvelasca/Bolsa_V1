# Dictamen recibido — `v2.88.254-beta` — 2026-12-25

> **Naturaleza:** expediente de **entrada**. Copia el dictamen externo recibido
> el 2026-12-25 sin reescribirlo. **No** es una auditoría independiente del
> repositorio ni una certificación de la parte autora. El dictamen evalúa la
> evidencia comunicada, según declara el propio auditor.
>
> **Objeto anclado:** tag anotado `v2.88.254-beta` → commit
> `6da6897e7238004afa5985f889b4b7127640093b` · package `2.11.254-beta` ·
> rama `feat/dia-d-por-valor-simulador`.
>
> **Contexto:** `main` = `04796120` / `v2.88.247-beta` (sin cambios); PR
> [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) OPEN, sin fusionar;
> `v2.88.253-beta` (objeto `95d531bc` → `5febe911`) inmóvil y **NO
> CERTIFICADO** por su Release tag CI rojo.
>
> **Resultado recibido:** `v2.88.254-beta` puede registrarse como release beta
> certificada por CI. La certificación **no** autoriza despliegue, activación
> operativa ni promoción AUTO/PAPER/LIVE.

---

## Dictamen recibido (literal)

Dictamen: CERTIFICADO POR CI DE RELEASE — v2.88.254-beta, según la evidencia que aportas.

El resultado corrige el bloqueo de certificación de .253: esta vez el workflow de release termina en success sobre el SHA exacto del tag, y tanto playwright (mock E2E) como certify aparecen en verde.

### Evaluación por ámbitos

| Ámbito | Dictamen |
| --- | --- |
| Tag anotado v2.88.254-beta → 6da6897e | Conforme, según lo comunicado |
| Release tag CI 51828033868 | SUCCESS |
| Playwright mock E2E | SUCCESS |
| certify | SUCCESS |
| Package 2.11.254-beta | Alineado, según lo comunicado |
| Pin PAPER 9049a05b | Freeze y tests 86/86 comunicados |
| Manifiesto SHA-256 | Sin discrepancias comunicadas |
| Validación local | Correcta, según resultados aportados |
| v2.88.253-beta | Sigue sin certificación |
| main y PR #133 | Sin cambios, según lo comunicado |

### Lo que queda acreditado y sus límites

1. La certificación CI de .254 es válida en el alcance declarado: el workflow de release terminó correctamente sobre el commit sellado, no sobre un SHA posterior de rama.
2. La regresión del mock E2E queda superada por CI. Es especialmente relevante porque fue uno de los bloqueos concretos de .253.
3. El pin PAPER conserva su separación del producto en evolución, con anclaje en 9049a05b y pruebas de congelación comunicadas.
4. La integridad documental queda respaldada por el manifiesto regenerado después del formato de pre-commit.
5. Los resultados locales complementan la evidencia de CI, pero no sustituyen la trazabilidad del workflow de release.

No he inspeccionado directamente los logs, blobs, manifiesto ni workflow de GitHub en esta respuesta. Por tanto, el dictamen es una evaluación de la evidencia que has comunicado, no una auditoría independiente del repositorio.

### Conclusión

v2.88.254-beta puede registrarse como release beta certificada por CI. No debe confundirse esa certificación con una autorización de despliegue, activación operativa o promoción de AUTO/PAPER/LIVE. Tampoco modifica el estado de .253, ni la gobernanza de main o PR #133.

Mantendría el tag inmutable y conservaría el expediente .254 como referencia de certificación.

---

## Nota de contraste de la parte autora (posterior al dictamen, post-tag)

Tras recibir este dictamen, la parte autora contrastó en GitHub, en solo
lectura, el objeto sellado y el run citado. Esta nota es un contraste de parte,
**no** una auditoría independiente, y se añade en un commit posterior de la
rama (docs-only), fuera del árbol congelado por el tag.

| Comprobación | Resultado |
| --- | --- |
| Tag `v2.88.254-beta` | Anotado (`git cat-file -t` = `tag`) → commit `6da6897e7238004afa5985f889b4b7127640093b` |
| Release tag CI [`51828033868`](https://github.com/jvelasca/Bolsa_V1/actions/runs/51828033868) | `completed` / `success`; `headBranch` = `v2.88.254-beta`; `headSha` = `6da6897e7238004afa5985f889b4b7127640093b` |
| `playwright (mock E2E)` | `success` |
| `certify (aggregate + artifact)` | `success` |
| Resto de jobs | `frontend`, `python`, `shared`, `decision-spine`, `playwright (live AUTO daily chain)`, `playwright (integrated AUTO S5)`, `playwright (integrated axe)`, `a7-gate`, `lifecycle-pg`, `security`, `dr-verify`, `replay-repro` en `success`; `playwright (integrated E2E, opt-in)` `skipped` |
| Manifiesto SHA-256 | [`evidence/v2.88.254/02-cierre-hashes.sha256.txt`](./evidence/v2.88.254/02-cierre-hashes.sha256.txt): 0 discrepancias contra el árbol del tag |

**Estado resultante declarado:** `v2.88.254-beta` queda **certificado por CI de
tag** en el alcance declarado (workflow de release en `success` sobre el SHA
exacto del tag). Esta declaración no altera los documentos sellados del tag.

**Límites que se mantienen:**

- La certificación por CI de tag **no** autoriza despliegue, activación
  operativa ni promoción AUTO/PAPER/LIVE. **DINERO VIRTUAL**;
  `activationAllowed=false`; AUTO/PAPER **OFF**; worker DÍA-D **OFF** por
  defecto.
- `v2.88.253-beta` sigue **NO CERTIFICADO**; `v2.88.252-beta` sigue siendo el
  último tag previo certificado; `.251` y `.250` siguen **NO CERTIFICABLE**.
- `main` (`04796120` / `v2.88.247-beta`) y PR
  [#133](https://github.com/jvelasca/Bolsa_V1/pull/133) permanecen sin cambios.
- El tag `v2.88.254-beta` no se mueve ni se recrea. El expediente `.254` se
  conserva como referencia de certificación.

## Refs

- [Certificación CI verde](./evidence/v2.88.254/certificacion-ci-verde.md)
- [Entrega para auditoría](./entrega-auditoria-externa-v2.88.254-beta-2026-12-25.md)
- [Notas de release](./release-notes-v2.88.254-beta.md)
- [Evidence pack](./evidence/v2.88.254/README.md)
- [Release tag CI rojo de `.253`](./evidence/v2.88.253/release-tag-ci-rojo.md)
