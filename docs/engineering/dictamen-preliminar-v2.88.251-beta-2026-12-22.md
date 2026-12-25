# Dictamen preliminar recibido — `v2.88.251-beta`

> **Naturaleza:** expediente de **entrada**. Copia el dictamen externo preliminar del 2026-12-22.
> **No** es el dictamen de la parte autora. **No** reescribe el tag.
> **Objeto anclado:** tag anotado `v2.88.251-beta` → commit `a824b15ec2d242a543dc0b8f14e579374b7cb9dc` · package `2.11.251-beta`.
> **Resultado recibido:** **NO CERTIFICABLE / NO CERRADO**. El tag permanece inmóvil.
> El dictamen recibido era **provisional**: el auditor declaró que aún no había inspeccionado
> el tag ni el run [`51065087212`](https://github.com/jvelasca/Bolsa_V1/actions/runs/51065087212)
> de forma independiente.

---

## Identidad declarada por el auditor

| Elemento | Estado declarado |
| --- | --- |
| `v2.88.250-beta` | Se conserva en `444760fa` |
| `v2.88.251-beta` | Publicado en `a824b15e` |
| `main` | Sin cambios |
| PR #133 | OPEN, sin merge |
| Release Tag CI `.251` | ROJO |
| Playwright mock | PASS |
| `lifecycle-pg` | FAIL en Golden Day 2.0 |
| `certify` | FAIL derivado de `lifecycle-pg` |
| Corrección Golden Day | Fuera del tag `.251` |
| Trabajo local pendiente | Sin commit |

El auditor fija el objeto en el tag. No lo mezcla con `main`, con PR #133 ni con commits posteriores.

## Consecuencias para la auditoría

1. `.251` no queda certificado ni cerrado. La publicación del tag no neutraliza el fallo de su CI.
2. No se debe reetiquetar `.251` ni modificar `.250`. Ambos identificadores permanecen como referencias históricas.
3. El fallo queda acotado: Playwright mock ya no es un bloqueo; el foco pendiente es Golden Day 2.0 en `lifecycle-pg`.
4. El trabajo local no forma parte de `.251`. El seed FA PIT, las recapturas PNG, el borrador BBVA y las notas actualizadas no deben presentarse como evidencia incluida en el tag.
5. No hay base para declarar corregido Golden Day hasta disponer de la corrección incorporada en un commit identificable y de una ejecución CI satisfactoria sobre ese código.

## Dictamen final recibido

**NO CERTIFICABLE / NO CERRADO — `v2.88.251-beta`.**

La situación de `.251` es distinta de `.250`: se ha publicado una nueva referencia y Playwright mock pasa, pero el gate PostgreSQL sigue rojo. Mantener `main` y PR #133 exactamente como están y reservar cualquier corrección para un nuevo commit/tag, sin alterar los anteriores.

El auditor no cambió código, tag, Release, PR, base de datos ni gobernanza.

## Nota de la parte autora (posterior al dictamen)

Tras recibir este dictamen provisional, la parte autora contrastó en GitHub el tag `v2.88.251-beta` (`a824b15e`), `v2.88.250-beta` (`444760fa`), `origin/main` (`04796120`), PR #133 OPEN y el Release tag CI [`51065087212`](https://github.com/jvelasca/Bolsa_V1/actions/runs/51065087212) (`failure`: `lifecycle-pg` y `certify`; Playwright mock `success`). Ese contraste **no** es una certificación independiente y **no** cierra Golden Day. El tag `.251` no se reescribe.
